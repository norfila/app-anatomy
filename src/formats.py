"""Small readers for file formats that Python cannot read by itself."""
import json
import re

KEY = re.compile(r"""("(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s#'"\[{][^#]*?)\s*:(?:\s+(.*))?$""")


def plain(text):
    text = (text or "").strip()
    if text[:1] == '"' and text[-1:] == '"' and len(text) > 1:
        try:
            return json.loads(text)
        except ValueError:
            return text[1:-1]
    if text[:1] == "'" and text[-1:] == "'" and len(text) > 1:
        return text[1:-1].replace("''", "'")
    return re.sub(r"\s+#.*$", "", text)


def yaml(text):
    """The part of YAML that lock files and compose files use: maps, lists and plain values,
    all values as text. Several documents become a list. {...} and [...] stay text."""
    documents = [_document(part) for part in re.split(r"(?m)^---\s*$", text)]
    return [d for d in documents if d]


def _document(text):
    lines = []
    for raw in text.splitlines():
        body = raw.strip()
        if body and not body.startswith(("#", "%")):
            lines.append((len(raw) - len(raw.lstrip(" ")), body))
    pos = 0

    def node(indent):
        return items(indent) if lines[pos][1].startswith("- ") or lines[pos][1] == "-" else entries(indent)

    def below(indent, same_list):
        """What belongs to a key: deeper lines, or a list at the same depth."""
        if pos < len(lines) and (lines[pos][0] > indent or (same_list and lines[pos][0] == indent and lines[pos][1].startswith("-"))):
            return node(lines[pos][0])
        return ""

    def entries(indent):
        nonlocal pos
        result = {}
        while pos < len(lines) and lines[pos][0] == indent and not lines[pos][1].startswith("- "):
            m = KEY.match(lines[pos][1])
            pos += 1
            if not m:
                continue
            value = plain(m[2])
            if value in ("", "|", ">", "|-", ">-", "|+") or (value[:1] in "&!" and " " not in value):
                if value[:1] in ("|", ">"):
                    while pos < len(lines) and lines[pos][0] > indent:
                        pos += 1
                    value = ""
                else:
                    value = below(indent, True)
            else:
                while pos < len(lines) and lines[pos][0] > indent:
                    pos += 1
            result[plain(m[1])] = value
        while pos < len(lines) and lines[pos][0] > indent:
            pos += 1
        return result

    def items(indent):
        nonlocal pos
        result = []
        while pos < len(lines) and lines[pos][0] == indent and lines[pos][1].startswith("-"):
            body = lines[pos][1][1:].lstrip()
            shift = indent + len(lines[pos][1]) - len(body)
            if not body:
                pos += 1
                result.append(below(indent, False))
            elif KEY.match(body) and body[:1] not in "[{":
                lines[pos] = (shift, body)
                result.append(entries(shift))
            else:
                pos += 1
                result.append(plain(body))
        return result

    return node(lines[0][0]) if lines else None


def flow_list(text):
    """'[a, "b"]' -> ['a', 'b']; a list stays as it is."""
    return text if isinstance(text, list) else [plain(t) for t in text.strip("[] ").split(",") if t.strip()] if text else []


def jsonc(text):
    """JSON with comments and commas at the end."""
    text = re.sub(r'("(?:[^"\\]|\\.)*")|//[^\n]*|/\*.*?\*/', lambda m: m[1] or "", text, flags=re.S)
    text = re.sub(r'("(?:[^"\\]|\\.)*")|,(?=\s*[}\]])', lambda m: m[1] or "", text)
    return json.loads(text)


LICENSE_TEXTS = [
    ("AGPL-3.0", r"GNU AFFERO GENERAL PUBLIC LICENSE\s+Version 3"), ("LGPL-3.0", r"GNU LESSER GENERAL PUBLIC LICENSE\s+Version 3"),
    ("LGPL-2.1", r"GNU LESSER GENERAL PUBLIC LICENSE\s+Version 2\.1"), ("GPL-3.0", r"GNU GENERAL PUBLIC LICENSE\s+Version 3"),
    ("GPL-2.0", r"GNU GENERAL PUBLIC LICENSE\s+Version 2"), ("MPL-2.0", r"Mozilla Public License,? (?:Version|v\.?) ?2\.0"),
    ("Apache-2.0", r"Apache License,?\s+Version 2\.0"), ("OFL-1.1", r"SIL OPEN FONT LICENSE"), ("Unlicense", r"This is free and unencumbered software"),
    ("BSL-1.0", r"Boost Software License"), ("CC0-1.0", r"CC0 1\.0"), ("EPL-2.0", r"Eclipse Public License\s*-?\s*v(?:ersion)? ?2\.0"),
    ("MIT", r"Permission is hereby granted, free of charge, to any person obtaining a copy"),
    ("ISC", r"Permission to use, copy, modify, and(?:/or)? distribute this software for any"),
    ("BSD-3-Clause", r"Redistribution and use in source and binary forms[\s\S]*(?:Neither the name|names? of [\s\S]{0,80}may not be used)"),
    ("BSD-2-Clause", r"Redistribution and use in source and binary forms"),
    ("Zlib", r"This software is provided 'as-is', without any express or implied warranty"),
]


def license_from_text(text):
    """The SPDX name of a well-known license text, or nothing. Several licenses in one file: nothing either."""
    text = re.sub(r"[ \t\r\n*#/]+", " ", text[:60000])
    found = [name for name, mark in LICENSE_TEXTS if re.search(mark.replace(r"\s+", " "), text, re.I)]
    if "BSD-3-Clause" in found and "BSD-2-Clause" in found:
        found.remove("BSD-2-Clause")
    if len(found) > 1 and found[0] in ("AGPL-3.0", "GPL-3.0", "GPL-2.0", "LGPL-3.0", "LGPL-2.1"):
        found = found[:1]  # these texts mention the others
    return found[0] if len(found) == 1 else ""


# Names as people write them in package files -> SPDX
LICENSE_NAMES = [
    (r"apache.*2|^apache( software)? license$|^asl 2|^al-?2\.0$|^apache$", "Apache-2.0"),
    (r"affero.*3|agpl.*3", "AGPL-3.0"), (r"lesser.*2\.1|lgpl.*2\.1", "LGPL-2.1"), (r"lesser.*3|lgpl.*3", "LGPL-3.0"), (r"lesser|lgpl", "LGPL"),
    (r"(gnu general|\bgpl).*3", "GPL-3.0"), (r"(gnu general|\bgpl).*2.*classpath|classpath", "GPL-2.0 WITH Classpath-exception-2.0"), (r"(gnu general|\bgpl).*2", "GPL-2.0"),
    (r"mozilla.*2|^mpl[ -]?2", "MPL-2.0"), (r"mozilla|^mpl", "MPL"), (r"eclipse.*2|^epl[ -]?v?2", "EPL-2.0"), (r"eclipse.*1|^epl[ -]?v?1", "EPL-1.0"),
    (r"eclipse distribution|^edl", "BSD-3-Clause"), (r"^cddl|common development", "CDDL"), (r"^mit-0|mit no attribution", "MIT-0"),
    (r"^(the )?(mit|expat)( license.*)?( \(.*\))?$|^bouncy castle", "MIT"), (r"^isc", "ISC"),
    (r"bsd.*(3|new|revised|modified)|3-clause", "BSD-3-Clause"), (r"bsd.*(2|simplified)|2-clause", "BSD-2-Clause"), (r"^cc0", "CC0-1.0"),
    (r"public domain", "Public domain"), (r"python software|^psf", "PSF-2.0"), (r"unlicense", "Unlicense"), (r"^zlib", "Zlib"),
]


def license_name(text):
    """'The Apache Software License, Version 2.0' -> 'Apache-2.0'; what is not known stays as it is."""
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text or len(text) > 120:
        return license_from_text(text)
    if re.search(r"\b(OR|AND|WITH)\b|^[\w.+]+-[\w.+-]+$", text) or "/" in text and "://" not in text:
        return text
    for mark, name in LICENSE_NAMES:
        if re.search(mark, text, re.I):
            return name
    return text
