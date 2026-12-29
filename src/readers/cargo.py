"""Rust: Cargo.lock and Cargo.toml. Licenses come from the copies of the
libraries that Cargo keeps on this computer; one that is not there has none."""
import os
import re
import tarfile
import tomllib
from pathlib import Path

from . import SYSTEMS, Direct, below, git_page, package, split_graph, walk

ECOSYSTEM = "cargo"
COMPLETE = True


def is_root(files):
    return {"Cargo.lock", "Cargo.toml"} <= files


def load(path):
    return tomllib.loads(Path(path).read_text(encoding="utf-8"))


def cfg_systems(target):
    """The desktop systems a [target.'...'] table applies to; None = all."""
    if not target.startswith("cfg("):
        return [s for s, mark in zip(SYSTEMS, ("windows", "apple-darwin", "linux")) if mark in target] or None
    tokens = re.findall(r'"[^"]*"|[\w.]+|[(),=]', target)
    pos = 0

    def test(system):
        nonlocal pos
        word = tokens[pos]
        pos += 1
        following = tokens[pos] if pos < len(tokens) else ""
        if following == "(":
            pos += 1
            values = []
            while tokens[pos] != ")":
                if tokens[pos] == ",":
                    pos += 1
                else:
                    values.append(test(system))
            pos += 1
            return not values[0] if word == "not" else any(values) if word == "any" else all(values)
        if following == "=":
            value = tokens[pos + 1].strip('"')
            pos += 2
            if word == "target_os":
                return value == system
            if word == "target_family":
                return value == ("windows" if system == "windows" else "unix")
            return True
        return {"unix": system != "windows", "windows": system == "windows"}.get(word, True)

    result = []
    for system in SYSTEMS:
        pos = 0
        if test(system):
            result.append(system)
    return None if len(result) == len(SYSTEMS) else result


def about_crate(name, version):
    registry = Path(os.environ.get("CARGO_HOME") or Path.home() / ".cargo") / "registry"
    data = None
    for path in registry.glob(f"src/*/{name}-{version}/Cargo.toml"):
        data = path.read_bytes()
        break
    else:
        for path in registry.glob(f"cache/*/{name}-{version}.crate"):
            with tarfile.open(path) as archive:
                data = archive.extractfile(f"{name}-{version}/Cargo.toml").read()
            break
    p = tomllib.loads(data.decode("utf-8"))["package"] if data else {}
    return p.get("license", ""), re.sub(r"\s+", " ", p.get("description", "")).strip()[:200]


def read(root):
    locked = load(root / "Cargo.lock")["package"]
    own = {(p["name"], p["version"]) for p in locked if "source" not in p}
    pages = {(p["name"], p["version"]): git_page(p["source"]) for p in locked if p.get("source", "").startswith("git+")}
    by_name = {}
    for p in locked:
        by_name.setdefault(p["name"], []).append((p["name"], p["version"]))

    def pick(text):
        """An entry of "dependencies" in Cargo.lock: 'name', or 'name version' if there are several."""
        parts = text.split(" ")
        return (parts[0], parts[1]) if len(parts) > 1 else by_name[parts[0]][0]

    edges = {(p["name"], p["version"]): [pick(d) for d in p.get("dependencies", [])] for p in locked}
    shared = load(root / "Cargo.toml").get("workspace", {}).get("dependencies", {})
    direct, seen = Direct(), set()
    for folder, files in walk(root):
        if "Cargo.toml" not in files:
            continue
        toml = load(folder / "Cargo.toml")
        name = toml.get("package", {}).get("name")
        me = next((k for k in own if k[0] == name), None)
        if not me:
            continue
        seen.add(me)
        for part, systems in [(toml, None)] + [(t, cfg_systems(n)) for n, t in toml.get("target", {}).items()]:
            for table, kind in (("dependencies", "runtime"), ("dev-dependencies", "build"), ("build-dependencies", "build")):
                for key, spec in part.get(table, {}).items():
                    if isinstance(spec, dict) and spec.get("workspace"):
                        spec = shared.get(key, {})
                    real = spec.get("package", key) if isinstance(spec, dict) else key
                    wanted = re.sub(r"^[\s=^~]*", "", spec if isinstance(spec, str) else spec.get("version", ""))
                    found = [d for d in edges[me] if d[0].replace("_", "-") == real.replace("_", "-")]
                    if len(found) > 1:
                        found = [d for d in found if d[1].startswith(wanted)] or found
                    if not found or found[0] in own:
                        continue
                    direct.add(found[0], kind, systems, below(folder, root))
    # A part of the project that is not in this copy, such as a submodule: Cargo.lock still
    # knows what it needs, but not whether only for building.
    missing = sorted(own - seen)
    for me in missing:
        for key in edges[me]:
            if key not in own:
                direct.add(key, part=me[0])

    def make(key, **more):
        license_, about = about_crate(*key) if key not in pages else ("", "")
        return package(ECOSYSTEM, *key, license_, about="" if "via" in more else about, url=pages.get(key, ""), **more)
    return {**split_graph(direct, edges, own, make, lambda k: k[0]),
            "gaps": [{"kind": "missing", "path": name} for name, _ in missing]}
