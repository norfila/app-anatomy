"""Dart and Flutter: pubspec.lock. It names every package, but not which one brings
another along, and no licenses, unless Dart keeps a copy on this computer."""
import os
import re
from pathlib import Path

from formats import license_from_text

from . import git_page, package

ECOSYSTEM = "pub"
COMPLETE = True


def is_root(files):
    return "pubspec.lock" in files


def about(name, version):
    """(license, description)"""
    store = Path(os.environ.get("PUB_CACHE") or (Path(os.environ["LOCALAPPDATA"]) / "Pub/Cache" if os.environ.get("LOCALAPPDATA") else Path.home() / ".pub-cache"))
    folder = store / "hosted/pub.dev" / f"{name}-{version}"
    if not folder.is_dir():
        return "", ""
    text = lambda file: (folder / file).read_text(encoding="utf-8", errors="replace") if (folder / file).exists() else ""
    return license_from_text(text("LICENSE")), (re.search(r"(?m)^description: *[\"']?([^>|\n].*?)[\"']?$", text("pubspec.yaml")) or ["", ""])[1][:200]


def read(root):
    result = {"direct": [], "indirect": []}
    text = (root / "pubspec.lock").read_text(encoding="utf-8")
    for name, body in re.findall(r"(?m)^  ([\w]+):\n((?:    .*\n?)+)", text):
        value = lambda key: (re.search(rf'(?m)^    {key}: "?([^"\n]+)', body) or ["", ""])[1]
        if value("source") in ("sdk", "path"):
            continue
        role = value("dependency")
        address = re.search(r'(?m)^      url: "?([^"\n]+)', body)
        page = git_page(address[1]) if address and value("source") == "git" else ""
        if role.startswith("direct"):
            result["direct"].append(package(ECOSYSTEM, name, value("version"), about(name, value("version"))[0], "build" if "dev" in role else "runtime",
                                           about=about(name, value("version"))[1], url=page))
        else:
            result["indirect"].append(package(ECOSYSTEM, name, value("version"), about(name, value("version"))[0], via=[], url=page))
    return result
