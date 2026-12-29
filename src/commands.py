"""Shows what an app is made of. Python 3.11 or newer, nothing to install.

    python3 app-anatomy.py ui                     the page to click on, the same as a double click on "App Anatomy"
    python3 app-anatomy.py add ../my-app          take in a new app and make its page
    python3 app-anatomy.py scan [app ...]         read the package files again
    python3 app-anatomy.py todo [app ...]         what is left for a person or an AI
    python3 app-anatomy.py hints APP              where to look for what no package file names
    python3 app-anatomy.py check                  is everything complete and up to date?
    python3 app-anatomy.py build [--anonymous]    make the pages, website parts and pictures
    python3 app-anatomy.py save [APP] --as png    save a page or picture, with a choice of what it shows; see "save --help"
    python3 app-anatomy.py find NAME [VERSION]    which apps use this library?
    python3 app-anatomy.py lookup [app ...]       look up licenses that no file names; the only one that goes online

On Windows write "py" instead of "python3". The apps' folders are only read; guard.py
refuses everything else.
"""
import guard

guard.install()  # first, so that it covers everything below

import argparse
import datetime
import fnmatch
import json
import os
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import coverage
import model
import render
import sorting
import versions
from model import HOME, DataError, load, load_app
from readers import ReadError, read_project


def save(path, data):
    path = HOME / path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def chosen(names):
    known = model.app_ids()
    for name in names:
        if name not in known:
            raise DataError(f'There is no app "{name}". Known: {", ".join(known) or "none yet"}.')
    return names or known


def clear(folder):
    for here, dirs, files in os.walk(folder, topdown=False):
        for name in files:
            os.remove(os.path.join(here, name))
        for name in dirs:
            path = os.path.join(here, name)
            os.remove(path) if os.path.islink(path) else os.rmdir(path)


def own_version(app):
    if not app.get("version_from"):
        return ""
    path = (HOME / app["repo"] / app["version_from"])
    if not path.exists():
        raise DataError(f'{app["id"]}: version_from names {app["version_from"]}, which is not there.')
    return versions.read(path)


def read_app(app_id):
    app = load(f"data/apps/{app_id}.json")
    return {"date": datetime.date.today().isoformat(), "app_version": own_version(app), **read_project(HOME / app["repo"])}


# ---------------------------------------------------------------- commands

def add(args):
    repo = Path(args.repo).resolve()
    app_id = model.slug(args.id or repo.name)
    if not app_id:
        raise DataError("Give the app a short name with --id, made of letters and digits.")
    if (HOME / f"data/apps/{app_id}.json").exists():
        raise DataError(f'"{app_id}" is already there. To read it again: scan {app_id}')
    read_project(repo)
    version_from, version = versions.find(repo)
    try:
        where = Path(os.path.relpath(repo, HOME)).as_posix()
    except ValueError:  # another drive on Windows
        where = repo.as_posix()
    save(f"data/apps/{app_id}.json", {"id": app_id, "name": args.name or repo.name.replace("-", " ").title(),
                                "summary": {"en": "", "de": ""}, "repo": where, "version_from": version_from,
                                "offline": None, "overrides": {}, "extras": []})
    print(f"Added data/apps/{app_id}.json. " + (f"Version {version}, from {version_from}." if version else "Its version was not found; name the file in version_from."))
    args.apps, args.anonymous = [app_id], False
    scan(args)
    build(args)


def scan(args):
    for app_id in chosen(args.apps):
        new = read_app(app_id)
        old = load(f"data/scans/{app_id}.json") if (HOME / f"data/scans/{app_id}.json").exists() else None
        save(f"data/scans/{app_id}.json", new)
        print(f'{app_id}: {len(new["direct"])} direct, {len(new["indirect"])} brought along ({", ".join(new["readers"])})')
        for line in changes(old, new) if old else []:
            print("  " + line)
    args.apps, args.all = args.apps, False
    todo(args)


def changes(old, new):
    def versions(data):
        found = {}
        for p in data["direct"]:
            found.setdefault(p["id"], set()).add(p["version"])
        return found
    a, b = versions(old), versions(new)
    lines = [f"new: {k} {', '.join(sorted(b[k]))}" for k in sorted(b.keys() - a.keys())]
    lines += [f"gone: {k}" for k in sorted(a.keys() - b.keys())]
    lines += [f"changed: {k} {', '.join(sorted(a[k]))} -> {', '.join(sorted(b[k]))}" for k in sorted(a.keys() & b.keys()) if a[k] != b[k]]
    pairs = lambda d: {(p["id"], p["version"]) for p in d["indirect"]}
    moved = len(pairs(old) ^ pairs(new))
    if moved:
        lines.append(f"{moved} differences in what is brought along")
    if old.get("app_version") != new.get("app_version"):
        lines.append(f'app version: {old.get("app_version")} -> {new.get("app_version")}')
    return lines


def unsorted(apps=None):
    """[(package, group by rule or None)] of all that is not in the catalog and is in an app."""
    owner, online, found = sorting.owners(model.load_catalog()), model.known(), {}
    for app_id in apps or model.app_ids():
        app = load(f"data/apps/{app_id}.json")
        skip = [n for e in app.get("extras", []) for n in e.get("packages", [])] + app.get("leave_out", []) + app.get("only_build", [])
        path = HOME / f"data/scans/{app_id}.json"
        for p in load(f"data/scans/{app_id}.json")["direct"] if path.exists() else []:
            if p["kind"] == "runtime" and not owner(p["id"]) and not any(fnmatch.fnmatchcase(p["id"], n) for n in skip):
                p["about"] = p.get("about") or online.get(model.known_key(p), {}).get("about", "")
                found[p["id"]] = p, sorting.by_rule(p)
    return [found[k] for k in sorted(found)]


def todo(args):
    """Names libraries only, not the app, so the list can be given to an AI on its own."""
    apps = chosen(args.apps) if args.apps else None
    left = unsorted(apps)
    open_, ruled = [p for p, group in left if not group], [(p, group) for p, group in left if group]
    if open_:
        print(f"\nNot sorted ({len(open_)}), write them into data/catalog.txt:")
        for p in open_:
            print(f'  {p["id"]}' + (f' | {p["about"][:90]}' if p["about"] else ""))
    if ruled:
        print(f"\n{len(ruled)} are not in data/catalog.txt, but sorted by rule" + (":" if args.all else ". To check them: todo --all"))
        for p, group in ruled if args.all else []:
            print(f'  {group}: {p["id"]}' + (f' | {p["about"][:90]}' if p["about"] else ""))
    if not left:
        print("Every library is in the catalog.")
    texts = load("src/locales/en.json")["gaps"]
    for app_id in apps or []:
        for g in load(f"data/scans/{app_id}.json").get("gaps", []):
            print(f'Not understood in {app_id}: {texts[g["kind"]].format(**g)}' + (f' ({g["why"]})' if g.get("why") else ""))


def hints(args):
    """For extras: what the code points to, without reading all of it."""
    app_id, = chosen([args.app])
    app, data = load(f"data/apps/{app_id}.json"), load(f"data/scans/{app_id}.json")
    print(f'Version: {data.get("app_version") or "not found"} ({app.get("version_from") or "no file"})')
    for line in coverage.hints(HOME / app["repo"]):
        print(line)


def check(args):
    problems, notes = [], []
    taxonomy, catalog, langs = load("data/taxonomy.json"), model.load_catalog(), load("settings.json")["languages"]
    for lang in langs:
        texts, first = load(f"src/locales/{lang}.json"), load(f"src/locales/{langs[0]}.json")
        for key in first.keys() ^ texts.keys():
            problems.append(f"src/locales/{lang}.json: {key} is missing or not needed")
        for table in ("functions", "languages"):
            for key in taxonomy[table]:
                if key not in texts[table]:
                    problems.append(f"src/locales/{lang}.json: no name for {key}")

    def details(where, entry):
        for lang in langs:
            if not entry.get("use", {}).get(lang):
                problems.append(f"{where}: no text in \"use\" for {lang}")
        if entry.get("function") not in taxonomy["functions"][:-1]:
            problems.append(f'{where}: unknown function "{entry.get("function")}"')
        if entry.get("language", "other") not in taxonomy["languages"]:
            problems.append(f'{where}: unknown language "{entry.get("language")}"')
        if entry.get("license_group", "special") not in taxonomy["licenses"]:
            problems.append(f'{where}: unknown license_group "{entry.get("license_group")}"')
        if entry.get("url") and not entry["url"].startswith("https://"):
            problems.append(f"{where}: the address has to start with https://")

    seen, ids = {}, set()
    for item in catalog["items"]:
        details(f'data/catalog.txt, line {item["line"]}, {item["id"]}', item)
        if item["id"] in ids:
            problems.append(f'data/catalog.txt: {item["id"]} is there twice')
        ids.add(item["id"])
        for p in item["packages"]:
            if p in seen:
                problems.append(f'data/catalog.txt: {p} is in {seen[p]} and {item["id"]}')
            seen[p] = item["id"]
    left = unsorted()
    problems += [f'{p["id"]} is not sorted' for p, group in left if not group]
    if any(group for _, group in left):
        notes.append(f"{sum(bool(group) for _, group in left)} libraries are sorted by rule only: todo --all")
    for app_id in model.app_ids():
        app = load(f"data/apps/{app_id}.json")
        for extra in app.get("extras", []):
            details(f'data/apps/{app_id}.json, {extra["name"]}', extra)
        for key in app.get("overrides", {}).keys() - ids:
            problems.append(f"data/apps/{app_id}.json: overrides names {key}, which is not in the catalog")
        for lang in langs:
            if not app.get("summary", {}).get(lang):
                problems.append(f"data/apps/{app_id}.json: no summary for {lang}")
        whole = load_app(app_id, taxonomy, catalog)
        if app.get("offline") and any(c["function"] == "online" for c in whole["components"]):
            problems.append(f"{app_id}: says offline, but has an entry that goes online")
        unclear = [c["name"] for c in whole["components"] if c["license_group"] == "unclear" and c["function"] != "build"]
        if unclear:
            notes.append(f'{app_id}: {len(unclear)} licenses are not checked, such as {", ".join(unclear[:3])}. "lookup" can look them up online')
        if whole["offline"] is None:
            notes.append(f'{app_id}: nobody has checked yet whether it goes online ("offline" in data/apps/{app_id}.json)')
        if whole["gaps"]:
            notes.append(f'{app_id}: {len(whole["gaps"])} things were not understood: todo {app_id}')
        if not (HOME / app["repo"]).is_dir():
            notes.append(f"{app_id}: its folder is not on this computer, so its versions were not compared")
            continue
        problems += [f"{app_id} is out of date, run scan: {line}" for line in changes(load(f"data/scans/{app_id}.json"), read_app(app_id))]
    for line in notes:
        print("Note: " + line)
    for line in problems:
        print("Problem: " + line)
    print(f"{len(model.app_ids())} apps checked, {len(problems)} problems.")
    return 1 if problems else 0


def prepare(anonymous=False, show=None):
    """What pages and pictures are drawn from: real and shown apps, views [(folder, name, view)], texts and settings."""
    taxonomy, catalog, settings = load("data/taxonomy.json"), model.load_catalog(), load("settings.json")
    # the owner's name tells whose app it is, so an anonymous page has it only if someone asks for it
    show = show or {**render.SHOW, "copyright": not anonymous, "owner": "" if anonymous else settings.get("copyright", "")}
    texts = {lang: load(f"src/locales/{lang}.json") for lang in settings["languages"]}
    real = [load_app(i, taxonomy, catalog) for i in model.app_ids()]
    if not real:
        raise DataError("There is no app yet. Start with: add ../my-app")
    apps = [model.anonymous(a, n, [r["name"] for r in real] + [r["id"] for r in real]) for n, a in enumerate(real)] if anonymous else real
    shown = [model.without(a, show) for a in apps]
    views = [(a["id"] + "/", a["id"], model.single_view(a)) for a in shown] + [("", "overview", model.overview_view(shown, taxonomy))]
    for _, _, view in views:
        view["show"] = show
    return SimpleNamespace(real=real, apps=apps, views=views, taxonomy=taxonomy, texts=texts, settings=settings)


def refuse_names(files, real):
    """Stops if an anonymous file still names an app."""
    for path, text in files.items():  # a page holds its pictures packed, but they are files as well
        small = text.lower()
        for app in real:
            if app["name"].lower() not in small and app["id"].lower() not in small:
                continue
            if re.search(rf"(?<![\w-])({re.escape(app['name'])}|{re.escape(app['id'])})(?![\w-])", text, re.I):
                raise DataError(f'Nothing was written: {path} would still name "{app["name"]}". Look for it in data/catalog.txt and in "extras", '
                                'or set "private": true for that entry.')


def content(anonymous=False, show=None, only=None):
    """(apps, {path: text}) of all files. only: just what belongs to this app, "" for the page of all apps."""
    made, files = prepare(anonymous, show), {}
    taxonomy, texts = made.taxonomy, made.texts
    for folder, name, view in made.views:
        if only is not None and folder != (only and only + "/"):
            continue
        images, with_tools = {"name": name}, any(c["function"] == "build" for c in view["components"])
        for lang, text in texts.items():
            for grouping in render.GROUPINGS:
                for theme in ("light", "dark"):
                    for build_tools in (False, True)[:1 + with_tools]:
                        key = f"{lang}-{grouping}-{theme}" + ("-build" if build_tools else "")
                        files[f"{folder}images/{key}.svg"] = images[key] = render.picture(view, taxonomy, text, lang, grouping, theme, build_tools)
            if folder:
                files[f"{folder}embed.{lang}.html"] = render.block(view, taxonomy, text, lang, made.settings["embed_theme"], level=3) + "\n"
        files[f"{folder}index.html"] = render.page(view, taxonomy, texts, images)
    files["embed/app-anatomy.css"] = (HOME / "src/view/app-anatomy.css").read_text(encoding="utf-8") + render.colors(taxonomy)
    files["embed/app-anatomy.js"] = (HOME / "src/view/app-anatomy.js").read_text(encoding="utf-8")
    if anonymous:
        refuse_names(files, made.real)
    return made.real, made.apps, files


def build(args):
    real, apps, files = content(args.anonymous)
    out = HOME / "out" / ("anonymous" if args.anonymous else "apps")
    if args.anonymous:
        for a, app in zip(apps, real):
            hidden = len(app["components"]) - len(a["components"]) + len(app["indirect"]) - len(a["indirect"])
            if hidden:
                print(f'{a["name"]} ({app["name"]}): {hidden} left out, because their names could give the app away')
    clear(out)
    for path, text in files.items():
        (out / path).parent.mkdir(parents=True, exist_ok=True)
        (out / path).write_text(text, encoding="utf-8", newline="\n")
    print(f"{len(apps)} apps written. Open {out / 'index.html'}")


def find(args):
    name, hits = args.name.lower(), 0
    for app_id in model.app_ids():
        app, scan_ = load_app(app_id), load(f"data/scans/{app_id}.json")
        for part, how in (("direct", "used directly"), ("indirect", "brought along")):
            for p in scan_[part]:
                if name in p["id"].split(":", 1)[1].lower() and (not args.version or p["version"].startswith(args.version)):
                    via = f' by {", ".join(p["via"][:5])}{" and others" if len(p["via"]) > 5 else ""}' if p.get("via") else ""
                    print(f'{app["name"]}: {p["id"]} {p["version"]}, {how}{via}{", build only" if p["kind"] == "build" else ""}')
                    hits += 1
        for c in app["components"]:
            versions = ", ".join(model.pick(v, "en") for v in c["versions"])
            if c["by_hand"] and name in c["name"].lower() and (not args.version or args.version in versions):
                print(f'{app["name"]}: {c["name"]} {versions or "(version not stated)"}, entered by hand')
                hits += 1
    if not hits:
        print("No app uses it, as far as the package files and the entries made by hand say.")


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("add")
    p.add_argument("repo")
    p.add_argument("--name")
    p.add_argument("--id")
    commands.add_parser("scan").add_argument("apps", nargs="*")
    p = commands.add_parser("todo")
    p.add_argument("apps", nargs="*")
    p.add_argument("--all", action="store_true")
    commands.add_parser("hints").add_argument("app")
    commands.add_parser("check")
    commands.add_parser("build").add_argument("--anonymous", action="store_true")
    p = commands.add_parser("find")
    p.add_argument("name")
    p.add_argument("version", nargs="?")
    args = parser.parse_args()
    try:
        return {"add": add, "scan": scan, "todo": todo, "hints": hints, "check": check, "build": build, "find": find}[args.command](args) or 0
    except (DataError, ReadError, guard.Refused) as error:
        print(error, file=sys.stderr)
        return 2
