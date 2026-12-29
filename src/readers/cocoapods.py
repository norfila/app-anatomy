"""iOS and macOS with CocoaPods: Podfile.lock. Parts of the project itself, and what
Flutter or React Native link in, are left out: their own package files name them."""
import re

from formats import yaml

from . import Direct, package, split_graph, text_of

ECOSYSTEM = "pod"
COMPLETE = True


def is_root(files):
    return "Podfile.lock" in files


def read(root):
    data = (yaml(text_of(root / "Podfile.lock")) or [{}])[0]
    versions, edges = {}, {}

    def split(text):
        m = re.match(r"([^ /]+)(?:/\S+)?(?: \(([^)]*)\))?", text)
        return m[1], m[2] or ""

    for entry in data.get("PODS") or []:
        text, needs = next(iter(entry.items())) if isinstance(entry, dict) else (entry, [])
        name, version = split(text)
        versions[name] = version
        edges.setdefault(name, []).extend(n for n in (split(d)[0] for d in needs) if n != name)
    local = {name for name, source in (data.get("EXTERNAL SOURCES") or {}).items() if isinstance(source, dict) and any(k in source for k in (":path", ":podspec"))}
    local = {split(n)[0] for n in local}
    systems = ["macos"] if "mac" in root.name.lower() else ["ios"]
    direct = Direct()
    for wish in data.get("DEPENDENCIES") or []:
        name = split(wish if isinstance(wish, str) else next(iter(wish)))[0]
        if name in versions and name not in local:
            direct.add(name, systems=systems)
    # what a local part needs has no other package file that names it
    for name in local:
        for need in edges.get(name, ()):
            if need in versions and need not in local:
                direct.add(need, systems=systems)
    return split_graph(direct, edges, local, lambda n, **more: package(ECOSYSTEM, n, versions[n], **more), lambda n: n)
