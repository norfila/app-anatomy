"""C and C++ with vcpkg: vcpkg.json. Versions are given only where the project sets
them, itself or with its own build recipes; else vcpkg's own list decides."""
import json
import re

from . import Direct, package, text_of, walk

ECOSYSTEM = "vcpkg"
COMPLETE = False
MARKS = (("windows", "windows"), ("macos", "osx"), ("linux", "linux"), ("android", "android"), ("ios", "ios"))


def is_root(files):
    return "vcpkg.json" in files and "portfile.cmake" not in files


def version_of(p):
    return next((str(p[k]).split("#")[0] for k in ("version", "version-semver", "version-string", "version-date") if p.get(k)), "")


def systems_of(platform):
    if not platform or "!" in platform:
        return None
    return [s for s, mark in MARKS if re.search(rf"\b{mark}\b", platform)] or None


def read(root):
    data = json.loads(text_of(root / "vcpkg.json"))
    recipes = {}
    for folder, files in walk(root):
        if {"vcpkg.json", "portfile.cmake"} <= set(files):
            p = json.loads(text_of(folder / "vcpkg.json"))
            recipes[p.get("name", folder.name)] = p
    fixed = {p["name"]: version_of(p) for p in data.get("overrides", [])}
    direct, least = Direct(), {}
    wishes = [(d, False) for d in data.get("dependencies", [])]
    for name, feature in (data.get("features") or {}).items():
        wishes += [(d, bool(re.search("test", name))) for d in feature.get("dependencies", [])]
    for wish, test in wishes:
        wish = {"name": wish} if isinstance(wish, str) else wish
        name = wish["name"]
        if name.startswith("vcpkg-"):
            continue
        least[name] = ">=" + wish["version>="].split("#")[0] if wish.get("version>=") else least.get(name, "")
        direct.add(name, "build" if test or wish.get("host") else "runtime", systems_of(wish.get("platform")))
    return {"direct": [package(ECOSYSTEM, n, fixed.get(n) or version_of(recipes.get(n, {})) or least[n], (recipes.get(n) or {}).get("license") or "",
                               about=str((recipes.get(n) or {}).get("description") or "")[:200] if not isinstance((recipes.get(n) or {}).get("description"), list) else "", **more)
                       for n, more in direct.items()], "indirect": []}
