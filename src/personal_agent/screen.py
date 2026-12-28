"""Screen time from an iPhone, sent by a Shortcut (docs/screen-time.md).

The Shortcut asks how many days are missing, then posts them to /health/screen: every app of each day
with its minutes, as iOS's own "Get App & Website Activity" gives them.

    days?                          answered with a number: 0 when yesterday is already here, 28 the first time

    #screen time                   alone, when no day is missing
    #day 2026-12-27
    48.2 | Instagram
    2.63 |                         a website: left out, its time is already in the browser's

The apps stay on this machine (`<state dir>/health.sqlite`). Each day becomes two properties of its Daily
Check-In: "Screen time" (minutes) and "Screen time apps" (text, one line an app: `48m Instagram (Social)`).
iOS gives no categories, so they are worked out here: a list of common apps, then the App Store, and what
the user says wins over both. The user's own number wins too, and none of this ticks the day as logged.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
import sqlite3
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zoneinfo
from contextlib import closing
from pathlib import Path
from zoneinfo import ZoneInfo

from . import proposals
from .query import QueryError, resolve_database
from .sleep import _open
from .values import decode, norm_id
from .workspace import Workspace

PATH = "/health/screen"
PROPOSED_BY = "iphone"
KEPT_BY_IOS = 28            # days: iOS deletes the detail of older ones
TOTAL, APPS = "Screen time", "Screen time apps"
LONGEST_TEXT = 1900         # characters: one piece of Notion text holds 2000
PAUSE = 3.2                 # seconds between two App Store lookups (it allows about 20 a minute)

CATEGORIES = ("Social", "Entertainment", "Messages", "Games", "Web", "Work & study", "Everyday", "Other")
GENRES = {6005: "Social", 6016: "Entertainment", 6011: "Entertainment", 6008: "Entertainment", 6004: "Entertainment",
          6014: "Games", 6000: "Work & study", 6007: "Work & study", 6017: "Work & study", 6026: "Work & study",
          6027: "Work & study", 6006: "Work & study", 6018: "Work & study", 6009: "Work & study", 6021: "Work & study",
          6001: "Everyday", 6002: "Everyday", 6003: "Everyday", 6010: "Everyday", 6012: "Everyday", 6013: "Everyday",
          6015: "Everyday", 6020: "Everyday", 6023: "Everyday", 6024: "Everyday"}
# Apple's own apps (not found by name in the App Store, and named in the phone's language), and those the
# App Store files where nobody would look for them: Instagram under photos, WhatsApp under social networks.
KNOWN = {name: category for category, names in {
    "Social": "instagram, facebook, tiktok, threads, x, twitter, reddit, linkedin, snapchat, bereal, pinterest, bluesky, mastodon, "
              "tumblr, tinder, bumble, hinge, badoo, feeld, pure, happn, grindr, okcupid",
    "Messages": "whatsapp, whatsapp business, telegram, messenger, signal, discord, wechat, line, kakaotalk, viber, slack, "
                "microsoft teams, teams, zoom, google meet, skype, messages, messaggi, phone, telefono, facetime, mail, gmail, "
                "outlook, microsoft outlook, spark",
    "Entertainment": "youtube, youtube music, netflix, prime video, disney+, twitch, spotify, letterboxd, music, musica, podcasts, "
                     "podcast, tv, apple tv, photos, foto, camera, fotocamera, raiplay, infinity, mubi, now",
    "Web": "web, safari, chrome, google chrome, firefox, brave, edge, microsoft edge, opera, arc search, duckduckgo, google",
    "Work & study": "claude, chatgpt, gemini, perplexity, notion, notion calendar, notes, note, reminders, promemoria, calendar, "
                    "calendario, files, file, github, overleaf, books, libri, kindle, news, freeform, google drive, google docs, "
                    "duolingo, translate, traduci, voice memos, memo vocali, preview, anteprima",
    "Everyday": "settings, impostazioni, maps, mappe, google maps, weather, meteo, clock, orologio, wallet, health, salute, fitness, "
                "forma, shortcuts, comandi rapidi, home, casa, find my, dov'è, contacts, contatti, calculator, calcolatrice, "
                "app store, scalable, scalable capital, trade republic, revolut, passwords, password, watch, compass, bussola, measure, metro, tips, suggerimenti",
}.items() for name in names.split(", ")}
RENAMED = {"incallservice": "Phone"}
SYSTEM = {"eyereliefui", "user authentication", "authenticationservicesui", "servicespaymentangel", "businessactionsheet",
          "screentimeunlock", "springboard", "home screen", "lock screen"}
BUNDLE = re.compile(r"[a-z0-9-]+(\.[A-Za-z0-9_-]+){2,}")        # an app deleted since then shows as its identifier
log = logging.getLogger(__name__)
_syncing = threading.Lock()


# -- reading what the Shortcut sent -----------------------------------------------------------
def _minutes(text: str) -> float | None:
    """'48.2', '48,2' and '1.234,5': the phone writes numbers its own way."""
    text = re.sub(r"[^\d.,]", "", text)
    if not re.search(r"\d", text):
        return None
    whole, mark, part = re.fullmatch(r"(.*?)(?:([.,])(\d{1,2}))?", text).groups()
    return float((re.sub(r"\D", "", whole) or "0") + (f".{part}" if mark else ""))


def _clean(name: str) -> str:
    name = "".join(c for c in name if unicodedata.category(c)[0] != "C")
    name = " ".join(name.split())
    return RENAMED.get(name.lower(), name)


def _is_system(name: str) -> bool:
    return name.lower() in SYSTEM or bool(re.search(r"[a-z](UI|ViewService)$", name))


def parse(text: str) -> dict[str, dict[str, float]]:
    """{day: {app: minutes}}. A day with no app is there too, empty."""
    out: dict[str, dict[str, float]] = {}
    day = None
    for line in text.replace("\r", "\n").split("\n"):
        line = line.strip()
        if line.lower().startswith("#day"):
            day = line[4:].strip()
            try:
                out.setdefault(dt.date.fromisoformat(day).isoformat(), {})
            except ValueError:
                raise QueryError(f"'{day[:40]}' is not a day like 2026-12-27: check the Shortcut's Format Date.") from None
        elif line:
            if day is None:
                raise QueryError("There is no '#day' line: check the Shortcut's Text action.")
            number, bar, name = line.partition("|")
            minutes, name = _minutes(number), _clean(name)
            if not bar or minutes is None:
                raise QueryError(f"'{line[:60]}' should be minutes, a bar and an app, like '48 | Instagram'.")
            if name and not _is_system(name):
                out[day][name] = out[day].get(name, 0) + minutes
    if not out:
        raise QueryError("Nothing arrived: check the Shortcut's Text action.")
    for day, apps in out.items():
        if sum(apps.values()) > 24 * 60 * 1.5:                # (two apps can be on at once, on a call or an iPad)
            raise QueryError(f"{day} has more than a day of screen time: the durations should be in minutes.")
    return out


# -- kept on this machine ---------------------------------------------------------------------
def _db(ws: Workspace) -> sqlite3.Connection:
    db = _open(Path(ws.settings.state_dir))
    db.executescript("""
        CREATE TABLE IF NOT EXISTS screen (day TEXT, app TEXT, minutes REAL, PRIMARY KEY (day, app));
        CREATE TABLE IF NOT EXISTS screen_written (day TEXT PRIMARY KEY, minutes REAL);
        CREATE TABLE IF NOT EXISTS app_category (app TEXT PRIMARY KEY, name TEXT, category TEXT, said_by TEXT);""")
    return db


def _today(ws: Workspace, now: dt.datetime | None) -> dt.date:
    return (now or dt.datetime.now(dt.timezone.utc)).astimezone(ZoneInfo(ws.settings.timezone)).date()


def days_missing(db: sqlite3.Connection, today: dt.date) -> int:
    """How many days back the phone should send: from yesterday to the last one that is here."""
    last = db.execute("SELECT max(day) FROM screen").fetchone()[0]
    if last is None:
        return KEPT_BY_IOS
    return min(KEPT_BY_IOS, max(0, (today - dt.timedelta(days=1) - dt.date.fromisoformat(last)).days))


# -- categories -------------------------------------------------------------------------------
def _country(timezone: str) -> str:
    """The App Store of the user's country, from their time zone: some apps are only there."""
    for folder in zoneinfo.TZPATH:
        try:
            for line in (Path(folder) / "zone.tab").read_text().splitlines():
                cells = line.split("\t")
                if len(cells) > 2 and cells[2] == timezone:
                    return cells[0].lower()
        except OSError:
            continue
    return "us"


def _store(path: str, **params) -> list[dict]:
    url = f"https://itunes.apple.com/{path}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"User-Agent": "personal-agent (screen time; personal use)"})
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read(3_000_000)).get("results") or []


def _plain(name: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", name.lower()).split())


def look_up(app: str, countries: tuple[str, ...]) -> tuple[str, str]:
    """(name, category) from the App Store. An app it doesn't have is "Other"; no answer raises OSError or ValueError."""
    for i, country in enumerate(dict.fromkeys(countries)):
        if i:
            time.sleep(PAUSE)
        if BUNDLE.fullmatch(app):
            found = _store("lookup", bundleId=app, country=country)
            if found:
                name = re.split(r"\s*[:|–—]\s*|\s+-\s+", found[0].get("trackName") or app)[0]
                return name, KNOWN.get(name.lower()) or GENRES.get(found[0].get("primaryGenreId"), "Other")
            continue
        found = _store("search", term=app, entity="software", limit=10, country=country)
        names = [_plain(r.get("trackName") or "") for r in found]
        mine = _plain(app)
        hit = next((i for i, n in enumerate(names) if n == mine), None)
        if hit is None:
            hit = next((i for i, n in enumerate(names) if mine and n.startswith(mine + " ")), None)
        if hit is not None:
            return app, GENRES.get(found[hit].get("primaryGenreId"), "Other")
    return app, "Other"


def _categories(db: sqlite3.Connection, apps: list[str], countries: tuple[str, ...] = ()) -> dict[str, tuple[str, str]]:
    """{app: (name, category)}. With countries, new apps are looked up, once each."""
    kept = {app: (name, category) for app, name, category, by in db.execute("SELECT app, name, category, said_by FROM app_category")
            if by == "me" or app not in KNOWN}
    out, asked = {}, 0
    for app in apps:
        key = app.lower()
        if key in kept:
            out[app] = (kept[key][0] or app, kept[key][1])
        elif key in KNOWN:
            out[app] = (app, KNOWN[key])
        elif countries:
            if asked:
                time.sleep(PAUSE)
            asked += 1
            try:
                name, category = look_up(app, countries)
            except (OSError, ValueError) as err:            # no network, or too many questions: next time
                log.warning("app store: %s", err)
                out[app] = (app, "Other")
                continue
            with db:
                db.execute("INSERT OR IGNORE INTO app_category VALUES (?, ?, ?, 'store')", (key, name, category))
            kept[key] = out[app] = (name, category)
        else:
            out[app] = (app, "Other")
    return out


# -- into the check-in ------------------------------------------------------------------------
def _hm(minutes: float) -> str:
    minutes = round(minutes)
    return f"{minutes // 60}h{minutes % 60:02d}" if minutes >= 60 else f"{minutes}m"


def as_text(apps: dict[str, float], known: dict[str, tuple[str, str]]) -> str:
    """One line an app, the longest first; under a minute it isn't worth a line."""
    lines, length, rest = [], 0, 0.0
    for app, minutes in sorted(apps.items(), key=lambda x: (-x[1], x[0])):
        name, category = known[app]
        line = f"{round(minutes)}m {name} ({category})"
        if round(minutes) < 1:
            continue
        if length + len(line) + 1 > LONGEST_TEXT:
            rest += minutes
            continue
        lines.append(line)
        length += len(line) + 1
    if round(rest):
        lines.append(f"{round(rest)}m the rest (Other)")
    return "\n".join(lines)


def _columns(ws: Workspace):
    from .habits import _need, _prop
    checkins = resolve_database(ws.registry(), "Daily Check-In")
    total, apps = _prop(checkins, TOTAL), _prop(checkins, APPS)
    if total is None:
        raise QueryError(f"Daily Check-In has no '{TOTAL}' yet: add it (a number), and '{APPS}' (text), then refresh the "
                         "overview. What the phone sent is kept.")
    return checkins, _need(checkins, "Date"), total, apps


def _write(ws: Workspace, db: sqlite3.Connection, day: str, known: dict) -> None:
    checkins, date_prop, total_prop, apps_prop = _columns(ws)
    apps = dict(db.execute("SELECT app, minutes FROM screen WHERE day = ?", (day,)))
    total = round(sum(apps.values()))
    rows = proposals.rows_on_day(ws, checkins, date_prop, day)
    now = rows[0]["properties"] if rows else {}
    current = decode(now[total_prop]) if total_prop in now else None
    ours = db.execute("SELECT minutes FROM screen_written WHERE day = ?", (day,)).fetchone()
    if current is None or current == total or (ours and ours[0] == current):         # else the user typed it: theirs wins
        props = {} if current == total else {total_prop: total}
        text = as_text(apps, known)
        if apps_prop and ((decode(now[apps_prop]) if apps_prop in now else None) or "") != text:
            props[apps_prop] = text
        if props:
            change = ({"operation": "UPDATE", "database": checkins.name, "item": norm_id(rows[0]["id"]), "properties": props} if rows
                      else {"operation": "CREATE", "database": checkins.name, "properties": {date_prop: day, **props}})
            proposals.write_synced(ws, [change], f"Screen time from the iPhone, {dt.date.fromisoformat(day):%a %-d %b}: {_hm(total)}",
                                   PROPOSED_BY)
    with db:
        db.execute("INSERT OR REPLACE INTO screen_written VALUES (?, ?)", (day, total))


def _waiting(db: sqlite3.Connection) -> list[str]:
    return [day for (day,) in db.execute(
        "SELECT day FROM screen LEFT JOIN screen_written USING (day) GROUP BY day "
        "HAVING screen_written.minutes IS NULL OR screen_written.minutes != round(sum(screen.minutes)) ORDER BY day DESC")]


def _outdated(db: sqlite3.Connection) -> list[str]:
    """Apps filed by the App Store before the list here had them."""
    return [app for app, category in db.execute("SELECT app, category FROM app_category WHERE said_by = 'store'")
            if KNOWN.get(app, category) != category]


def _refile(ws: Workspace, db: sqlite3.Connection) -> None:
    """Write their newest day again: the app takes an app's category from there."""
    old = _outdated(db)
    newest = {max((d for d, a in db.execute("SELECT day, app FROM screen WHERE minutes >= 0.5") if a.lower() == app), default=None) for app in old}
    for day in sorted(newest - {None}):
        _write(ws, db, day, _categories(db, [a for (a,) in db.execute("SELECT app FROM screen WHERE day = ?", (day,))]))
    with db:
        db.executemany("DELETE FROM app_category WHERE app = ? AND said_by = 'store'", [(app,) for app in old])


def sync(ws: Workspace) -> int:
    """Bring every day that isn't in Notion yet into its check-in, the newest first. What fails is
    tried again when the phone calls the next time. Returns how many were written."""
    if not _syncing.acquire(blocking=False):
        return 0                                            # the one already running takes these days too
    done, countries = 0, (_country(ws.settings.timezone), "us")
    try:
        with closing(_db(ws)) as db:
            while todo := _waiting(db):
                apps = [a for (a,) in db.execute("SELECT app FROM screen WHERE day = ? AND minutes >= 0.5 ORDER BY minutes DESC", (todo[0],))]
                known = _categories(db, apps, countries)
                every = [a for (a,) in db.execute("SELECT app FROM screen WHERE day = ?", (todo[0],))]
                _write(ws, db, todo[0], {**_categories(db, every), **known})
                done += 1
            _refile(ws, db)
        return done
    finally:
        _syncing.release()


def _in_background(ws: Workspace) -> None:
    """The first time brings four weeks, and new apps are looked up slowly: the phone doesn't wait."""
    def work():
        try:
            sync(ws)
        except Exception:   # noqa: BLE001 - nobody is listening: the log keeps it, and the next call tries again
            log.exception("screen time failed")
    threading.Thread(target=work, name="screen-time", daemon=True).start()


def receive(ws: Workspace, text: str, now: dt.datetime | None = None, later=_in_background) -> str:
    """Answer 'days?' with a number, or keep the days the Shortcut sent. Safe to repeat. One line for the phone."""
    today = _today(ws, now)
    with closing(_db(ws)) as db:
        if text.strip().lower().startswith("days?"):
            if _waiting(db) or _outdated(db):
                later(ws)
            return str(days_missing(db, today))
        text = re.sub(r"\A\s*#screen time[^\S\n]*(\r?\n|\Z)", "", text)
        if not text.strip():
            return "Screen time is up to date."
        found = {day: apps for day, apps in parse(text).items() if apps and day <= today.isoformat()}
        if not found:
            return "No screen time in those days. On the iPhone, turn on Settings > Screen Time > App & Website Activity."
        with db:
            for day, apps in found.items():
                db.execute("DELETE FROM screen WHERE day = ?", (day,))
                db.executemany("INSERT INTO screen VALUES (?, ?, ?)", [(day, a, m) for a, m in apps.items()])
        _columns(ws)
        later(ws)
        last = max(found)
        top = max(found[last], key=found[last].get)
        more = f". {len(found)} days received" if len(found) > 1 else ""
        return f"{dt.date.fromisoformat(last):%a %-d %b}: {_hm(sum(found[last].values()))} of screen time, most in {top}{more}"


def set_category(ws: Workspace, app: str, category: str) -> str:
    """The user says what an app is for: it stays so, for the days to come and, in the app, for the past
    ones too (its category is the one of its newest day, which is written again here)."""
    if proposals.worker_mode():
        raise QueryError("Only the user changes an app's category.")
    wanted = next((c for c in CATEGORIES if c.lower() == category.strip().lower()), None)
    if wanted is None:
        raise QueryError(f"'{category}' is not a category. Use one of: {', '.join(CATEGORIES)}.")
    with closing(_db(ws)) as db:
        names = {a: a for (a,) in db.execute("SELECT DISTINCT app FROM screen")}
        shown = {name.lower(): key for key, name in db.execute("SELECT app, name FROM app_category")}
        key = app.strip().lower()
        mine = [a for a in names if a.lower() in (key, shown.get(key))]
        if not mine:
            raise QueryError(f"No app called '{app}' in the screen time received so far.")
        with db:
            for a in mine:
                db.execute("INSERT INTO app_category VALUES (?, ?, ?, 'me') ON CONFLICT (app) DO UPDATE SET category = excluded.category, "
                           "said_by = 'me'", (a.lower(), a, wanted))
        marks = ",".join("?" * len(mine))
        newest = db.execute(f"SELECT max(day) FROM screen WHERE app IN ({marks}) AND minutes >= 0.5", mine).fetchone()[0]
        if newest and db.execute("SELECT 1 FROM screen_written WHERE day = ?", (newest,)).fetchone():
            every = [a for (a,) in db.execute("SELECT app FROM screen WHERE day = ?", (newest,))]
            _write(ws, db, newest, _categories(db, every))
    return f"{app.strip()} counts as {wanted} from now on."
