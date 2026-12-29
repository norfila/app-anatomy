"""Puts together what is known about an app: package files, catalog, own details."""
import fnmatch
import functools
import json
import re
from pathlib import Path

import sorting
from formats import license_name

HOME = Path(__file__).resolve().parent.parent  # all paths start here
SYSTEM_ORDER = ["windows", "macos", "linux", "android", "ios"]


class DataError(Exception):
    pass


def load(path):
    try:
        return json.loads((HOME / path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise DataError(f"{path} is missing.") from None
    except json.JSONDecodeError as error:
        raise DataError(f"{path} is not valid JSON: {error}") from None


def load_catalog():
    try:
        return sorting.read_catalog((HOME / "data/catalog.txt").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise DataError("data/catalog.txt is missing.") from None
    except sorting.CatalogError as error:
        raise DataError(str(error)) from None


def known():
    """What lookup.py found out online, if it was ever started."""
    return load("data/known.json") if (HOME / "data/known.json").exists() else {}


def known_key(p):
    """A copy from a Git address is not the library of the same name in the public list."""
    copy = p.get("url") if not p["id"].startswith("swift:") else ""
    return f'{p["id"]}@{p["version"]}' + (f" {copy}" if copy else "")


def app_ids():
    return sorted(p.stem for p in (HOME / "data/apps").glob("*.json"))


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def pick(value, lang):
    return value.get(lang, value.get("en", "")) if isinstance(value, dict) else value


# ---------------------------------------------------------------- licenses

def license_group(text, taxonomy):
    """Of "A OR B" the freer one counts, of "A AND B" the stricter one."""
    order = taxonomy["licenses"]
    names = taxonomy["license_names"]
    text = re.sub(r"\s*/\s*", " OR ", text or "")
    text = re.sub(r"\s+WITH\s+[\w.\-]+", "", text)
    tokens = re.findall(r"\(|\)|\bOR\b|\bAND\b|(?:(?!\bOR\b|\bAND\b)[^()])+", text)
    tokens = [t.strip() for t in tokens if t.strip()]
    pos = 0

    def single(name):
        if name.lower() in (n.lower() for n in names["permissive"]):
            return 0
        if re.match(rf"({'|'.join(names['copyleft'])})\b", name, re.I):
            return 1
        if any(mark in name.lower() for mark in names["special"]):
            return 2
        return 3

    def either():
        nonlocal pos
        values = [both()]
        while pos < len(tokens) and tokens[pos] == "OR":
            pos += 1
            values.append(both())
        return min(values)

    def both():
        nonlocal pos
        values = [one()]
        while pos < len(tokens) and tokens[pos] == "AND":
            pos += 1
            values.append(one())
        return max(values)

    def one():
        nonlocal pos
        if pos >= len(tokens):
            return 3
        token = tokens[pos]
        pos += 1
        if token == "(":
            value = either()
            pos += 1
            return value
        return single(token)

    return order[either()]


def strictest(groups, taxonomy):
    return max(groups, key=taxonomy["licenses"].index, default="unclear")


# ---------------------------------------------------------------- one app

def unique(values):
    result = []
    for v in values:
        if v and v not in result:
            result.append(v)
    return result


def load_app(app_id, taxonomy=None, catalog=None):
    taxonomy = taxonomy or load("data/taxonomy.json")
    catalog = catalog or load_catalog()
    app = load(f"data/apps/{app_id}.json")
    if app.get("id") != app_id or slug(app_id) != app_id:
        raise DataError(f'data/apps/{app_id}.json: "id" has to be the file name, in small letters, digits and hyphens.')
    scan = load(f"data/scans/{app_id}.json")
    owner, online = sorting.owners(catalog), known()
    fits = lambda p, patterns: any(fnmatch.fnmatchcase(p["id"], n) for n in patterns)
    by_hand = [n for extra in app.get("extras", []) for n in extra.get("packages", [])] + app.get("leave_out", [])
    grouped = {}
    for p in scan["direct"] + scan["indirect"]:
        more = online.get(known_key(p), {})
        p["license"] = license_name(p["license"]) or more.get("license", "")
        p["about"] = p.get("about") or more.get("about", "")
    for p in scan["direct"]:
        if fits(p, by_hand):
            continue
        if fits(p, app.get("only_build", [])):
            p["kind"] = "build"
        item = owner(p["id"])
        if not item:
            group = sorting.by_rule(p)
            item = {"id": p["id"], "name": short_name(p["id"]), "function": group or "unsorted", "by_rule": bool(group),
                    "use": {"en": p["about"]} if p["about"] else {}}
        grouped.setdefault(item["id"], (item, []))[1].append(p)
    components = []
    for item, packages in grouped.values():
        runtime = [p for p in packages if p["kind"] == "runtime"]
        shown = runtime or packages
        own = app.get("overrides", {}).get(item["id"], {})
        ecosystem, name = (shown[0]["id"]).split(":", 1)
        info = taxonomy["ecosystems"][ecosystem]
        systems = set() if all(p["systems"] for p in shown) else None
        if systems is not None:
            for p in shown:
                systems |= set(p["systems"])
        components.append({
            "id": item["id"], "name": item["name"],
            "function": item["function"] if runtime else "build",
            "by_rule": item.get("by_rule", False),
            "parts": sorted({q for p in shown for q in p.get("parts", ["."])}),
            "language": item.get("language") or info["language"],
            "license_group": own.get("license_group") or item.get("license_group")
                or strictest([license_group(l, taxonomy) for l in unique([own.get("license")]) or [p["license"] for p in shown]], taxonomy),
            "url": item.get("url") or shown[0].get("url") or info["url"].format(name=name, group=name.partition(":")[0], artifact=name.rpartition(":")[2]),
            "use": own.get("use") or item["use"], "general_use": item["use"], "note": own.get("note"),
            "systems": sorted(systems, key=SYSTEM_ORDER.index) if systems else None,
            "versions": unique(p["version"] for p in shown),
            "packages": [{"name": p["id"].split(":", 1)[1], "version": p["version"]} for p in shown],
            "license": unique([own.get("license")]) or unique(p["license"] for p in shown) or unique([item.get("license")]), "variants": None,
            "by_hand": False, "private": "function" in item and "line" not in item and any(own_name(p) for p in shown),
        })
    for extra in app.get("extras", []):
        variants = extra.get("variants")
        licenses = unique([extra.get("license")] + [v.get("license") for v in variants or []])
        components.append({
            "id": extra.get("id") or slug(extra["name"]), "name": extra["name"], "function": extra["function"],
            "language": extra.get("language", "other"),
            "license_group": extra.get("license_group")
                or strictest([license_group(l if isinstance(l, str) else l["en"], taxonomy) for l in licenses], taxonomy),
            "url": extra.get("url", ""), "use": extra["use"], "general_use": extra["use"], "note": extra.get("note"),
            "systems": extra.get("systems") or ([v["system"] for v in variants] if variants else None),
            "versions": [v["version"] for v in variants] if variants else [extra["version"]] if extra.get("version") else [],
            "packages": [], "license": licenses, "variants": variants, "by_hand": True, "by_rule": False, "parts": ["."],
            "private": extra.get("private", False),
        })
    components.sort(key=lambda c: c["name"].lower())
    offline = app.get("offline")
    if not offline and any(c["function"] == "online" and not c["by_rule"] for c in components):  # a rule only guesses
        offline = False
    parts = part_names([c for c in components if c["function"] != "build"])
    for c in components:
        c["parts"] = sorted({parts[q] for q in c["parts"] if q in parts}) if len(set(parts.values())) > 1 else []
    return {
        "id": app["id"], "name": app["name"], "summary": app.get("summary", {}), "version": scan.get("app_version", ""),
        "offline": offline, "as_of": scan["date"], "complete": scan["complete"], "gaps": scan.get("gaps", []),
        "parts": sorted({q for c in components for q in c["parts"]}),
        "components": components,
        "indirect": [{"name": p["id"].split(":", 1)[1], "version": p["version"], "license": p["license"],
                      "via": p["via"], "kind": p["kind"], "private": own_name(p), "ecosystem": p["id"].split(":", 1)[0]} for p in scan["indirect"]],
    }


def own_name(p):
    """Files, images and libraries straight from a Git address can carry the name of the app or of its maker."""
    system = p["id"].split(":", 1)[0]
    return system in ("file", "docker", "xcode", "cmake") or bool(p.get("url")) and system != "swift"


def short_name(package_id):
    """'gradle:androidx.media3:media3-ui' -> 'media3-ui', 'docker:ghcr.io/x/y' -> 'y', 'go:github.com/a/b/v2' -> 'a/b'"""
    system, name = package_id.split(":", 1)
    if system in ("gradle", "maven"):
        return name.rpartition(":")[2]
    if system == "docker":
        return name.rpartition("/")[2]
    if system == "go":
        return re.sub(r"^[\w.\-]+\.\w+/|/v\d+$", "", name) or name
    return name


MANY = {"packages", "apps", "libs", "crates", "modules", "projects", "js", "src", "services", "native", "mobile"}


def part_names(components):
    """{folder: the part of the project it belongs to}: 'mobile/packages/ui' -> 'mobile', 'packages/cli' -> 'packages/cli'"""
    folders = {q for c in components for q in c["parts"]}
    def name(path, depth):
        steps = path.split("/")
        while depth == 1 and len(steps) > 1 and steps[0] in MANY - {"native", "mobile"}:
            depth = 2
        return "/".join(steps[:depth])
    names = {f: name(f, 1) for f in folders}
    return names if len(set(names.values())) <= 14 else {f: f.split("/")[0] for f in folders}


def anonymous(app, number, names=()):
    """Without everything that names the app or says what it does with a library.
    names: of all apps; a library that has one of them in its own name is left out."""
    letter = chr(ord("A") + number) if number < 26 else str(number + 1)
    words = [w for n in {app["name"], app["id"], *names} for w in (n, slug(n), slug(n).replace("-", "")) if len(w) > 2]
    tells = re.compile("|".join(map(re.escape, words)) or r"(?!)", re.I)
    plain = lambda v: v.partition("+")[0] if isinstance(v, str) else v  # "0.1.10+my-app.3" is a build made for one app
    hidden, components, indirect = set(), [], []
    for c in app["components"]:
        kept = [p for p in c["packages"] if not tells.search(p["name"])]
        if c.get("private") or (c["packages"] and not kept) or tells.search(c["name"]):
            hidden |= {p["name"] for p in c["packages"]}
            continue
        hidden |= {p["name"] for p in c["packages"] if p not in kept}
        url = "" if tells.search(c["url"]) else c["url"]
        kept = [dict(p, version=plain(p["version"])) for p in kept]
        components.append(dict(c, packages=kept, versions=unique(plain(v) for v in c["versions"]), url=url, use=c["general_use"], note=None, parts=[]))
    hidden |= {p["name"] for p in app["indirect"] if p.get("private") or tells.search(p["name"])}
    for p in app["indirect"]:
        if p["name"] not in hidden:
            indirect.append(dict(p, version=plain(p["version"]), via=[v for v in p["via"] if v not in hidden]))
    return {**app, "gaps": [{"kind": "some"}] if app["gaps"] else [], "parts": [], "id": f"app-{letter.lower()}", "name": f"App {letter}", "summary": {}, "version": "",
            "components": components, "indirect": indirect}


def without(app, show):
    """Leaves out what a made file should not hold at all, so that it is not in its source either."""
    app = dict(app)
    if not show["version"]:
        app["version"] = ""
    if not show["summary"]:
        app["summary"] = {}
    if not show["brought"]:
        app.update(indirect=[], complete=True)
    if not show["tools"]:
        kept = [c for c in app["components"] if c["function"] != "build"]
        used = {p["name"] for c in kept for p in c["packages"]}
        gone = {p["name"] for c in app["components"] for p in c["packages"]} - used
        app.update(components=kept, indirect=[dict(p, via=[v for v in p["via"] if v not in gone]) for p in app["indirect"] if p["kind"] != "build"])
    return app


# ---------------------------------------------------------------- views

def single_view(app):
    """What a page shows: components, each with the apps that use it."""
    return {"title_app": app["name"], "app": app, "apps": [app], "offline": app["offline"], "as_of": app["as_of"],
            "components": [dict(c, uses=[dict(c, app=app["name"])]) for c in app["components"]],
            "indirect": [dict(p, app=None) for p in app["indirect"]], "complete": app["complete"], "gaps": app["gaps"], "parts": app["parts"]}


def overview_view(apps, taxonomy):
    merged = {}
    for app in apps:
        for c in app["components"]:
            merged.setdefault(c["id"], []).append(dict(c, app=app["name"]))
    components = []
    for uses in merged.values():
        main = next((u for u in uses if u["function"] != "build"), uses[0])
        components.append({**main, "uses": uses, "note": None,
                           "license_group": strictest([u["license_group"] for u in uses], taxonomy),
                           "versions": unique(v for u in uses for v in u["versions"])})
    components.sort(key=lambda c: c["name"].lower())
    return {"title_app": None, "app": None, "apps": apps, "gaps": [], "parts": [],
            "offline": True if all(a["offline"] for a in apps) else False if any(a["offline"] is False for a in apps) else None,
            "as_of": max(a["as_of"] for a in apps), "components": components,
            "indirect": [dict(p, app=a["name"]) for a in apps for p in a["indirect"]],
            "complete": all(a["complete"] for a in apps)}
