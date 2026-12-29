""".NET: PackageReference in project files, central versions, and packages.lock.json for
the rest. Licenses come from NuGet's copies of the packages on this computer."""
import json
import os
import re
from pathlib import Path

from . import Direct, package, split_graph

ECOSYSTEM = "nuget"
COMPLETE = True


def is_root(files):
    return any(f.endswith((".csproj", ".fsproj", ".vbproj")) for f in files)


def attribute(tag, name):
    m = re.search(rf"""\b{name}\s*=\s*["']([^"']*)["']""", tag)
    return m[1] if m else ""


def license_of(name, version):
    store = Path(os.environ.get("NUGET_PACKAGES") or Path.home() / ".nuget" / "packages")
    path = store / name.lower() / version.lower() / (name.lower() + ".nuspec")
    m = path.exists() and re.search(r"<license type=\"expression\">([^<]+)</license>", path.read_text(encoding="utf-8-sig", errors="replace"))
    return m[1] if m else ""


def read(root):
    central = {}
    for folder in (root, *root.parents):
        path = folder / "Directory.Packages.props"
        if path.exists():
            central = {attribute(t, "Include"): attribute(t, "Version")
                       for t in re.findall(r"<PackageVersion\b[^>]*>", path.read_text(encoding="utf-8-sig"))}
            break
        if (folder / ".git").exists():
            break
    wanted = {}
    for path in sorted(root.glob("*.*proj")):
        for tag, body in re.findall(r"<PackageReference\b([^>]*?)(?:/>|>(.*?)</PackageReference>)", path.read_text(encoding="utf-8-sig"), re.S):
            name = attribute(tag, "Include")
            inner = re.search(r"<Version>([^<]+)", body)
            private = "PrivateAssets" in tag + body and "all" in (tag + body).lower()
            if name:
                wanted[name] = (attribute(tag, "Version") or (inner[1] if inner else "") or central.get(name, ""),
                                "build" if private or re.search(r"test", path.stem, re.I) else "runtime")
    locked, edges = {}, {}
    lock = root / "packages.lock.json"
    if lock.exists():
        for group in json.loads(lock.read_text(encoding="utf-8-sig"))["dependencies"].values():
            for name, p in group.items():
                if p["type"] != "Project":
                    locked[name] = p.get("resolved", "")
                    edges[name] = list(p.get("dependencies", {}))
    direct = Direct()
    for n, (_, kind) in wanted.items():
        direct.add(n, kind)

    def make(name, **more):
        version = locked.get(name) or wanted.get(name, ("",))[0]
        return package(ECOSYSTEM, name, version, license_of(name, version), **more)

    return {**split_graph(direct, edges, set(), make, lambda n: n), "complete": lock.exists()}
