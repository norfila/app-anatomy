"""Java with Maven: pom.xml with its parents and modules. Direct packages only. Licenses,
and versions set by a parent from elsewhere, come from the copies on this computer."""
import functools
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from formats import license_name

from . import Direct, package, text_of

ECOSYSTEM = "maven"
COMPLETE = False


def is_root(files):
    return "pom.xml" in files


def parse(path):
    text = re.sub(r"<!DOCTYPE[^>]*>", "", text_of(path))
    return ET.fromstring(re.sub(r'\sxmlns(:\w+)?="[^"]+"|\s\w+:schemaLocation="[^"]+"', "", text))


@functools.cache
def cached_pom(group, artifact, version, deep=0):
    """What Maven's or Gradle's copy of a package says about itself."""
    path = Path(os.environ.get("M2_REPO") or Path.home() / ".m2/repository") / group.replace(".", "/") / artifact / version / f"{artifact}-{version}.pom"
    if not path.exists():
        store = Path(os.environ.get("GRADLE_USER_HOME") or Path.home() / ".gradle") / "caches/modules-2/files-2.1" / group / artifact / version
        path = next(iter(store.glob("*/*.pom")), None) if store.is_dir() else None
    if not path:
        return None
    tree = parse(path)
    names = [license_name(l.findtext("name")) for l in tree.findall("licenses/license")]
    parent = tree.find("parent")
    up = cached_pom(*(parent.findtext(t) or "" for t in ("groupId", "artifactId", "version")), deep + 1) if parent is not None and deep < 6 else None
    about = re.sub(r"\s+", " ", tree.findtext("description") or "").strip()
    return {"tree": tree, "license": " OR ".join(n for n in names if n) or (up["license"] if up else ""), "about": about[:200], "up": up}


class Pom:
    def __init__(self, path, tree, up=None, values=(), managed=()):
        self.path, self.tree, self.up = path, tree, up
        self.values = {**(up.values if up else dict(values)), **{p.tag: (p.text or "").strip() for p in tree.findall("properties/*")}}
        self.values["project.version"] = tree.findtext("version") or tree.findtext("parent/version") or ""
        self.values["project.groupId"] = tree.findtext("groupId") or tree.findtext("parent/groupId") or ""
        self.id = self.values["project.groupId"], (tree.findtext("artifactId") or "").strip()
        self.managed = dict(up.managed if up else managed)

    def text(self, node, tag):
        value = (node.findtext(tag) or "").strip()
        for _ in range(8):
            if "${" not in value:
                break
            value = re.sub(r"\$\{([^}]+)\}", lambda m: self.values.get(m[1].replace("pom.", "project."), ""), value)
        return value

    def manage(self, poms):
        """Versions this pom sets for all below it; an imported list counts too."""
        for d in self.tree.findall("dependencyManagement/dependencies/dependency"):
            key, version = (self.text(d, "groupId"), self.text(d, "artifactId")), self.text(d, "version")
            if self.text(d, "scope") == "import":
                there = poms.get(key)
                if there is None and version and cached_pom(*key, version):
                    there = outside(*key, version)
                if there:
                    for k, v in there.managed.items():
                        self.managed.setdefault(k, v)
            else:
                self.managed[key] = (version, self.text(d, "scope"))


def outside(group, artifact, version, deep=0):
    found = cached_pom(group, artifact, version)
    if not found or deep > 6:
        return None
    parent = found["tree"].find("parent")
    up = outside(*(parent.findtext(t) or "" for t in ("groupId", "artifactId", "version")), deep + 1) if parent is not None else None
    pom = Pom(None, found["tree"], up)
    pom.manage({})
    return pom


def read(root):
    poms, order, folders = {}, [], []

    def visit(path, up):
        path = path / "pom.xml" if path.is_dir() else path
        if not path.exists() or path in folders:
            return
        folders.append(path)
        tree = parse(path)
        parent = tree.find("parent")
        above = up
        if parent is not None:
            key = (parent.findtext("groupId") or "").strip(), (parent.findtext("artifactId") or "").strip()
            above = poms.get(key) or outside(*key, (parent.findtext("version") or "").strip()) or (up if up and up.id == key else None)
        pom = Pom(path, tree, above)
        poms[pom.id] = pom
        pom.manage(poms)
        order.append(pom)
        for module in tree.findall("modules/module") + tree.findall("profiles/profile/modules/module"):
            visit((path.parent / (module.text or "").strip()).resolve(), pom)

    visit(root.resolve(), None)
    direct, versions = Direct(), {}
    for pom in order:
        for d in pom.tree.findall("dependencies/dependency") + pom.tree.findall("profiles/profile/dependencies/dependency"):
            key = pom.text(d, "groupId"), pom.text(d, "artifactId")
            if key in poms or key[0] == pom.values["project.groupId"] or not all(key):
                continue
            version, scope = pom.managed.get(key, ("", ""))
            name = ":".join(key), pom.text(d, "version") or version
            direct.add(name, "build" if (pom.text(d, "scope") or scope) in ("test", "provided") else "runtime",
                       part=pom.path.parent.relative_to(root.resolve()).as_posix())
    result = []
    for (name, version), more in direct.items():
        info = cached_pom(*name.split(":"), version) if version else None
        result.append(package(ECOSYSTEM, name, version, info["license"] if info else "", about=info["about"] if info else "", **more))
    return {"direct": result, "indirect": [], "done": [root / p.parent.relative_to(root.resolve()) for p in folders]}
