"""Android, Kotlin and Java with Gradle: version catalogs and build files.
Direct packages only, unless there is a gradle.lockfile: the rest is known to Gradle
alone, and asking it would run the project's build. Licenses come from the copies
Gradle keeps on this computer."""
import re
import tomllib

from . import Direct, below, package, text_of, walk
from .maven import cached_pom

ECOSYSTEM = "gradle"
COMPLETE = False
CONFIGURATION = r"\w*(?:[iI]mplementation|[aA]pi|[cC]ompileOnly|[rR]untimeOnly|[kK]sp|[kK]apt|[dD]esugaring|[aA]nnotationProcessor|classpath)"
RUNTIME = re.compile(r"\w*(implementation|api|runtimeOnly|desugaring)", re.I)
TEST = re.compile(r"test|benchmark", re.I)
CONSTANT = re.compile(r"""(?m)^\s*(?:(?:internal|private|public)\s+)*(?:const\s+)?(?:val\s+|def\s+|var\s+|ext\.|set\(["'])?([\w.]+)["']?(?:\s*:\s*String)?\s*[=,]\s*["']?([\w.\-+]+)["']?\)?\s*$""")


def is_root(files):
    return bool({"settings.gradle", "settings.gradle.kts"} & files)


def alias(key):
    return re.sub(r"[-_]", ".", key)


def read_catalog(path):
    data = tomllib.loads(text_of(path))

    def version(value):
        if isinstance(value, dict) and "ref" in value:
            value = data.get("versions", {}).get(value["ref"], "")
        if isinstance(value, dict):
            value = value.get("strictly") or value.get("require") or value.get("prefer") or ""
        return value

    libraries, plugins = {}, {}
    for key, item in data.get("libraries", {}).items():
        if isinstance(item, str):
            group, name, number = (item.split(":") + [""])[:3]
            libraries[alias(key)] = (f"{group}:{name}", number)
        else:
            libraries[alias(key)] = (item.get("module") or f"{item['group']}:{item['name']}", version(item.get("version", "")))
    for key, item in data.get("plugins", {}).items():
        plugins[alias(key)] = tuple(item.rsplit(":", 1)) if isinstance(item, str) else (item["id"], version(item.get("version", "")))
    bundles = {alias(k): [alias(x) for x in v] for k, v in data.get("bundles", {}).items()}
    return {"libraries": libraries, "bundles": bundles, "plugins": plugins,
            "versions": {alias(k): version(v) for k, v in data.get("versions", {}).items()}}


def catalogs(root):
    """{the name used in build files: catalog}; names other than "libs" are given in the settings."""
    named = {}
    for file in ("settings.gradle", "settings.gradle.kts"):
        if (root / file).exists():
            for name, path in re.findall(r"""create\(\s*["'](\w+)["']\s*\)\s*\{[^}]*?files\(\s*["']([^"']+)["']""", text_of(root / file)):
                named[(root / path).resolve()] = name
    found = {}
    for path in sorted((root / "gradle").glob("*.versions.toml")):
        words = re.split(r"[-_.]", path.name.removesuffix(".versions.toml"))
        name = named.get(path.resolve(), words[0] + "".join(w.title() for w in words[1:]))
        found[name] = read_catalog(path)
    return found


def without_comments(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)(^|\s)//.*$", "", text)


def in_test_block(text):
    """For every line: does it stand in a block such as commonTest { ... }?"""
    stack, marks = [], []
    head = ""
    for line in text.splitlines():
        marks.append(any(stack))
        clean = re.sub(r"""\$\{[^}]*\}|"[^"]*"|'[^']*'""", lambda m: re.sub(r"[{}$]", "", m[0]), line)
        for n, piece in enumerate(re.split(r"([{}])", clean)):
            if piece == "{":
                stack.append(bool(TEST.search(head)))
            elif piece == "}" and stack:
                stack.pop()
            else:
                head = piece
    return marks


def about(name, version):
    group, _, artifact = name.partition(":")
    pom = cached_pom(group, artifact, version) if artifact and version else None
    return {"license": pom["license"], "about": pom["about"]} if pom else {}


def read(root):
    known, constants, build_files, done = catalogs(root), {}, [], []
    if (root / "gradle.properties").exists():
        constants.update(re.findall(r"(?m)^\s*([\w.]+)\s*=\s*(\S+)\s*$", text_of(root / "gradle.properties")))
    for folder, files in walk(root):
        if folder != root and is_root(set(files)) and folder.name != "buildSrc":
            continue  # a project of its own, read by itself
        for file in files:
            if file.endswith((".gradle", ".gradle.kts")) or ("buildSrc" in below(folder, root).split("/") and file.endswith((".kt", ".java"))):
                text = without_comments(text_of(folder / file))
                constants.update((k.rsplit(".", 1)[-1], v) for k, v in CONSTANT.findall(text))
                if file.endswith((".gradle", ".gradle.kts")):
                    build_files.append((folder, text))
        if folder.name == "buildSrc":
            done.append(folder)

    def fill(version):
        """$name, ${rootProject.name} or ${libs.versions.x.get()} -> the value, if it is known"""
        def value(m):
            path = re.sub(r"\.(get|toString)\(\)|\[?[\"'\]]", "", m[1] or m[2])
            parts = path.split(".")
            if parts[0] in known and parts[1:2] == ["versions"]:
                return known[parts[0]]["versions"].get(".".join(parts[2:]), "")
            return constants.get(parts[-1], "")
        return re.sub(r"\$\{([^}]+)\}|\$(\w+)", value, version or "")

    direct = Direct()
    versions = {}

    def add(name, version, kind, folder):
        version = fill(version)
        versions[name] = version or versions.get(name, "")
        direct.add(name, kind, part=below(folder, root))

    for folder, text in build_files:
        # an entry over several lines becomes one line
        text = re.sub(rf"(?m)^(\s*{CONFIGURATION}\s*\()\s*\n\s*", r"\1", text)
        for line, test in zip(text.splitlines(), in_test_block(text)):
            m = re.match(rf"\s*({CONFIGURATION})\b[ (]+(.+)$", line)
            if m:
                conf, rest = m[1], m[2]
                kind = "runtime" if not (test or TEST.search(conf) or conf.startswith("debug")) and RUNTIME.fullmatch(conf) else "build"
                for source, name in re.findall(r"\b(\w+)\.((?:\w+\.)*\w+)", rest):
                    if source not in known:
                        continue
                    name = re.sub(r"\.(get|asProvider)$", "", name)
                    for key in known[source]["bundles"].get(name.removeprefix("bundles."), [name]):
                        if key in known[source]["libraries"]:
                            add(*known[source]["libraries"][key], kind, folder)
                for group, name, version in re.findall(r"""["']([\w.\-]+):([\w.\-]+)(?::([^"':@]+))?(?:[:@][^"']*)?["']""", rest):
                    add(f"{group}:{name}", version, kind, folder)
                m = re.search(r"""group\s*[:=]\s*["']([^"']+)["'],\s*name\s*[:=]\s*["']([^"']+)["'](?:,\s*version\s*[:=]\s*["']?([^"',)]+))?""", rest)
                if m:
                    add(f"{m[1]}:{m[2]}", m[3], kind, folder)
                for name, version in re.findall(r"""\bkotlin\(\s*["']([\w\-]+)["'](?:\s*,\s*["']([^"']+)["'])?""", rest):
                    add(f"org.jetbrains.kotlin:kotlin-{name}", version, kind, folder)
            for source, name in re.findall(r"alias\(\s*(\w+)\.plugins\.([\w.]+)", line):
                if name in known.get(source, {}).get("plugins", {}):
                    add(*known[source]["plugins"][name], "build", folder)
            for name, version in re.findall(r"""\bid[ (]+["']([\w.\-]+)["']\)?\s+version\s+["']?([^"'\s]+)["']?""", line):
                add(name, version, "build", folder)
            for name, version in re.findall(r"""\bkotlin\(["']([\w.\-]+)["']\)\s+version\s+["']?([^"'\s]+)["']?""", line):
                add(f"org.jetbrains.kotlin.{name}", version, "build", folder)

    indirect = {}
    for folder in {folder for folder, _ in build_files}:
        if (folder / "gradle.lockfile").exists():
            for group, name, version, where in re.findall(r"(?m)^([\w.\-]+):([\w.\-]+):([^=\s]+)=(.*)$", text_of(folder / "gradle.lockfile")):
                key = f"{group}:{name}"
                if key in direct:
                    versions[key] = version
                else:
                    indirect[key] = package(ECOSYSTEM, key, version, about(key, version).get("license", ""),
                                            "runtime" if re.search(r"(?<![tT]est)[rR]untimeClasspath", where) else "build", via=[])
    return {"direct": [package(ECOSYSTEM, name, versions[name], **about(name, versions[name]), **more) for name, more in direct.items()],
            "indirect": list(indirect.values()), "complete": bool(indirect), "done": done}
