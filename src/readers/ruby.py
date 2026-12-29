"""Ruby: Gemfile.lock, with the groups from the Gemfile. The files name no licenses."""
import re

from . import Direct, package, split_graph, text_of

ECOSYSTEM = "gem"
COMPLETE = True
ASIDE = {"development", "test", "ci", "docs", "lint"}


def is_root(files):
    return "Gemfile.lock" in files


def read(root):
    text = text_of(root / "Gemfile.lock")
    versions, edges, own = {}, {}, set()
    for head, body in re.findall(r"(?m)^(GEM|GIT|PATH)\n((?:[ ]+.*\n?|\n(?= ))*)", text):
        name = None
        for line in body.splitlines():
            m = re.match(r"^(    |      )([\w.\-]+)(?: \(([^)]*)\))?!?$", line)
            if m and len(m[1]) == 4:
                name = m[2]
                versions[name] = re.sub(r"-(x86_64|x86|arm64|aarch64|arm|java|universal)\b.*$", "", m[3] or "")
                edges.setdefault(name, [])
                if head == "PATH":
                    own.add(name)
            elif m and name:
                edges[name].append(m[2])
    kinds = {}
    if (root / "Gemfile").exists():
        stack = []
        for line in text_of(root / "Gemfile").splitlines():
            line = re.sub(r"\s#.*$", "", line)
            m = re.match(r"\s*group\s+(.+?)\s+do\b", line)
            if m:
                stack.append(set(re.findall(r":(\w+)", m[1])) - {"optional", "true"})
            elif re.search(r"\bdo\b(\s*\|.*\|)?\s*$|^\s*(if|unless|case)\b", line):
                stack.append(set())
            elif re.match(r"\s*end\b", line) and stack:
                stack.pop()
            m = re.match(r"""\s*gem\s+["']([^"']+)["'](.*)""", line)
            if m:
                groups = set().union(*stack) | set(re.findall(r":(\w+)", (re.search(r"groups?(?::|\s*=>)\s*(\[[^\]]*\]|:\w+)", m[2]) or ["", ""])[1]))
                kinds[m[1]] = "build" if groups and groups <= ASIDE else "runtime"
    direct = Direct()
    block = (re.search(r"(?m)^DEPENDENCIES\n((?:  .*\n?)+)", text) or ["", ""])[1]
    for name in re.findall(r"(?m)^  ([\w.\-]+)", block):
        if name in versions and name not in own:
            direct.add(name, kinds.get(name, "runtime"))
    return split_graph(direct, {n: [d for d in ds if d in versions] for n, ds in edges.items()}, own,
                       lambda n, **more: package(ECOSYSTEM, n, versions[n], **more), lambda n: n)
