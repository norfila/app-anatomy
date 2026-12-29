"""Read what a project uses from its package files.

One module per kind of package file. To support another one, add a module here;
it is found by itself. A module has:

    ECOSYSTEM = "cargo"          prefix of the package ids, also a key in data/taxonomy.json
    COMPLETE = True              False if it cannot know the packages brought along
    def is_root(files) -> bool   does a folder with these file names hold such a project?
    def read(root) -> {"direct": [...], "indirect": [...]}   made with package()
        and if needed "gaps": what could not be read, "done": folders this has covered too
Readers only read files. They never write to the project, go online, or run its
build or package manager. The project's own modules are left out.
"""
import importlib
import os
import pkgutil
import re
from collections import defaultdict
from pathlib import Path

SKIP = {"node_modules", "target", "dist", "build", "out", "vendor", "bin", "obj", "Pods", "DerivedData",
        "__pycache__", "site-packages", "venv"}
SYSTEMS = ("windows", "macos", "linux")
# Folders whose packages help to make, test or explain an app but are not in it
ASIDE = re.compile(r"(^|/)(tests?|__tests__|[\w-]*[-_]tests?|tests?[-_][\w-]+|testing|testsuites?|spec|e2e|examples?|samples?|demos?|docs?|documentation|"
                   r"benchmarks?|fixtures?|mocks?|tools?|scripts?|contrib|ci|devtools|\.[\w-]+|[\w-]+\.tests?|\w*Tests)(/|$)")


class ReadError(Exception):
    """Something the person or agent has to put right; the text says what."""


def package(ecosystem, name, version="", license="", kind="runtime", systems=None, via=None, parts=None, about="", url=""):
    """kind: "runtime" is in the app, "build" only helps to build or test it.
    systems: a list out of SYSTEMS, or None for all. via: only for indirect ones.
    parts: the folders of the project that use it, seen from where the reader began."""
    entry = {"id": f"{ecosystem}:{name}", "version": version or "", "license": license or "", "kind": kind}
    if via is None:
        entry["systems"] = systems
        entry["parts"] = parts or ["."]
    else:
        entry["via"] = sorted(via)
    if about:
        entry["about"] = about
    if url:
        entry["url"] = url
    return entry


def git_page(address):
    """'git+https://github.com/x/y.git?rev=1#abc' -> 'https://github.com/x/y'; '' if it is no Git address"""
    address = address or ""
    m = re.match(r"(?:git\+)?(?:https?|ssh|git)://(?:[^@/]*@)?([\w.\-]+)/([^?#]+?)(?:\.git)?/?(?:[?#].*)?$", address) or re.match(r"(?:git@)([\w.\-]+):([^?#]+?)(?:\.git)?(?:#.*)?$", address)
    return f"https://{m[1]}/{m[2]}" if m else ""


def walk(root):
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
        yield Path(folder), files


def below(folder, root):
    return Path(folder).relative_to(root).as_posix()


def text_of(path):
    return Path(path).read_text(encoding="utf-8-sig", errors="replace")


def merge_systems(a, b):
    if a is None or b is None:
        return None
    both = [s for s in ("windows", "macos", "linux", "android", "ios") if s in a or s in b]
    return None if set(SYSTEMS) <= set(both) else both


class Direct(dict):
    """{key: {"kind", "systems", "parts"}}: what the parts of a project ask for, put together."""

    def add(self, key, kind="runtime", systems=None, part="."):
        if ASIDE.search(part):
            kind = "build"
        old = self.get(key)
        if old is None or (old["kind"] == "build" and kind == "runtime"):
            self[key] = {"kind": kind, "systems": systems, "parts": [part]}
        elif old["kind"] == kind:
            old["systems"] = merge_systems(old["systems"], systems)
            if part not in old["parts"]:
                old["parts"].append(part)


def reach(edges, starts):
    """{package: the direct packages that bring it along}"""
    via = defaultdict(set)
    for start in starts:
        todo, seen = [start], {start}
        while todo:
            for nxt in edges.get(todo.pop(), ()):
                if nxt not in seen:
                    seen.add(nxt)
                    via[nxt].add(start)
                    todo.append(nxt)
    return via


def split_graph(direct, edges, own, make, name_of):
    """The usual ending of a reader that knows the whole graph.
    direct: {key: {"kind", "systems", "parts"}}; make(key, **more) builds the package."""
    via = reach(edges, direct)
    return {
        "direct": [make(key, **more) for key, more in direct.items()],
        "indirect": [make(key, via={name_of(d) for d in ds},
                          kind="runtime" if any(direct[d]["kind"] == "runtime" for d in ds) else "build")
                     for key, ds in via.items() if key not in direct and key not in own],
    }


def modules():
    return [importlib.import_module(f"{__name__}.{m.name}") for m in pkgutil.iter_modules(__path__)]


def read_project(repo):
    """Everything the readers find. What one of them cannot read becomes a gap; the others go on."""
    import coverage
    import shipped
    repo = Path(repo)
    if not repo.is_dir():
        raise ReadError(f"There is no folder {repo}.")
    direct, indirect, used, complete, gaps, done = {}, {}, [], True, [], {}
    readers = modules()

    def take(got, folder, reader):
        nonlocal complete
        where = below(folder, repo)
        aside = bool(ASIDE.search(where))
        complete = complete and got.get("complete", reader.COMPLETE)
        gaps.extend({**g, "path": below(folder / g["path"], repo)} if "path" in g else g for g in got.get("gaps", []))
        for name in {p["id"].split(":", 1)[0] for p in got["direct"]} | ({reader.ECOSYSTEM} if reader.ECOSYSTEM not in ("cmake", "xcode", "docker", "file") else set()):
            if name not in used:
                used.append(name)
        for p in got["direct"]:
            p["parts"] = [below(folder / part, repo) for part in p["parts"]]
            p["kind"] = "build" if aside or BUILD_ONLY.search(p["id"]) else p["kind"]
            key = p["id"], p["version"]
            old = direct.get(key)
            if old and old["kind"] == p["kind"]:
                p["systems"] = merge_systems(old["systems"], p["systems"])
                p["parts"] = sorted(set(old["parts"]) | set(p["parts"]))
            if not old or old["kind"] == p["kind"] or p["kind"] == "runtime":
                direct[key] = {**(old or {}), **p, "license": p["license"] or (old or {}).get("license", "")}
        for p in got["indirect"]:
            p["kind"] = "build" if aside else p["kind"]
            old = indirect.get((p["id"], p["version"]))
            if old:
                p["via"] = sorted(set(p["via"]) | set(old["via"]))
                p["kind"] = "runtime" if "runtime" in (p["kind"], old["kind"]) else "build"
            indirect[p["id"], p["version"]] = p

    for folder, files in walk(repo):
        for reader in readers:
            if folder in done.get(reader.ECOSYSTEM, ()) or not reader.is_root(set(files)):
                continue
            try:
                got = reader.read(folder)
            except PermissionError:
                raise  # also guard.Refused
            except Exception as error:
                gaps.append({"kind": "unreadable", "path": below(folder, repo), "reader": reader.ECOSYSTEM, "why": f"{type(error).__name__}: {error}"[:200]})
                complete = False
                continue
            done.setdefault(reader.ECOSYSTEM, set()).update(got.get("done", ()))
            take(got, folder, reader)
    take(shipped.read(repo), repo, shipped)
    gaps += coverage.gaps(repo, used)
    absent = {g["path"].rpartition("/")[2] for g in gaps if g["kind"] == "submodule"}
    gaps = [g for g in gaps if not (g["kind"] == "missing" and g["path"].rpartition("/")[2] in absent)]
    if not direct and not used and not gaps:
        raise ReadError(f"No package files and no code were found in {repo}.")
    # CMake only names a library; where another file names it with a version, that one counts
    named = {plain_name(i) for i, _ in direct if i.startswith(("vcpkg:", "conan:"))}
    mine = repo.name.lower()  # the project's own images and libraries are not something it is made of
    direct = {k: p for k, p in direct.items() if not (k[0].startswith(("docker:", "xcode:")) and mine in re.split(r"[/:]|lib", k[0].lower()))}
    direct = {k: p for k, p in direct.items() if not (k[0].startswith("cmake:") and plain_name(k[0]) in named)}
    return {
        "readers": sorted(u for u in used if u != "file" or any(k[0].startswith("file:") for k in direct)),
        "complete": complete,
        "gaps": [g for n, g in enumerate(gaps) if g not in gaps[:n]],
        "direct": [direct[k] for k in sorted(direct)],
        "indirect": [indirect[k] for k in sorted(indirect) if k not in direct],
    }


def plain_name(package_id):
    return re.sub(r"^lib|[^a-z0-9]|\d+$", "", package_id.split(":", 1)[1].lower())


# Tools for checking and testing, whatever group a project puts them in
BUILD_ONLY = re.compile(r"^(pypi:(types-.*|.*-stubs|.*-types|mypy.*|pyright|pyrefly|ruff|black|flake8.*|isort|pylint|pytest.*|coverage|tox|nox|pre-commit|prek)"
                        r"|npm:(@types/.*|eslint.*|@eslint/.*|@typescript-eslint/.*|prettier.*|typescript|jest.*|vitest|@vitest/.*|@testing-library/.*|@playwright/.*|playwright|cypress|stylelint.*|husky|lint-staged)"
                        r"|gradle:(junit:.*|org\.junit.*|androidx\.test.*|androidx\.compose\.ui:ui-test.*|.*:[\w-]+-test(-.*)?|org\.mockito.*|io\.mockk.*|org\.robolectric.*|org\.assertj.*|org\.jetbrains\.kotlin:kotlin-test.*|com\.google\.truth.*)"
                        r"|maven:(junit:.*|org\.junit.*|org\.mockito.*|org\.hamcrest.*|org\.assertj.*|org\.testcontainers.*)"
                        r"|nuget:(xunit.*|NUnit.*|MSTest.*|Moq|coverlet.*|Microsoft\.NET\.Test\.Sdk|.*Analyzers?)"
                        r"|gem:(rspec.*|rubocop.*|capybara|simplecov.*|factory_bot.*|faker|webmock))$")


def requirement_name(text):
    """'Pillow[x]>=10; python_version>"3"' -> ('pillow', '>=10') and 'a==1.2' -> ('a', '1.2')"""
    m = re.match(r"\s*([A-Za-z0-9][\w.\-]*)\s*(?:\[[^\]]*\])?\s*(.*)", text)
    if not m:
        return None, ""
    wanted = m[2].split(";")[0].strip(" ()")
    exact = re.fullmatch(r"===?\s*([\w.!+\-]+)", wanted)
    return re.sub(r"[-_.]+", "-", m[1]).lower(), exact[1] if exact else wanted if wanted[:1] in "<>=~!" else ""
