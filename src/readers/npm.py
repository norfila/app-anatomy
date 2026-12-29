"""JavaScript and TypeScript: package.json of the project and all its workspaces, with
the lock file of npm, pnpm, Yarn or Bun. Without a lock file the versions are the
wanted ones, such as "^2.1". Licenses of pnpm, Yarn and Bun come from node_modules."""
import fnmatch
import json
import re

from formats import flow_list, jsonc, yaml

from . import Direct, below, package, split_graph, text_of, walk

ECOSYSTEM = "npm"
COMPLETE = True
FIELDS = (("devDependencies", "build"), ("optionalDependencies", "runtime"), ("dependencies", "runtime"))
LOCKS = ("package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock")
OWN = ("workspace:", "file:", "link:", "portal:")


def is_root(files):
    return "package.json" in files or bool({"package-lock.json", "npm-shrinkwrap.json"} & files)


def load(path):
    return json.loads(text_of(path))


def license_text(p):
    value = p.get("license") or p.get("licenses") or ""
    if isinstance(value, list):
        return " OR ".join(v.get("type", "") if isinstance(v, dict) else v for v in value)
    return value.get("type", "") if isinstance(value, dict) else value


def members(root):
    """{folder seen from root: package.json} of the project and its workspaces."""
    manifest = load(root / "package.json") if (root / "package.json").exists() else {}
    globs = manifest.get("workspaces") or []
    if isinstance(globs, dict):
        globs = globs.get("packages") or []
    if (root / "pnpm-workspace.yaml").exists():
        for part in yaml(text_of(root / "pnpm-workspace.yaml")):
            globs = globs + flow_list(part.get("packages") or [])
    found = {".": manifest}
    if globs:
        yes = [g.removeprefix("./").rstrip("/") for g in globs if not g.startswith("!")]
        no = [g[1:].removeprefix("./").rstrip("/") for g in globs if g.startswith("!")]
        def fits(path, glob):
            return fnmatch.fnmatchcase(path, glob) and ("**" in glob or path.count("/") == glob.count("/"))
        for folder, files in walk(root):
            path = below(folder, root)
            if "package.json" in files and any(fits(path, g) for g in yes) and not any(fits(path, g) for g in no):
                found[path] = load(folder / "package.json")
    return found


def read(root):
    lock = next((n for n in LOCKS if (root / n).exists()), None)
    if lock in ("package-lock.json", "npm-shrinkwrap.json"):
        result = from_npm(root, load(root / lock))
    else:
        people = members(root)
        if lock == "pnpm-lock.yaml":
            result = from_pnpm(root, people)
        elif lock == "yarn.lock":
            result = from_yarn(root, people)
        elif lock == "bun.lock":
            result = from_bun(root, people)
        else:
            result = without_lock(root, people)
        wanted = any(not wish.startswith(OWN) for p in people.values() for field, _ in FIELDS for wish in (p.get(field) or {}).values())
        if lock and wanted and not result["direct"]:  # empty or of an unknown kind: say so instead of "nothing in it"
            result = without_lock(root, people)
            result["gaps"] = [{"kind": "file", "path": ".", "name": lock}]
        result["done"] = [root / p for p in people]
    return result


class Installed:
    """What node_modules says about a package, if it is there."""

    def __init__(self, root, folders):
        self.places = [root / f / "node_modules" for f in folders]
        self.store = {}
        if (root / "node_modules/.pnpm").is_dir():
            for path in (root / "node_modules/.pnpm").iterdir():
                self.store.setdefault(re.sub(r"[(_].*$", "", path.name.replace("+", "/", 1) if path.name[0] == "@" else path.name), path)

    def look(self, name, version=""):
        places = [p / name for p in self.places]
        if f"{name}@{version}" in self.store:
            places.insert(0, self.store[f"{name}@{version}"] / "node_modules" / name)
        for place in places:
            if (place / "package.json").exists():
                p = load(place / "package.json")
                if not version or p.get("version") == version:
                    return p
        return {}


def finish(root, folders, direct, edges):
    """Keys are (name, version)."""
    have = Installed(root, folders)

    def make(key, **more):
        p = have.look(*key)
        return package(ECOSYSTEM, *key, license_text(p), about="" if "via" in more else p.get("description", ""), **more)
    return split_graph(direct, edges, set(), make, lambda k: k[0])


def alias(name, version):
    """('emoji', 'npm:emoji-lazy@1.2') -> ('emoji-lazy', '1.2'); also pnpm's 'emoji-lazy@1.2'"""
    version = version.removeprefix("npm:")
    m = re.match(r"(@?[^@()]+)@(.+)", version)
    return (m[1], m[2]) if m and not version.startswith(("http", "git")) else (name, version)


# ---------------------------------------------------------------- npm

def from_npm(root, lock):
    packages = lock.get("packages")
    if packages is None:  # format 1: a tree, and the project's own wishes are in package.json
        packages = {"": load(root / "package.json") if (root / "package.json").exists() else {"dependencies": lock.get("dependencies", {})}}

        def flatten(tree, at):
            for name, p in tree.items():
                path = f"{at}node_modules/{name}"
                packages[path] = {"version": p.get("version", ""), "dependencies": p.get("requires") or {}}
                flatten(p.get("dependencies") or {}, path + "/")
        flatten(lock.get("dependencies") or {}, "")
    own = {p for p in packages if "node_modules/" not in p}

    def resolve(at, name):
        while True:
            path = (at + "/" if at else "") + "node_modules/" + name
            if path in packages:
                return packages[path]["resolved"] if packages[path].get("link") else path
            if not at:
                return None
            at = at.rpartition("/node_modules/")[0] if "/node_modules/" in at else ""

    direct = Direct()
    for member in own:
        for field, kind in FIELDS:
            for name in packages[member].get(field) or {}:
                path = resolve(member, name)
                if path and path not in own:
                    direct.add(path, kind, part=member or ".")
    edges = {path: [r for field in ("dependencies", "optionalDependencies", "peerDependencies")
                    for r in [resolve(path, n) for n in p.get(field) or {}] if r]
             for path, p in packages.items()}

    def name_of(path):
        return packages[path].get("name") or path.rpartition("node_modules/")[2]

    def make(path, **more):
        installed = root / path / "package.json"
        p = load(installed) if installed.exists() else {}
        return package(ECOSYSTEM, name_of(path), packages[path].get("version"), license_text(packages[path]) or license_text(p),
                       about="" if "via" in more else p.get("description", ""), **more)
    return {**split_graph(direct, edges, own, make, name_of), "done": [root / p for p in own]}


# ---------------------------------------------------------------- pnpm

def from_pnpm(root, people):
    importers, nodes = {}, {}
    for part in yaml(text_of(root / "pnpm-lock.yaml")):
        if part.get("importers"):
            importers.update(part["importers"])
        elif part.get("dependencies") or part.get("devDependencies"):
            importers["."] = part
        for table in ("packages", "snapshots"):
            for key, value in (part.get(table) or {}).items():
                nodes.setdefault(key.lstrip("/"), {}).update(value or {} if isinstance(value, dict) else {})

    def key_of(text):
        m = re.match(r"(@?[^@(]+)@([^(]+)", text)
        return (m[1], m[2]) if m else (text, "")

    def target(name, version):
        """The lock file's key: 'name@version(peers)', or 'other-name@version' for an alias."""
        for key in (version.lstrip("/"), f"{name}@{version}"):
            if key in nodes:
                return key
        return f"{name}@{version}"

    edges = {}
    for key, node in nodes.items():
        out = edges.setdefault(key_of(key), [])
        for field in ("dependencies", "optionalDependencies"):
            for name, version in (node.get(field) or {}).items():
                if not version.startswith(OWN):
                    out.append(key_of(target(name, version)))
    direct = Direct()
    for folder, wishes in importers.items():
        for field, kind in FIELDS:
            for name, value in (wishes.get(field) or {}).items() if isinstance(wishes, dict) else ():
                version = value.get("version", "") if isinstance(value, dict) else value
                if version and not version.startswith(OWN):
                    direct.add(key_of(target(name, version)), kind, part=folder)
        people.setdefault(folder, {})
    return finish(root, people, direct, edges)


# ---------------------------------------------------------------- Yarn

def from_yarn(root, people):
    text = text_of(root / "yarn.lock")
    entries, wanted = {}, {}
    if "__metadata:" in text:
        for names, p in (yaml(text) or [{}])[0].items():
            if names == "__metadata" or not isinstance(p, dict):
                continue
            m = re.match(r"(@?[^@]+)@", p.get("resolution", ""))
            place = re.search(r"@workspace:(.+)$", p.get("resolution", ""))
            if place:
                path = re.sub(r"\s*$", "", place[1])
                if path not in people and (root / path / "package.json").exists():
                    people[path] = load(root / path / "package.json")
            key = (m[1] if m else names, p.get("version", ""))
            entries[key] = (p.get("dependencies") or {}, bool(place))
            for name in names.split(", "):
                wanted[name.replace("@npm:", "@", 1)] = key
    else:
        for head, body in re.findall(r'(?m)^(\S[^\n]*):\n((?:[ ]+[^\n]*\n?)+)', text):
            names = [n.strip().strip('"') for n in head.split(",")]
            version = (re.search(r'(?m)^  version "([^"]+)"', body) or ["", ""])[1]
            deps = {}
            for block in re.findall(r"(?m)^  (?:optionalD|d)ependencies:\n((?:    [^\n]*\n?)+)", body):
                deps.update((a.strip('"'), b.strip('"')) for a, b in re.findall(r'(?m)^    ("[^"]+"|\S+) ("[^"]*"|\S+)', block))
            key = alias(re.match(r"(@?[^@]+)@", names[0])[1], names[0].split("@npm:", 1)[1] if "@npm:" in names[0] else version)[0], version
            entries[key] = (deps, False)
            for name in names:
                wanted[name.replace("@npm:", "@", 1)] = key

    versions = {}
    for name, version in entries:
        versions.setdefault(name, []).append((name, version))

    def resolve(name, wish):
        key = wanted.get(f"{name}@{wish.removeprefix('npm:')}")
        if key is None:
            real = alias(name, wish)[0]
            key = (versions.get(real) or [None])[0] if len(versions.get(real, ())) == 1 else next((k for k in versions.get(real, ()) if wish.lstrip("npm:^~=") == k[1]), None)
        return key

    direct = Direct()
    for folder, manifest in people.items():
        for field, kind in FIELDS:
            for name, wish in (manifest.get(field) or {}).items():
                if wish.startswith(OWN):
                    continue
                key = resolve(name, wish)
                if key is None:
                    direct.add(alias(name, wish), kind, part=folder)
                elif not entries[key][1]:
                    direct.add(key, kind, part=folder)
    edges = {key: [k for k in (resolve(n, w) for n, w in deps.items()) if k and not entries[k][1]] for key, (deps, _) in entries.items()}
    return finish(root, people, direct, edges)


# ---------------------------------------------------------------- Bun

def from_bun(root, people):
    lock = jsonc(text_of(root / "bun.lock"))
    packages = {path: p for path, p in lock.get("packages", {}).items() if isinstance(p, list)}

    def key_of(path):
        m = re.match(r"(@?[^@]+)@(.*)", packages[path][0])
        return m[1], m[2]

    def resolve(at, name):
        while at:
            if f"{at}/{name}" in packages:
                return f"{at}/{name}"
            at = at.rpartition("/")[0]
        return name if name in packages else None

    direct, edges = Direct(), {}
    for folder, manifest in lock.get("workspaces", {}).items():
        people.setdefault(folder or ".", {})
        for field, kind in FIELDS:
            for name in manifest.get(field) or {}:
                path = resolve(manifest.get("name", "") if folder else "", name)
                if path and not key_of(path)[1].startswith("workspace:"):
                    direct.add(key_of(path), kind, part=folder or ".")
    for path, p in packages.items():
        info = next((x for x in p if isinstance(x, dict)), {})
        edges.setdefault(key_of(path), []).extend(
            key_of(r) for f in ("dependencies", "optionalDependencies") for r in [resolve(path, n) for n in info.get(f) or {}] if r)
    return finish(root, people, direct, edges)


def without_lock(root, people):
    names, direct = {p.get("name") for p in people.values()}, Direct()
    have = Installed(root, people)
    for folder, manifest in people.items():
        for field, kind in FIELDS:
            for name, wish in (manifest.get(field) or {}).items():
                if name in names or wish.startswith(OWN):
                    continue
                real, version = alias(name, "" if wish.startswith("catalog:") else wish)
                direct.add((real, have.look(real).get("version") or version), kind, part=folder)
    return {**finish(root, people, direct, {}), "complete": not direct}
