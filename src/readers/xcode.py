"""Xcode projects: libraries and frameworks that are added as files, so no package file
names them. The number in a file name is not the version, so none is given."""
import re

from . import Direct, package, text_of

ECOSYSTEM = "xcode"
COMPLETE = True


def is_root(files):
    return "project.pbxproj" in files


def read(root):
    text = text_of(root / "project.pbxproj")
    systems = [s for s, mark in (("macos", "macosx"), ("ios", "iphoneos")) if re.search(rf"SDKROOT = {mark}|SUPPORTED_PLATFORMS = [^;]*{mark}", text)] or None
    direct = Direct()
    for entry in re.findall(r"isa = PBXFileReference;([^}]*)\}", text):
        get = lambda key: (re.search(rf"\b{key} = \"?([^;\"]+)", entry) or ["", ""])[1]
        file = (get("name") or get("path")).rpartition("/")[2]
        if get("sourceTree") in ("SDKROOT", "BUILT_PRODUCTS_DIR", "DEVELOPER_DIR") or "System/Library" in get("path") or "usr/lib" in get("path"):
            continue
        m = re.match(r"(.+?)(?:[.\-]\d[\d.]*)?\.(dylib|a|framework|xcframework)$", file)
        if m and not re.match(r"(Pods|Flutter|App$|libPods)", m[1]):
            direct.add(m[1], systems=systems)
    return {"direct": [package(ECOSYSTEM, n, **more) for n, more in direct.items()], "indirect": []}
