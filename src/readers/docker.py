"""Docker: the images a server runs in or beside, and the system packages put into them.
An image that only builds something counts as a build tool."""
import re

from formats import plain, yaml

from . import Direct, below, package, text_of, walk

ECOSYSTEM = "docker"
COMPLETE = False
ASIDE = re.compile(r"(^|[._-])(dev|develop|devcontainer|test|tests|ci|e2e|debug|expected|example)([._-]|$)", re.I)
SMALL = {"ca-certificates", "curl", "wget", "tzdata", "bash", "xz-utils", "gnupg", "file", "unzip", "tar", "sudo", "procps", "locales", "shadow", "tini", "gosu", "su-exec", "openssh", "git", "make"}


def files_of(files):
    return [f for f in files if re.match(r"(.*\.)?(Dockerfile|Containerfile)(\..*)?$", f) and not f.endswith((".md", ".dockerignore"))
            or re.match(r"(docker-)?compose[\w.\-]*\.ya?ml$", f)]


def is_root(files):
    return bool(files_of(files))


def image(text):
    """'ghcr.io/x/y:1.2@sha256:...' -> ('ghcr.io/x/y', '1.2')"""
    text = text.split("@")[0]
    name, _, tag = text.rpartition(":") if ":" in text.rpartition("/")[2] else (text, "", "")
    return re.sub(r"^(docker\.io/)?(library/)?", "", name), "" if tag == "latest" else tag


def read(root):
    direct = Direct()
    files = files_of([p.name for p in root.iterdir() if p.is_file()])
    for file in files:
        text = text_of(root / file)
        # an image without an open port, and with no compose file beside it, is mostly one to build in
        serves = re.search(r"\.ya?ml$", file) or re.search(r"(?mi)^\s*EXPOSE\s", text) or any(f.endswith(("yml", "yaml")) for f in files)
        aside = "build" if ASIDE.search(file) or not serves else "runtime"
        if re.search(r"\.ya?ml$", file):
            for name, service in ((yaml(text) or [{}])[0].get("services") or {}).items():
                found = plain(service.get("image", "")) if isinstance(service, dict) else ""
                found = re.sub(r"\$\{\w+:?-([^}]*)\}", r"\1", found)
                if found and "$" not in found.split(":")[0] and not (isinstance(service, dict) and service.get("build")):
                    direct.add(("docker", *image(re.sub(r"\$\{?\w+\}?", "", found))), aside)
            continue
        text = re.sub(r"\\\s*\n(\s*#.*\n)*", " ", re.sub(r"(?m)^\s*#.*\n", "", text))
        values = {}
        fill = lambda t: re.sub(r"\$\{(\w+)(?::?-([^}]*))?\}|\$(\w+)", lambda m: values.get(m[1] or m[3], m[2] or ""), t)
        stages, order = {}, []
        for line in text.splitlines():
            word, _, rest = line.strip().partition(" ")
            word = word.upper()
            if word == "ARG" or word == "ENV":
                for k, v in re.findall(r"""(\w+)=("[^"]*"|'[^']*'|\S*)""", rest):
                    values[k] = fill(v.strip("\"'"))
            elif word == "FROM":
                m = re.match(r"(?:--\S+\s+)*(\S+)(?:\s+AS\s+(\S+))?", fill(rest), re.I)
                if m:
                    order.append((m[2] or f"#{len(order)}").lower())
                    stages[order[-1]] = {"from": m[1], "packages": set()}
            elif word == "RUN" and order:
                rest = fill(rest)
                for kind, names in re.findall(r"\b(apt-get|apt|apk|dnf|yum|microdnf)\b[^&;|]*?\b(?:install|add)\b([^&;|]*)", rest):
                    stages[order[-1]]["packages"] |= {n.split("=")[0] for n in names.split() if re.match(r"^[a-z0-9][\w.+\-]*(=\S+)?$", n)}
                for names in re.findall(r"\b(?:apt-get|apt|apk)\b[^&;|]*?\b(?:purge|remove|del)\b([^&;|]*)", rest):
                    stages[order[-1]]["packages"] -= set(names.split())
        final, chain = order[-1] if order else None, []
        while final in stages and final not in chain:
            chain.append(final)
            final = stages[final]["from"].lower()
        for name, stage in stages.items():
            kind = aside if name in chain else "build"
            if stage["from"].lower() not in stages and stage["from"] not in ("scratch", ""):
                direct.add(("docker", *image(stage["from"])), kind)
            if name in chain:
                for p in stage["packages"] - SMALL:
                    if not re.search(r"(-dev|-devel|-headers)$|^build-|^virtual", p):
                        direct.add(("apt", p, ""), kind)
    # the project's own image is not something it is made of
    direct = {k: v for k, v in direct.items() if root.name.lower() not in k[1].lower().split("/") + k[1].lower().rpartition("/")[2].split("-")}
    return {"direct": [package(*key, systems=["linux"] if key[0] == "apt" else None, **{k: v for k, v in more.items() if k != "systems"}) for key, more in direct.items()], "indirect": []}
