"""PHP: composer.json and composer.lock."""
import json

from . import Direct, package, split_graph

ECOSYSTEM = "composer"
COMPLETE = True


def is_root(files):
    return {"composer.json", "composer.lock"} <= files


def read(root):
    manifest, lock = (json.loads((root / f).read_text(encoding="utf-8")) for f in ("composer.json", "composer.lock"))
    packages = {p["name"]: p for p in lock.get("packages", []) + lock.get("packages-dev", [])}
    direct = Direct()
    for field, kind in (("require-dev", "build"), ("require", "runtime")):
        for n in manifest.get(field, {}):
            if n in packages:
                direct.add(n, kind)
    edges = {n: [d for d in p.get("require", {}) if d in packages] for n, p in packages.items()}
    return split_graph(direct, edges, set(), lambda n, **more: package(
        ECOSYSTEM, n, packages[n]["version"].lstrip("v"), " OR ".join(packages[n].get("license", [])),
        about="" if "via" in more else (packages[n].get("description") or "")[:200], **more), lambda n: n)
