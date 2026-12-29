"""Go: go.mod. It names every module, but not which one brings another along, without licenses,
unless Go keeps a copy on this computer."""
import os
import re
from pathlib import Path

from formats import license_from_text

from . import package

ECOSYSTEM = "go"
COMPLETE = True


def is_root(files):
    return "go.mod" in files


def license_of(name, version):
    store = Path(os.environ.get("GOMODCACHE") or Path(os.environ.get("GOPATH") or Path.home() / "go") / "pkg/mod")
    folder = store / (re.sub(r"[A-Z]", lambda m: "!" + m[0].lower(), name) + "@v" + version)
    for path in folder.glob("[Ll][Ii][Cc][Ee][Nn][SsCc][Ee]*") if folder.is_dir() else ():
        return license_from_text(path.read_text(encoding="utf-8", errors="replace"))
    return ""


def read(root):
    text = (root / "go.mod").read_text(encoding="utf-8")
    lines = [l for block in re.findall(r"(?ms)^require\s*\((.*?)^\)", text) for l in block.splitlines()]
    lines += re.findall(r"(?m)^require\s+([^(\s].*)$", text)
    result = {"direct": [], "indirect": []}
    for line in lines:
        m = re.match(r"\s*(\S+)\s+v(\S+)(.*)", line)
        if m and not m[1].startswith("//"):
            if "// indirect" in m[3]:
                result["indirect"].append(package(ECOSYSTEM, m[1], m[2], license_of(m[1], m[2]), via=[]))
            else:
                result["direct"].append(package(ECOSYSTEM, m[1], m[2], license_of(m[1], m[2])))
    return result
