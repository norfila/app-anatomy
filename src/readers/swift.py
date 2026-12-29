"""Swift: Package.resolved. With a Package.swift beside it, the packages named there are
direct; in an Xcode project the file does not say, so all count as direct. No licenses."""
import json
import re

from . import package

ECOSYSTEM = "swift"
COMPLETE = True


def is_root(files):
    return "Package.resolved" in files


def read(root):
    data = json.loads((root / "Package.resolved").read_text(encoding="utf-8"))
    pins = data.get("pins") or data.get("object", {}).get("pins", [])
    manifest = root / "Package.swift"
    named = {u.rstrip("/").removesuffix(".git").rpartition("/")[2].lower()
             for u in re.findall(r'url:\s*"([^"]+)"', manifest.read_text(encoding="utf-8"))} if manifest.exists() else None
    result = {"direct": [], "indirect": []}
    for pin in pins:
        name = pin.get("identity") or pin["package"]
        url = (pin.get("location") or pin.get("repositoryURL") or "").removesuffix(".git")
        url = url if url.startswith("https://") else ""
        version = pin["state"].get("version") or (pin["state"].get("revision") or "")[:10]
        if named is None or name.lower() in named:
            result["direct"].append(package(ECOSYSTEM, name, version, url=url))
        else:
            result["indirect"].append(package(ECOSYSTEM, name, version, via=[]))
    return result
