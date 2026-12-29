"""Looks up licenses and descriptions in the public package lists. It is the only part of
this tool that goes online, and only when you start it:

    python3 app-anatomy.py lookup [app ...]      what is in the apps and named by them
    python3 app-anatomy.py lookup --all          also build tools and what is brought along (takes longer)
    python3 app-anatomy.py lookup --dry-run      only show what would be asked, and where

It sends the names and versions of public libraries, nothing about the app: no name, no
path, no code. It does not open the apps' folders. The answers are kept in data/known.json, so
each one is asked for only once. A library that comes from a GitHub address is asked for
at GitHub, which allows 60 questions an hour. If an app uses private packages, look at
--dry-run first: their names would be sent too."""
import guard

HOSTS = {"registry.npmjs.org", "pypi.org", "pub.dev", "rubygems.org", "api.nuget.org", "static.crates.io", "repo1.maven.org", "dl.google.com",
         "api.deps.dev", "cdn.cocoapods.org", "cdn.jsdelivr.net", "raw.githubusercontent.com", "api.github.com"}
guard.install(files=["data/known.json"], hosts=HOSTS)

import argparse
import hashlib
import io
import json
import os
import re
import ssl
import sys
import tarfile
import time
import tomllib
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

import model
from formats import license_from_text, license_name


def certificates():
    """Python from python.org comes without a list of trusted certificates on a Mac; then the system's list is used."""
    context, paths = ssl.create_default_context(), ssl.get_default_verify_paths()
    if not context.cert_store_stats()["x509_ca"] and not (paths.capath and os.listdir(paths.capath)):
        for path in ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt"):
            if os.path.exists(path):
                context.load_verify_locations(path)
                break
    return context


TRUST = certificates()


class NotThere(Exception):
    pass


def get(url, as_json=True, raw=False):
    if url.split("/")[2] not in HOSTS:
        raise NotThere(url)
    request = urllib.request.Request(url, headers={"User-Agent": "app-anatomy", "Accept": "application/json" if as_json else "*/*"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=20, context=TRUST) as answer:
                data = answer.read(20_000_000)
                if raw:
                    return data
                text = data.decode("utf-8", "replace")
                return json.loads(text) if as_json else text
        except urllib.error.HTTPError as error:
            if error.code not in (429, 502, 503) or attempt == 2 or "api.github.com" in url:
                if "api.github.com" in url and error.code in (403, 429):
                    raise  # its limit for the hour is used up
                if error.code in (404, 410):
                    raise NotThere(url) from None
                raise
            time.sleep(2 + 3 * attempt)


def npm(name, version):
    p = get(f"https://registry.npmjs.org/{quote(name, safe='@')}/{quote(version)}")
    value = p.get("license") or p.get("licenses") or ""
    if isinstance(value, list):
        value = " OR ".join(v.get("type", "") if isinstance(v, dict) else v for v in value)
    return value.get("type", "") if isinstance(value, dict) else value, p.get("description")


def pypi(name, version):
    p = get(f"https://pypi.org/pypi/{quote(name)}/{quote(version)}/json")["info"]
    marks = [c.rpartition(" :: ")[2] for c in p.get("classifiers") or [] if c.startswith("License :: ") and not c.endswith("OSI Approved")]
    short = p.get("license") or ""
    return p.get("license_expression") or (short if 0 < len(short) < 60 else "") or " OR ".join(marks) or license_from_text(short), p.get("summary")


def pub(name, version):
    tags = get(f"https://pub.dev/api/packages/{quote(name)}/score").get("tags") or []
    names = [t.removeprefix("license:") for t in tags if t.startswith("license:") and t not in ("license:fsf-libre", "license:osi-approved", "license:unknown")]
    return " AND ".join(SPDX.get(n, n) for n in names), get(f"https://pub.dev/api/packages/{quote(name)}")["latest"]["pubspec"].get("description")


SPDX = {n.lower(): n for n in ("MIT", "Apache-2.0", "BSD-3-Clause", "BSD-2-Clause", "ISC", "MPL-2.0", "GPL-3.0", "GPL-2.0", "LGPL-3.0", "LGPL-2.1", "AGPL-3.0", "Zlib", "Unlicense")}


def gem(name, version):
    p = get(f"https://rubygems.org/api/v2/rubygems/{quote(name)}/versions/{quote(version)}.json")
    return " OR ".join(p.get("licenses") or []), p.get("summary") or p.get("description")


def nuget(name, version):
    name = name.lower()
    text = get(f"https://api.nuget.org/v3-flatcontainer/{quote(name)}/{quote(version.lower())}/{quote(name)}.nuspec", False)
    m = re.search(r'<license type="expression">([^<]+)<', text)
    about = re.search(r"<description>([^<]+)<", text)
    return m[1] if m else "", about[1] if about else ""


def cargo(name, version):
    """From the package itself, unpacked only in memory: the list at crates.io allows one question a second."""
    data = get(f"https://static.crates.io/crates/{quote(name)}/{quote(name)}-{quote(version)}.crate", raw=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        p = tomllib.loads(archive.extractfile(f"{name}-{version}/Cargo.toml").read().decode("utf-8"))["package"]
    return p.get("license"), p.get("description")


def maven(name, version, deep=0):
    group, _, artifact = name.partition(":")
    if not artifact:
        raise NotThere("a plugin")
    path = f"{group.replace('.', '/')}/{artifact}/{version}/{artifact}-{version}.pom"
    google = re.match(r"androidx|com\.android|com\.google\.(android|firebase|gms|mlkit)", group)
    for base in (("https://dl.google.com/android/maven2/", "https://repo1.maven.org/maven2/") if google else ("https://repo1.maven.org/maven2/",)):
        try:
            text = get(base + quote(path), False)
            break
        except NotThere:
            continue
    else:
        raise NotThere(name)
    tree = ET.fromstring(re.sub(r'\sxmlns(:\w+)?="[^"]+"|\s\w+:schemaLocation="[^"]+"', "", text))
    names = [license_name(l.findtext("name")) for l in tree.findall("licenses/license")]
    parent = tree.find("parent")
    if not names and parent is not None and deep < 6:
        names = [maven(f'{parent.findtext("groupId").strip()}:{parent.findtext("artifactId").strip()}', parent.findtext("version").strip(), deep + 1)[0]]
    return " OR ".join(dict.fromkeys(n for n in names if n)), tree.findtext("description")


def go(name, version):
    p = get(f"https://api.deps.dev/v3/systems/go/packages/{quote(name, safe='')}/versions/v{quote(version, safe='')}")
    return " AND ".join(l for l in p.get("licenses") or [] if l != "non-standard"), ""


def pod(name, version):
    a, b, c = hashlib.md5(name.encode()).hexdigest()[:3]
    p = get(f"https://cdn.cocoapods.org/Specs/{a}/{b}/{c}/{quote(name)}/{quote(version)}/{quote(name)}.podspec.json")
    value = p.get("license") or ""
    return value.get("type", "") if isinstance(value, dict) else value, p.get("summary")


def vcpkg(name, version):
    p = json.loads(get(f"https://raw.githubusercontent.com/microsoft/vcpkg/master/ports/{quote(name)}/vcpkg.json", False))
    about = p.get("description")
    return p.get("license"), about[0] if isinstance(about, list) else about


def github(url):
    m = re.match(r"https://github\.com/([\w.\-]+/[\w.\-]+)$", url or "")
    if not m:
        raise NotThere(url)
    p = get(f"https://api.github.com/repos/{m[1]}")
    name = (p.get("license") or {}).get("spdx_id") or ""
    return "" if name == "NOASSERTION" else name, p.get("description")


SOURCES = {"npm": npm, "pypi": pypi, "pub": pub, "gem": gem, "nuget": nuget, "cargo": cargo, "maven": maven, "gradle": maven, "go": go, "pod": pod, "vcpkg": vcpkg}


def ask(p):
    system, name = p["id"].split(":", 1)
    version = p["version"]
    source = SOURCES.get(system)
    try:
        if source and not (p.get("url") and system in ("cargo", "npm", "pypi", "pub", "gem")) and (system == "vcpkg" or re.match(r"\d", version)):
            license_, about = source(name, version)
        else:
            license_, about = github(p.get("url"))
    except NotThere:
        return None
    except Exception as error:
        return f"{type(error).__name__} {getattr(error, 'code', '')}".strip()
    return {"license": license_name(license_ or ""), "about": re.sub(r"<[^>]+>|\s+", " ", about or "").strip()[:200]}


def questions(apps=(), everything=False, again=False):
    """{key: package} of what is not known yet"""
    known, wanted = model.known(), {}
    for app_id in apps or model.app_ids():
        scan = model.load(f"data/scans/{app_id}.json")
        for p in scan["direct"] + (scan["indirect"] if everything else []):
            key = model.known_key(p)
            can = p["id"].split(":", 1)[0] in SOURCES or p.get("url")
            can = can and (p["version"][:1].isdigit() or p["id"].startswith("vcpkg:") or p.get("url")) and (everything or p["kind"] == "runtime")
            if can and (key not in known or again and not known[key]["license"]) and (not p["license"] or not (p.get("about") or "via" in p)):
                wanted[key] = p
    return wanted


def look_up(wanted, tell=lambda number: None):
    """Asks, and keeps the answers. Returns (how many have no license, [what was not reached])."""
    known, failed, empty = model.known(), [], 0

    def keep():
        (model.HOME / "data/known.json").write_text(json.dumps(dict(sorted(known.items())), indent=0, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")

    with ThreadPoolExecutor(12) as pool:
        for number, (key, answer) in enumerate(zip(wanted, pool.map(ask, wanted.values())), 1):
            if number % 200 == 0:
                keep()
                tell(number)
            if isinstance(answer, str):
                failed.append(f"{key} ({answer})")
            else:
                known[key] = answer or {"license": "", "about": ""}
                empty += not (answer and answer["license"])
    keep()
    return empty, failed


def serve():
    """For ui.py: waits for a line such as {"apps": ["my-app"], "send": false} and answers with one line.
    Without "send" it only says what it would ask."""
    for line in sys.stdin:
        try:
            order = json.loads(line)
            wanted = questions(order["apps"])
            answer = {"names": sorted(wanted), "hosts": sorted(HOSTS)}
            if order.get("send") and wanted:
                answer["empty"], failed = look_up(wanted)
                answer["failed"] = len(failed)
        except Exception as error:
            answer = {"error": f"{type(error).__name__}: {error}"}
        print(json.dumps(answer), flush=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="app-anatomy.py lookup", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("apps", nargs="*")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--again", action="store_true", help="also ask again where there was no license")
    parser.add_argument("--dry-run", action="store_true", help="only show what would be sent")
    parser.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.serve:
        return serve()
    wanted = questions(args.apps, args.all, args.again)
    if args.dry_run:
        for key in sorted(wanted):
            print(key)
        print(f"{len(wanted)} questions, to: {', '.join(sorted(HOSTS))}")
        return 0
    print(f"{len(wanted)} to look up ...", flush=True)
    empty, failed = look_up(wanted, lambda number: print(f"  {number}", flush=True))
    print(f"{len(wanted) - len(failed)} answered, {empty} of them without a license. Next: python3 app-anatomy.py build")
    if failed:
        print(f"{len(failed)} not reached, start it again later: {', '.join(failed[:5])}")
    return 0
