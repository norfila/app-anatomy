"""C and C++ with Conan: conanfile.txt or conanfile.py."""
import re

from . import Direct, package, text_of

ECOSYSTEM = "conan"
COMPLETE = False


def is_root(files):
    return bool({"conanfile.txt", "conanfile.py"} & files)


def read(root):
    direct, versions = Direct(), {}
    if (root / "conanfile.txt").exists():
        for head, body in re.findall(r"(?m)^\[(\w+)\]\n((?:[^\[].*\n?|\n)*)", text_of(root / "conanfile.txt")):
            if head in ("requires", "tool_requires", "build_requires", "test_requires"):
                for name, version in re.findall(r"(?m)^([\w.\-+]+)/([^@#\s]+)", body):
                    versions[name] = version
                    direct.add(name, "runtime" if head == "requires" else "build")
    if (root / "conanfile.py").exists():
        text = text_of(root / "conanfile.py")
        for name, version in re.findall(r"""["']([\w.\-+]+)/(\[?[\w.\-+<>=~ ]+\]?)(?:@[^"']*)?["']""", text):
            line = text[:text.find(f"{name}/{version}")].rpartition("\n")[2]
            versions[name] = version
            direct.add(name, "build" if re.search(r"tool_requires|build_requires|test_requires", line) else "runtime")
    return {"direct": [package(ECOSYSTEM, n, versions[n], **more) for n, more in direct.items()], "indirect": []}
