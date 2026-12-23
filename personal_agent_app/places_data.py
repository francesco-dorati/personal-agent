"""Places: Countries and Cities (two databases) seen together, with the trips, organizations and
opportunities linked to them. Pure functions, tested in tests/.

Each place says three things: Been There, whether you liked it, and whether you'd live there. In
Notion the last one is Would Live on a city and Appeal on a country."""
from __future__ import annotations

from .countries import flag, region
from .experiences_data import LIVING, experiences
from .hobbies_data import _names, _props, _url

BEEN = {"NEVER": "Not yet", "VISITED": "Visited", "LIVED": "Lived"}
LIKED = {"AVOID": "No", "NEUTRAL": "It's okay", "MODERATE": "Liked it", "STRONG": "Loved it"}
LIVE = {"AVOID": "No", "NEUTRAL": "Neutral", "MODERATE": "Maybe", "STRONG": "Yes"}
GROUPS = [("LIVED", "Lived"), ("VISITED", "Visited"), ("WANT", "Would live there"), ("OTHER", "Other countries")]
ORDER = {k: i for i, k in enumerate(["STRONG", "MODERATE", "NEUTRAL", "", "AVOID"])}
RANK = {"": 0, "NEVER": 0, "VISITED": 1, "LIVED": 2}
NOWHERE = "No country yet"


def field(name: str, is_country: bool) -> str:
    """The Notion property behind been, liked, live or notes."""
    return {"been": "Been There", "liked": "Liked", "live": "Appeal" if is_country else "Would Live",
            "notes": "Notes"}[name]


def _rows(bundle: dict | None, name: str) -> list[dict]:
    return ((bundle or {}).get("rows", {}) or {}).get(name, []) or []


def _split(text: str) -> list[str]:
    return [t.strip() for t in text.split(",") if t.strip()]


def _place(r: dict, is_country: bool) -> dict:
    p = _props(r)
    return {"id": r.get("page_id") or r.get("id") or "", "name": r.get("title") or "Untitled", "url": _url(r),
            **{k: str(p.get(field(k, is_country)) or "").upper() for k in ("been", "liked", "live")}}


def places(bundle: dict | None) -> list[dict]:
    """[{key, title, countries}]: Lived, Visited, Would live there, Other. A country counts as
    visited (or lived in) when one of its cities or a trip says so."""
    stays = [t for t in experiences(bundle) if t["type"] == LIVING]
    trips = [t for t in experiences(bundle) if t["type"] != LIVING]
    rows = _rows(bundle, "Countries")
    known = {r.get("title") for r in rows}
    cities = []
    for r in _rows(bundle, "Cities"):
        p = _props(r)
        country = ", ".join(_names(p.get("Country")))
        cities.append(_place(r, False) | {"country": country, "notes": str(p.get("Notes") or ""),
                                          "flag": flag(country),
                                          "trips": sum((r.get("title") or "") in _split(t["city"]) for t in trips)})
    countries = []
    for r in rows:
        c, p, icon = _place(r, True), _props(r), r.get("icon") or {}
        c["cities"] = [x for x in cities if x["country"] == c["name"]]
        c["trips"] = sum(c["name"] in _split(t["country"]) for t in trips)
        c["flag"] = str((icon.get("emoji") if isinstance(icon, dict) else "") or "") or flag(c["name"])
        c["orgs"], c["opps"] = len(_names(p.get("Organizations"))), len(_names(p.get("Opportunities")))
        seen = max([c["been"], *(x["been"] for x in c["cities"]), "VISITED" if c["trips"] else "",
                    "LIVED" if any(c["name"] in _split(t["country"]) for t in stays) else ""],
                   key=lambda b: RANK.get(b, 0))
        if RANK.get(seen, 0) > RANK.get(c["been"], 0):
            c["been"] = seen
        countries.append(c)
    loose = [x for x in cities if x["country"] not in known]
    if loose:
        countries.append(_place({"title": NOWHERE}, True) | {
            "cities": loose, "trips": 0, "flag": "", "orgs": 0, "opps": 0,
            "been": max((x["been"] for x in loose), key=lambda b: RANK.get(b, 0))})
    groups: dict[str, list[dict]] = {k: [] for k, _ in GROUPS}
    for c in countries:
        c["cities"].sort(key=lambda x: (ORDER.get(x["liked"], 3), x["name"].lower()))
        groups[c["been"] if RANK.get(c["been"], 0) else
               "WANT" if c["live"] in ("STRONG", "MODERATE") else "OTHER"].append(c)
    for found in groups.values():
        found.sort(key=lambda x: (x["name"] == NOWHERE, ORDER.get(x["liked"], 3), ORDER.get(x["live"], 3), x["name"].lower()))
    return [{"key": k, "title": title, "countries": groups[k]} for k, title in GROUPS if groups[k]]


def trips(bundle: dict | None, name: str, is_country: bool) -> list[dict]:
    """Your time there, the latest first: [{id, title, when, text, living}]."""
    return [{"id": t["id"], "title": t["name"], "when": t["when"], "text": t["highlight"], "living": t["type"] == LIVING} for t in experiences(bundle)
            if name in _split(t["country"] if is_country else t["city"])]


def work(bundle: dict | None, name: str) -> tuple[list[str], list[str]]:
    """A country's (organizations, opportunities)."""
    row = next((_props(r) for r in _rows(bundle, "Countries") if r.get("title") == name), {})
    return _names(row.get("Organizations")), _names(row.get("Opportunities"))


def city_countries(bundle: dict | None) -> dict[str, str]:
    """{city: its country}, for the forms."""
    return {r["title"]: ", ".join(_names(_props(r).get("Country"))) for r in _rows(bundle, "Cities") if r.get("title")}


# ── changes for the server's `propose` ────────────────────────────────────

def _new_country(name: str, been: str) -> dict:
    props = {"Name": name, "Been There": been, "Region": region(name)}
    return {"operation": "CREATE", "database": "Countries", "properties": {k: v for k, v in props.items() if v}}


def add_places(cities: str, countries: str, known_cities: dict[str, str], known_countries: list[str],
               been: str = "VISITED") -> tuple[list[dict], list[str], list[str]]:
    """What an experience needs before it can link to its places: (new places to create, the
    cities to link, the countries to link); several of each are separated by commas. New ones are
    marked `been`: visited, or lived for a longer stay. A new city gets the country when there is
    one; among several it's left without (unless it has the country's name, like Singapore)."""
    out: list[dict] = []
    lookup = {c.lower(): c for c in known_cities}
    mine = {k.lower(): k for k in known_countries}
    typed = list(dict.fromkeys(_split(cities)))
    # a city you already have knows its country
    wanted = _split(countries) + [known_cities[lookup[c.lower()]] for c in typed if known_cities.get(lookup.get(c.lower(), ""))]
    links: dict[str, str] = {}
    for c in wanted:
        if c.lower() in links:
            continue
        if c.lower() in mine:
            links[c.lower()] = mine[c.lower()]
        else:
            out.append(_new_country(c, been))
            links[c.lower()] = f"${len(out)}"
    cities_out = []
    for c in typed:
        if c.lower() in lookup:
            cities_out.append(lookup[c.lower()])
            continue
        link = links.get(c.lower()) or (next(iter(links.values())) if len(links) == 1 else "")
        out.append({"operation": "CREATE", "database": "Cities",
                    "properties": {"Name": c, "Been There": been} | ({"Country": [link]} if link else {})})
        cities_out.append(f"${len(out)}")
    return out, cities_out, list(links.values())


def add(form: dict, is_country: bool, known_countries: list[str]) -> list[dict]:
    """A new city (with its country, if that's new too) or a new country."""
    been = form.get("been", "")
    if is_country:
        new = _new_country(form["name"].strip(), been)
        new["properties"] |= {field(k, True): form[k] for k in ("liked", "live") if form.get(k)}
        return [new]
    out, link = _link(form.get("country", ""), been, known_countries)
    props = {"Name": form["name"].strip(), "Country": link, "Notes": form.get("notes", "").strip(),
             **{field(k, False): form.get(k, "") for k in ("been", "liked", "live")}}
    return [*out, {"operation": "CREATE", "database": "Cities", "properties": {k: v for k, v in props.items() if v}}]


def rename(item: str, name: str, country: str, is_country: bool, known_countries: list[str], been: str = "") -> list[dict]:
    """Another name, or a city's other country."""
    if is_country:
        return [{"operation": "UPDATE", "database": "Countries", "item": item, "properties": {"Name": name.strip()}}]
    out, link = _link(country, been, known_countries)
    return [*out, {"operation": "UPDATE", "database": "Cities", "item": item,
                   "properties": {"Name": name.strip(), "Country": link}}]


def _link(country: str, been: str, known: list[str]) -> tuple[list[dict], list[str]]:
    country = country.strip()
    if not country:
        return [], []
    match = next((k for k in known if k.lower() == country.lower()), "")
    return ([], [match]) if match else ([_new_country(country, been)], ["$1"])
