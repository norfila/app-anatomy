"""Finds an app's own version: which file says it, and what it says."""
import json
import re

from readers import text_of, walk

# In this order; the first that names a version wins
PLACES = ("tauri.conf.json", "Cargo.toml", "pubspec.yaml", "build.gradle.kts", "build.gradle", "package.json", "pyproject.toml", "composer.json", "project.pbxproj",
          "Directory.Build.props", "CMakeLists.txt", "pom.xml", "VERSION", "version.txt", "version.rb", "SharedVersion.cs")


def read(path):
    """The version a file names, or nothing."""
    text = text_of(path)
    name = path.name
    if name.endswith(".json"):
        try:
            value = json.loads(text).get("version")
            return value if isinstance(value, str) and re.match(r"\d", value) else ""
        except ValueError:
            return ""
    if name in ("VERSION", "version.txt"):
        return (re.match(r"\s*v?(\d[\w.+\-]*)\s*$", text) or ["", ""])[1]
    if name == "pom.xml":
        text = re.sub(r"(?s)<parent>.*?</parent>|<dependenc.*|<build>.*", "", text)
        return (re.search(r"<version>\s*(\d[^<$]*?)\s*</version>", text) or ["", ""])[1]
    if name == "CMakeLists.txt":
        m = re.search(r"\bproject\s*\([^)]*?\bVERSION\s+(\d[\w.]*)", text, re.I)
        parts = [re.search(rf"set\s*\(\s*\w*VERSION_{p}\s+\"?(\d+)", text, re.I) for p in ("MAJOR", "MINOR", "PATCH")]
        return m[1] if m else ".".join(p[1] for p in parts if p) if parts[0] else ""
    if name == "project.pbxproj" or name.endswith(".xcconfig"):
        found = [v for v in re.findall(r"MARKETING_VERSION = (\d[\w.]*)", text) if v not in ("1.0", "1.0.0")]
        return max(found, key=found.count) if found else ""
    m = re.search(r"""(?m)^\s*(?:"version"\s*:|version\s*[=:]|versionName\s*=?|MARKETING_VERSION\s*=|<Version>|<AssemblyVersion>|\[assembly: AssemblyVersion\(|(?:const\s+)?val\s+\w*VERSION_NAME\s*=)\s*["']?(\d[\w.+\-]*)""", text)
    if m:
        return m[1]
    m = re.search(r"""\bversionName\s*=?\s*(?:[\w.]+\.)?([A-Z_a-z]\w*)""", text)  # a constant set elsewhere in the project
    if m and name.startswith("build.gradle"):
        root = next((p for p in path.parents if (p / "settings.gradle").exists() or (p / "settings.gradle.kts").exists()), path.parent)
        for folder, files in walk(root):
            for file in files:
                if file.endswith((".kt", ".kts", ".gradle", ".properties", ".toml")):
                    hit = re.search(rf"""\b{re.escape(m[1])}\s*(?::\s*String\s*)?=\s*["']?(\d[\w.+\-]*)""", text_of(folder / file))
                    if hit:
                        return hit[1]
    return ""


def find(repo):
    """(file seen from the project, version); the file nearest to the top wins, then the order above."""
    found = []
    for folder, files in walk(repo):
        depth = len(folder.relative_to(repo).parts)
        if depth > 3:
            continue
        for file in [f for f in files if f in PLACES or f.endswith(".xcconfig")]:
            value = read(folder / file)
            if value and not re.fullmatch(r"0(\.0)*|1\.0(\.0)?", value):
                found.append((depth if file != "tauri.conf.json" else 0, PLACES.index("project.pbxproj" if file.endswith(".xcconfig") else file), (folder / file).relative_to(repo).as_posix(), value))
    return min(found)[2:] if found else ("", "")
