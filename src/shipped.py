"""Finds what an app ships without any package file naming it: fonts, native libraries,
programs and AI models that lie in the project. Name, version and license come from the
file itself, if it says so."""
import re
import struct
from pathlib import Path

from formats import license_from_text, license_name
from readers import ASIDE, Direct, below, package, walk

ECOSYSTEM = "file"
COMPLETE = True
FONTS = (".ttf", ".otf", ".woff", ".woff2")
NATIVE = {".dll": ["windows"], ".exe": ["windows"], ".dylib": ["macos"], ".so": None, ".xcframework": None, ".jar": None, ".aar": ["android"]}
MODELS = (".onnx", ".gguf", ".tflite", ".mlmodel", ".safetensors")
# made by the build tools themselves
IGNORE = re.compile(r"^[0-9a-f]{32,}$|^(gradle-wrapper|maven-wrapper|test|dummy|sample)|^(lib)?(flutter|app)$", re.I)
BIG = 300 * 1024 * 1024


def font(path):
    """(family, version, license) from the font's own name table; woff files are packed, so only the file name."""
    data = path.read_bytes()
    family = re.sub(r"[-_ ]*(web(font)?|v\d+[-_].*|latin.*|cyrillic.*|greek.*|vietnamese.*)$", "", path.stem, flags=re.I)
    family = re.sub(r"[-_ ]*(Variable.*|\[.*\]|(Extra|Semi|Ultra|Demi)?(Thin|Light|Regular|Medium|Bold|Black|Book|Heavy|Italic|Oblique)+|[\d]{3}.*)$", "", family, flags=re.I) or path.stem
    if data[:4] not in (b"\0\1\0\0", b"OTTO", b"true"):
        return family, "", ""
    names = {}
    for n in range(struct.unpack(">H", data[4:6])[0]):
        tag, _, start, _ = struct.unpack(">4sLLL", data[12 + 16 * n:28 + 16 * n])
        if tag == b"name":
            _, count, texts = struct.unpack(">HHH", data[start:start + 6])
            for i in range(count):
                platform, _, language, name, length, offset = struct.unpack(">6H", data[start + 6 + 12 * i:start + 18 + 12 * i])
                raw = data[start + texts + offset:start + texts + offset + length]
                if platform == 3 and language == 0x409 or name not in names:
                    names[name] = raw.decode("utf-16-be" if platform in (0, 3) else "latin-1", "replace")
    version = re.search(r"(?<=version: )\d+(\.\d+)+", names.get(5, "")) or re.search(r"\d+(\.\d+)+", names.get(5, ""))
    text = " ".join(names.get(i, "") for i in (13, 14))
    license_ = license_from_text(text) or ("OFL-1.1" if re.search(r"SIL Open Font|OFL", text) else "Apache-2.0" if "Apache" in text else "")
    return names.get(16) or names.get(1) or family, version[0] if version else "", license_


def windows_version(path):
    """The version a .dll or .exe carries."""
    data = path.read_bytes() if path.stat().st_size < BIG else b""
    for key in ("ProductVersion", "FileVersion"):
        mark = key.encode("utf-16-le") + b"\0\0"
        at = data.rfind(mark)
        if at >= 0:
            text = data[at + len(mark):at + len(mark) + 120].decode("utf-16-le", "replace").lstrip("\0").split("\0")[0]
            m = re.search(r"\d+([.,]\s*\d+)+", text)
            if m:
                return re.sub(r",\s*", ".", m[0])
    return ""


def read(repo):
    direct, facts, spelled = Direct(), {}, {}

    def add(name, part, version="", license_="", systems=None, sort=""):
        key = re.sub(r"[^a-z0-9]", "", name.lower())  # "Roboto Mono" and "robotomono" are one
        name = spelled.setdefault(key, name)
        old = facts.get(name, ("", "", ""))
        facts[name] = version or old[0], license_ or old[1], sort
        direct.add(name, systems=systems, part=part)

    for folder, files in walk(repo):
        part = below(folder, repo)
        if ASIDE.search(part):
            continue
        for file in sorted(files, key=lambda f: f.endswith((".woff", ".woff2"))):  # the ones that say more first
            path = folder / file
            stem, end = path.stem, path.suffix.lower()
            if path.is_symlink() or IGNORE.match(stem):
                continue
            try:
                if end in FONTS:
                    name, version, license_ = font(path)
                    beside = next((f for f in files if re.match(rf"(OFL|LICENSE|{re.escape(stem)}.*LICENSE).*", f, re.I) and Path(f).suffix in ("", ".txt", ".md")), None)
                    if not license_ and beside:
                        license_ = license_from_text((folder / beside).read_text(encoding="utf-8", errors="replace"))
                    add(name, part, version, license_, sort="font")
                elif end in NATIVE:
                    name = re.sub(r"^lib(?=\w)|[-_.]\d[\d.]*$", "", stem) if end not in (".exe", ".jar", ".aar") else re.sub(r"-\d[\w.]*$", "", stem)
                    version = windows_version(path) if end in (".dll", ".exe") else (re.search(r"-(\d[\w.]*)$", stem) or ["", ""])[1]
                    name = re.sub(r"-[0-9a-f]{32}$|\.cpython-.*$|\.abi3$", "", name)  # added by packing tools
                    add(name, part, version, systems=NATIVE[end], sort="native")
                elif end in MODELS:
                    add(stem, part, sort="model")
            except (struct.error, IndexError):
                add(stem, part, sort="font")
    result = []
    for name, more in direct.items():
        version, license_, sort = facts[name]
        result.append({**package(ECOSYSTEM, name, version, license_name(license_), **more), "sort": sort})
    return {"direct": result, "indirect": []}
