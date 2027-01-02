"""To review: the Assistant Queue, ready to show. Pure functions, tested in tests/.

The server gives each waiting change two ways: rows of the Assistant Queue (`data`), and
its own preview of each (`queue`), which shows your edits in the row (✎) and warnings (⚠).
The preview is what gets written, so it's what the page shows; the rows add the reason,
the batch and a link to the row in Notion (where you can edit a change before approving)."""
from __future__ import annotations

import datetime as dt
import re
from collections import OrderedDict

HEAD = re.compile(r"^#(\d+) · (\w+) · (.*?)\s+\[([^;\]]*); batch ([^;\]]*); by ([^\]]*)\]\s*$")
OPS = {"CREATE": "Create", "UPDATE": "Update", "SET-INACTIVE": "Set inactive", "DELETE": "Delete", "LINK": "Link"}
EDITED = "✎ edited by you"


def _num(row: dict) -> int | None:
    m = re.search(r"(\d+)$", str(row.get("id") or ""))
    return int(m.group(1)) if m else None


def _url(row: dict) -> str:
    pid = (row.get("page_id") or "").replace("-", "")
    return f"https://www.notion.so/{pid}" if re.fullmatch(r"[0-9a-f]{32}", pid) else ""


def parse_queue(text: str) -> dict[int, dict]:
    """The `queue` tool's text, by queue number: {title, level, batch, by, lines, body, warnings, edited}."""
    out: dict[int, dict] = {}
    current = None
    for raw in (text or "").splitlines():
        m = HEAD.match(raw.strip())
        if m:
            n, _status, title, level, batch, by = m.groups()
            current = out[int(n)] = {"title": title, "level": level.strip(), "batch": batch.strip(),
                                     "by": by.strip(), "lines": [], "body": [], "warnings": [], "edited": False,
                                     "body_count": ""}
            continue
        if current is None or not raw.strip():
            continue
        line = raw.strip()
        if EDITED in line:
            current["edited"] = True
            line = line.replace(EDITED, "").rstrip() + " ✎"
        if line.startswith("⚠"):
            current["warnings"].append(line.lstrip("⚠ ").strip())
        elif line.startswith("|"):
            current["body"].append(line[1:].strip() if len(line) > 1 else "")
        elif line.startswith("Body:"):
            current["body_count"] = line[5:].strip()
        elif not line.startswith("↳"):
            current["lines"].append(line)
    return out


def _split_title(title: str, operation: str) -> tuple[str, str, str]:
    """'Create Opportunities: HKUST - MPhil' → ('Create', 'Opportunities', 'HKUST - MPhil')."""
    m = re.match(r"^(Create|Update|Set inactive|Set-inactive|Delete|Link)\s+([^:]+):\s*(.*)$", title, re.I)
    if m:
        return m.group(1).capitalize(), m.group(2).strip(), m.group(3).strip()
    return OPS.get((operation or "").upper(), (operation or "Change").title()), "", title


def _batch_when(batch: str) -> str:
    """B-20261213-1713-c73e → 13 Dec, 17:13."""
    m = re.match(r"B-(\d{8})-(\d{4})", batch or "")
    if not m:
        return ""
    try:
        moment = dt.datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M")
    except ValueError:
        return ""
    return f"{moment.day} {moment:%b}, {moment:%H:%M}"


def _said(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _upper(text: str) -> str:
    return text[:1].upper() + text[1:]


def _by_itself(items: list[dict]) -> str:
    """What a batch changes, for the ones whose agent didn't say it."""
    if len(items) == 1:
        i = items[0]
        names = [f["key"].lower() for f in i["fields"] if f["key"]]
        if i["op"] == "Create":
            return f"Adds {i['name']} to {i['db'] or 'your workspace'}"
        what = [f"changes {_said(names[:3])}" + (f" and {len(names) - 3} more" if len(names) > 3 else "")] if names else []
        what += [("rewrites" if i["rewrites"] else "adds to") + " the page"] if i["body"] else []
        return _upper(", ".join(what) or i["op"].lower())
    parts = []
    for op, verb in (("Create", "adds"), ("Update", "changes"), ("Set inactive", "closes")):
        n = sum(i["op"] == op for i in items)
        parts += [f"{verb} {n}"] if n else []
    where = sorted({i["db"] for i in items if i["db"]})
    return _upper(_said(parts or [f"{len(items)} changes"]) + (f" in {_said(where)}" if where else ""))


def _reason(text: str) -> str:
    """The reason as written when proposed (later notes, like '[time] approved …' or
    '[source: assistant]' or the Letterboxd sync's own bookkeeping, dropped)."""
    keep = [line for line in (text or "").splitlines() if not re.match(r"^(\[(\d{4}-\d\d-\d\d|source:|letterboxd:)|What changes: )", line.strip())]
    return "\n".join(keep).strip()


def _fields(lines: list[str], name: str) -> list[dict]:
    """'Status: WATCHING → TO-APPLY' → {key, before, value}; the Name line goes when it's the title."""
    out = []
    for line in lines:
        key, sep, value = line.partition(": ")
        if not sep:
            out.append({"key": "", "before": "", "value": line, "edited": False})
            continue
        edited = value.endswith(" ✎")
        value = value.removesuffix(" ✎")
        if key == "Name" and value == name:
            continue
        before, arrow, after = value.partition(" → ")
        out.append({"key": key, "before": before if arrow else "", "value": after if arrow else value,
                    "edited": edited})
    return out


def _warning(text: str) -> str:
    """Warnings without the server's long list of property names."""
    text = text.replace("what the user wrote", "what you wrote")
    text = re.sub(r"\s*Properties: .*$", "", text).strip()
    text = text.replace("the user's edit in the row cannot be applied", "your edit in the Notion row can't be used")
    text = text.replace("needs the user's explicit confirmation", "needs your explicit yes")
    return text[:1].upper() + text[1:]


def analyze(bundle: dict | None) -> dict:
    """{has_data, count, batches: [{id, when, by, reason, items: [...]}], done: [...]}."""
    if not bundle:
        return {"has_data": False, "count": 0, "batches": [], "done": []}
    rows = (bundle.get("rows") or {})
    pending = rows.get("pending") or []
    previews = parse_queue((bundle.get("texts") or {}).get("queue", ""))
    batches: "OrderedDict[str, dict]" = OrderedDict()
    for r in sorted(pending, key=lambda r: _num(r) or 0):
        n = _num(r)
        if n is None:
            continue
        p = r.get("properties", {}) or {}
        pre = previews.get(n)
        title = (pre or {}).get("title") or r.get("title") or "(untitled)"
        op, db, name = _split_title(title, str(p.get("Operation") or ""))
        if pre is None:                           # an older server: the row's own preview
            lines = [x.strip() for x in str(p.get("Preview") or "").splitlines()[1:] if x.strip()]
            pre = {"lines": [x for x in lines if not x.startswith("|")],
                   "body": [x[1:].strip() for x in lines if x.startswith("|")],
                   "warnings": [], "edited": False, "level": "", "body_count": ""}
        batch = str(p.get("Batch ID") or (pre.get("batch") if pre else "") or f"single-{n}")
        b = batches.setdefault(batch, {"id": batch, "when": _batch_when(batch),
                                       "by": str(p.get("Proposed By") or pre.get("by") or ""),
                                       "reason": _reason(str(p.get("Reason / Evidence") or "")), "items": [],
                                       "summary": next(iter(re.findall(r"^What changes: (.+)$", str(p.get("Reason / Evidence") or ""), re.M)), "")})
        b["items"].append({"n": n, "op": op, "db": db, "name": name, "fields": _fields(pre["lines"], name),
                           "body": "\n".join(pre["body"]), "row_edited": r.get("last_edited") or "",
                           "rewrites": bool(pre["body"]) and bool(re.match(r"\W*replaces the (whole )?page\W*$", pre["body"][0], re.I)),
                           "body_count": pre.get("body_count", ""), "warnings": [_warning(w) for w in pre["warnings"]],
                           "edited": pre["edited"], "one_at_a_time": pre.get("level") == "context",
                           "url": _url(r)})
    for b in batches.values():
        b["summary"] = b["summary"] or _by_itself(b["items"])
    done = []
    for r in rows.get("done") or []:
        p = r.get("properties", {}) or {}
        if "auto-approved" in str(p.get("Reason / Evidence") or ""):
            continue                              # your own direct logs (ticks, check-ins): not reviewed
        op, db, name = _split_title(r.get("title") or "", str(p.get("Operation") or ""))
        when = ((p.get("Applied At") or {}).get("start") or "") if isinstance(p.get("Applied At"), dict) else ""
        try:
            moment = dt.datetime.fromisoformat(when.replace("Z", "+00:00")) if when else None
        except ValueError:
            moment = None
        done.append({"n": _num(r) or 0, "op": op, "db": db, "name": name, "url": _url(r),
                     "when": f"{moment.day} {moment:%b}" if moment else ""})
    done = done[:10]
    count = sum(len(b["items"]) for b in batches.values())
    return {"has_data": True, "count": count, "batches": list(batches.values()), "done": done}
