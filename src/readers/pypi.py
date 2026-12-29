"""Python: pyproject.toml, requirements files, Pipfile, setup.cfg or setup.py, with uv.lock,
poetry.lock, pdm.lock or Pipfile.lock if there is one. Licenses come from the packages installed in the project's .venv."""
import ast
import configparser
import json
import re
import tomllib

from formats import license_name

from . import Direct, package, requirement_name, split_graph, text_of

ECOSYSTEM = "pypi"
COMPLETE = True
DEV = re.compile(r"dev|test|lint|docs?|build|typ(e|ing)|mypy|format|style|\bci\b|check|bench|release", re.I)
LOCKS = ("uv.lock", "poetry.lock", "pdm.lock")


def is_root(files):
    return bool({"pyproject.toml", "Pipfile", "setup.py", "setup.cfg"} & files) or any(re.fullmatch(r"[\w.\-]*requirements[\w.\-]*\.(txt|in)", f) for f in files)


def installed(root):
    found = {}
    for env in (".venv", "venv"):
        for path in (root / env).glob("**/*.dist-info/METADATA"):
            head = path.read_text(encoding="utf-8", errors="replace").split("\n\n")[0]
            get = lambda key: (re.search(rf"(?m)^{key}: (.+)$", head) or ["", ""])[1].strip()
            license_ = get("License-Expression") or get("License")
            if not license_ or len(license_) > 60 or license_ == "UNKNOWN":
                license_ = " AND ".join(re.findall(r"(?m)^Classifier: License :: (?:OSI Approved :: )?(.+)$", head)[:1])
            found[requirement_name(get("Name"))[0]] = (get("Version"), license_name(license_), get("Summary"))
    return found


def read(root):
    wanted = {}

    def add(line, kind):
        name, version = requirement_name(line)
        if name and name != "python" and (name not in wanted or kind == "runtime"):
            wanted[name] = (version, kind)

    toml = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8")) if (root / "pyproject.toml").exists() else {}
    project, poetry = toml.get("project", {}), toml.get("tool", {}).get("poetry", {})
    for line in project.get("dependencies", []):
        add(line, "runtime")
    for groups in (project.get("optional-dependencies", {}), toml.get("dependency-groups", {})):
        for group, lines in groups.items():
            for line in lines:
                if isinstance(line, str):
                    add(line, "build" if DEV.search(group) else "runtime")
    for name in poetry.get("dependencies", {}):
        add(name, "runtime")
    for group in poetry.get("group", {}).values():
        for name in group.get("dependencies", {}):
            add(name, "build")
    if (root / "Pipfile").exists():
        for table, kind in (("packages", "runtime"), ("dev-packages", "build")):
            for name, wish in tomllib.loads(text_of(root / "Pipfile")).get(table, {}).items():
                add(name + (wish if isinstance(wish, str) and wish != "*" else ""), kind)
    if (root / "setup.cfg").exists():
        config = configparser.ConfigParser(interpolation=None, strict=False)
        config.read_string(text_of(root / "setup.cfg"))
        for line in config.get("options", "install_requires", fallback="").splitlines():
            add(line, "runtime")
    if (root / "setup.py").exists():  # read as text, never run
        for node in ast.walk(ast.parse(text_of(root / "setup.py"))):
            if isinstance(node, ast.keyword) and node.arg == "install_requires" and isinstance(node.value, ast.List):
                for item in node.value.elts:
                    if isinstance(item, ast.Constant) and isinstance(item.value, str):
                        add(item.value, "runtime")
    lists = [p for p in root.iterdir() if re.fullmatch(r"[\w.\-]*requirements[\w.\-]*\.(txt|in)", p.name)]
    lists = [p for p in lists if p.suffix == ".txt" or p.with_suffix(".txt") not in lists]
    lists += (root / "requirements").glob("*.txt")
    for path in sorted(lists):
        for line in text_of(path).splitlines():
            if line.strip() and not line.lstrip().startswith(("#", "-")):
                add(line.split(" #")[0], "build" if DEV.search(path.stem) else "runtime")

    have = installed(root)
    own = {requirement_name(project.get("name") or poetry.get("name") or "-")[0]}
    locked, edges = {}, {}
    if (root / "Pipfile.lock").exists():
        lock = json.loads(text_of(root / "Pipfile.lock"))
        locked = {requirement_name(n)[0]: p.get("version", "").lstrip("=") for t in ("develop", "default") for n, p in lock.get(t, {}).items()}
    for path in (root / n for n in LOCKS):
        if path.exists():
            for p in tomllib.loads(path.read_text(encoding="utf-8")).get("package", []):
                name = requirement_name(p["name"])[0]
                locked[name] = p.get("version", "")
                deps = p.get("dependencies", [])
                if isinstance(p.get("source"), dict) and {"virtual", "editable", "workspace"} & p["source"].keys():
                    own.add(name)
                edges[name] = [requirement_name(d["name"] if isinstance(d, dict) else d)[0] for d in deps]
            break
    direct = Direct()
    for n, (_, kind) in wanted.items():
        if n not in own:
            direct.add(n, kind)

    def make(name, **more):
        there = have.get(name, ("", "", ""))
        version = locked.get(name) or there[0] or wanted.get(name, ("",))[0]
        return package(ECOSYSTEM, name, version, there[1], about="" if "via" in more else there[2][:200], **more)

    return {**split_graph(direct, edges, own, make, lambda n: n), "complete": bool(locked)}
