"""Places: Countries and Cities (two databases) seen together, with the trips, organizations and
opportunities linked to them. Pure functions, tested in tests/."""
from __future__ import annotations

from .experiences_data import experiences
from .hobbies_data import _names, _props, _url

LIKED = {"STRONG": ("Strong", "grass"), "MODERATE": ("Moderate", "blue"), "NEUTRAL": ("Neutral", "gray"),
         "AVOID": ("Avoid", "red")}
BEEN = {"LIVED": "Lived", "VISITED": "Visited", "NEVER": "Never"}
GROUPS = [("LIVED", "Lived"), ("VISITED", "Visited"), ("WANT", "Want to go"), ("OTHER", "Not been")]
ORDER = {k: i for i, k in enumerate(["STRONG", "MODERATE", "NEUTRAL", "", "AVOID"])}
SHOWN = 12


def _rows(bundle: dict | None, name: str) -> list[dict]:
    return ((bundle or {}).get("rows", {}) or {}).get(name, []) or []


def _place(r: dict, liked_prop: str) -> dict:
    p = _props(r)
    raw = str(p.get(liked_prop) or "").upper()
    label, scheme = LIKED.get(raw, ("", "gray"))
    icon = r.get("icon") or {}
    return {"id": r.get("page_id") or r.get("id") or "", "name": r.get("title") or "Untitled", "url": _url(r),
            "flag": str(icon.get("emoji") or "") if isinstance(icon, dict) else "",
            "been": str(p.get("Been There") or "").upper(), "liked": label, "liked_raw": raw, "scheme": scheme}


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}" if n else ""


def places(bundle: dict | None) -> list[dict]:
    """[{title, countries}]: Lived, Visited, Want to go, Not been. A country counts as visited when
    one of its cities or a trip says so, even if its own Been There is empty."""
    trips = experiences(bundle)
    cities = []
    for r in _rows(bundle, "Cities"):
        c = _place(r, "Liked")
        c |= {"country": ", ".join(_names(_props(r).get("Country"))), "notes": str(_props(r).get("Notes") or "")}
        cities.append(c)
    countries = [_place(r, "Appeal") | {"row": _props(r)} for r in _rows(bundle, "Countries")]
    known = {c["name"] for c in countries}
    if any(c["country"] not in known for c in cities):      # not linked to a country yet
        countries.append(_place({"title": "No country yet"}, "Appeal") | {"row": {}})
    groups: dict[str, list[dict]] = {k: [] for k, _ in GROUPS}
    for c in countries:
        row = c.pop("row")
        mine = [x for x in cities if x["country"] == c["name"]] if c["name"] in known else [
            x for x in cities if x["country"] not in known]
        mine.sort(key=lambda x: (ORDER.get(x["liked_raw"], 3), x["name"].lower()))
        n_trips = sum(c["name"] in _split(t["country"]) for t in trips)
        been = {x["been"] for x in mine} | {c["been"]}
        key = ("LIVED" if "LIVED" in been else "VISITED" if "VISITED" in been or n_trips else
               "WANT" if c["liked_raw"] in ("STRONG", "MODERATE") else "OTHER")
        orgs, opps = len(_names(row.get("Organizations"))), len(_names(row.get("Opportunities")))
        c["cities"] = mine
        c["meta"] = " · ".join(x for x in (_plural(n_trips, "trip", "trips"),
                                           _plural(orgs, "organization", "organizations"),
                                           _plural(opps, "opportunity", "opportunities")) if x)
        groups[key].append(c)
    for rows in groups.values():
        rows.sort(key=lambda x: (ORDER.get(x["liked_raw"], 3), x["name"].lower()))
    return [{"title": title, "countries": groups[k]} for k, title in GROUPS if groups[k]]


def _split(text: str) -> list[str]:
    return [t.strip() for t in text.split(",") if t.strip()]


def linked(bundle: dict | None, name: str, city: bool) -> list[dict]:
    """What a place holds: [{kind, title, meta, id}]: its trips, then for a country its
    organizations and opportunities (the first 12 of each)."""
    out = [{"kind": "trip", "title": t["name"], "meta": t["when"], "id": t["id"]} for t in experiences(bundle)
           if name in _split(t["city"] if city else t["country"])]
    if city:
        return out
    row = next((_props(r) for r in _rows(bundle, "Countries") if r.get("title") == name), {})
    for kind, prop in (("organization", "Organizations"), ("opportunity", "Opportunities")):
        found = _names(row.get(prop))
        out += [{"kind": kind, "title": n, "meta": "", "id": ""} for n in found[:SHOWN]]
        if len(found) > SHOWN:
            out.append({"kind": "more", "title": f"and {len(found) - SHOWN} more in Notion", "meta": "", "id": ""})
    return out


def city_countries(bundle: dict | None) -> dict[str, str]:
    """{city: its country}, for the forms."""
    return {r["title"]: ", ".join(_names(_props(r).get("Country"))) for r in _rows(bundle, "Cities") if r.get("title")}


def add_places(cities: str, country: str, known_cities: dict[str, str], known_countries: list[str],
               ) -> tuple[list[dict], list[str], list[str]]:
    """What a trip needs before it can link to its places: (new places to create, the cities to
    link, the country to link). New ones are marked visited, since a trip went there."""
    out: list[dict] = []
    lookup = {c.lower(): c for c in known_cities}
    typed = _split(cities)
    if not country.strip():         # a city you already have knows its country
        country = next((known_cities[lookup[c.lower()]] for c in typed
                        if c.lower() in lookup and known_cities[lookup[c.lower()]]), "")
    country = country.strip()
    link = next((k for k in known_countries if k.lower() == country.lower()), "") if country else ""
    if country and not link:
        out.append({"operation": "CREATE", "database": "Countries",
                    "properties": {"Name": country, "Been There": "VISITED"}})
        link = "$1"
    cities_out = []
    for c in dict.fromkeys(typed):
        if c.lower() in lookup:
            cities_out.append(lookup[c.lower()])
            continue
        props = {"Name": c, "Been There": "VISITED"} | ({"Country": [link]} if link else {})
        out.append({"operation": "CREATE", "database": "Cities", "properties": props})
        cities_out.append(f"${len(out)}")
    return out, cities_out, [link] if link else []


def changes(form: dict, item: str, is_country: bool, known_countries: list[str]) -> list[dict]:
    """The place form as changes for the server's `propose`."""
    been, liked = form.get("been", ""), form.get("liked", "")
    if is_country:
        return [{"operation": "UPDATE", "database": "Countries", "item": item,
                 "properties": {"Been There": been or None, "Appeal": liked or None}}]
    country = form.get("country", "").strip()
    out: list[dict] = []
    link = next((k for k in known_countries if k.lower() == country.lower()), "")
    if country and not link:
        out.append({"operation": "CREATE", "database": "Countries",
                    "properties": {"Name": country} | ({"Been There": been} if been else {})})
        link = "$1"
    props = {"Name": form["name"].strip(), "Country": [link] if link else [], "Been There": been, "Liked": liked,
             "Notes": form.get("notes", "").strip()}
    if not item:
        return [*out, {"operation": "CREATE", "database": "Cities", "properties": {k: v for k, v in props.items() if v}}]
    return [*out, {"operation": "UPDATE", "database": "Cities", "item": item,
                   "properties": {k: (None if v == "" else v) for k, v in props.items()}}]
