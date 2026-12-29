"""C and C++ with CMake, Meson or QMake: the libraries that the build files ask for. They
name a library, but only seldom its version."""
import re

from . import Direct, below, package, text_of, walk

ECOSYSTEM = "cmake"
COMPLETE = False
# parts of CMake, the compiler or the system, and tools
IGNORE = re.compile(r"^(threads|pkgconfig|git|python.*|perl|packagehandle.*|cmake.*|ecm|java|jni|swig|msvc|backtrace|openmp|.*test.*|\$.*)$", re.I)
TOOLS = re.compile(r"^(doxygen|asciidoctor|gettext|bison|flex|ccache|clang.*|catch2?|cppunit|sphinx)$", re.I)


def is_root(files):
    return bool({"CMakeLists.txt", "meson.build"} & files) or any(f.endswith(".pro") and "proguard" not in f and "consumer" not in f for f in files)


def read(root):
    direct, versions, urls, done = Direct(), {}, {}, []

    def add(name, version, part, url=""):
        name = re.sub(r"^(Qt|KF)(\d)\w*$", r"\1\2", name.strip("\"'"))
        if IGNORE.match(name) or not re.match(r"^[A-Za-z][\w.+\-]*$", name):
            return
        versions[name] = version or versions.get(name, "")
        urls[name] = url or urls.get(name, "")
        direct.add(name, "build" if TOOLS.match(name) else "runtime", part=part)

    for folder, files in walk(root):
        part = below(folder, root)
        if is_root(set(files)):
            done.append(folder)
        if "flutter/ephemeral" in part or (folder.name in ("runner", "flutter") and "CMakeLists.txt" in files):
            continue  # made by Flutter, the same in every app
        for file in files:
            if file == "CMakeLists.txt" or file.endswith(".cmake") and not re.match(r"Find|.*[Cc]onfig", file):
                text = re.sub(r"(?s:#\[\[.*?\]\])|#.*", "", text_of(folder / file))
                for name, version in re.findall(r"\bfind_package\s*\(\s*([^\s)]+)(?:\s+(\d[\w.]*))?", text, re.I):
                    add(name, ">=" + version if version else "", part)
                for body in re.findall(r"\bpkg_(?:check|search)_modules?\s*\(\s*\S+\s+([^)]*)\)", text, re.I):
                    for name, sign, version in re.findall(r"([A-Za-z][\w.+\-]*)\s*(?:(>=|=)\s*([\d.]+))?", re.sub(r"\b(REQUIRED|QUIET|IMPORTED_TARGET|GLOBAL|STATIC|NO_\w+)\b|\$\{[^}]*\}", "", body)):
                        add(name, (">=" if sign == ">=" else "") + version if version else "", part)
                for name, body in re.findall(r"\b(?:FetchContent_Declare|ExternalProject_Add)\s*\(\s*(\S+)([^)]*)\)", text, re.I):
                    tag = re.search(r"\bGIT_TAG\s+[\"']?([^\s\"')]+)", body) or re.search(r"\bURL\s+\S*?(\d+(?:\.\d+)+)", body)
                    url = re.search(r"\bGIT_REPOSITORY\s+[\"']?(https://[^\s\"')]+)", body)
                    add(name, tag[1].lstrip("v")[:20] if tag else "", part, url[1].removesuffix(".git") if url else "")
            elif file == "meson.build":
                for name, more in re.findall(r"\bdependency\(\s*'([^']+)'([^)]*)", text_of(folder / file)):
                    version = re.search(r"version\s*:\s*'([^']+)'", more)
                    add(name, version[1].replace(" ", "") if version else "", part)
            elif file.endswith(".pro"):
                if re.search(r"(?m)^\s*QT\s*\+=", text_of(folder / file)):
                    add("Qt", "", part)
    return {"direct": [package(ECOSYSTEM, n, versions[n], url=urls[n], **more) for n, more in direct.items()], "indirect": [], "done": done}
