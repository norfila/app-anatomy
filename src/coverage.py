"""What was not understood. Compares the code and files in a project with what the readers
could read, so that a page never looks complete when it is not. A gap is a dict with
"kind" (its text is in src/locales/, under "gaps") and what that text needs."""
import os
import re
from collections import Counter

LANGUAGES = {  # name: (endings, readers of which one is enough)
    "Rust": (".rs", "cargo"), "JavaScript/TypeScript": (".js .jsx .ts .tsx .mjs .vue .svelte", "npm"), "Kotlin/Java": (".kt .java", "gradle maven"),
    "C/C++": (".c .cc .cpp .cxx .h .hpp", "vcpkg conan cmake"), "Objective-C": (".m .mm", "xcode pod swift"), "Swift": (".swift", "swift pod xcode"),
    "Python": (".py", "pypi"), "C#": (".cs", "nuget"), "Go": (".go", "go"), "Dart": (".dart", "pub"), "PHP": (".php", "composer"), "Ruby": (".rb", "gem"),
    "Elixir": (".ex .exs", ""), "Scala": (".scala", ""), "Haskell": (".hs", ""), "Lua": (".lua", ""), "Zig": (".zig", ""), "R": (".r", ""), "Perl": (".pl .pm", ""),
    "Clojure": (".clj .cljs", ""), "Erlang": (".erl", ""), "F#": (".fs", "nuget"), "Visual Basic": (".vb", "nuget"), "Pascal": (".pas .dpr", ""), "Julia": (".jl", ""), "Nim": (".nim", ""),
}
ENDINGS = {e: name for name, (ends, _) in LANGUAGES.items() for e in ends.split()}
# Package files that nothing reads: the file, or one that lacks the lock file beside it
UNREAD = re.compile(r"^(mix\.exs|build\.sbt|stack\.yaml|.+\.cabal|project\.clj|deps\.edn|rebar\.config|build\.zig\.zon|MODULE\.bazel|WORKSPACE|environment\.ya?ml|.+\.nimble|Manifest\.toml|"
                    r".+\.rockspec|shard\.yml|elm\.json|Package\.swift|Cargo\.toml|pubspec\.yaml|composer\.json|Gemfile|Podfile|Cartfile|packages\.config)$")
LOCK = {"Package.swift": "Package.resolved", "Cargo.toml": "Cargo.lock", "pubspec.yaml": "pubspec.lock", "composer.json": "composer.lock", "Gemfile": "Gemfile.lock", "Podfile": "Podfile.lock"}


def gaps(repo, used):
    from readers import ASIDE, below, text_of, walk
    found, code, unread, above = [], Counter(), {}, {}
    for folder, files in walk(repo):
        where = below(folder, repo)
        if ASIDE.search(where) or re.search(r"(^|/)(third[_-]?party|external|deps|generated|migrations|ephemeral)(/|$)", where, re.I):
            continue
        for lock in LOCK.values():
            if lock in files:
                above[where, lock] = True
        for file in files:
            language = ENDINGS.get(os.path.splitext(file)[1].lower())
            if language and not (file.endswith(".ts") and re.search(r"transl|locale|lang|i18n", where + file, re.I)):  # Qt keeps translations in .ts
                code[language] += 1
            if UNREAD.match(file):
                lock = LOCK.get(file)
                parents = [where] + [p for p in _parents(where)]
                if lock and any((p, lock) in above for p in parents):
                    continue
                unread.setdefault(file, []).append(where)
    if (repo / ".gitmodules").exists():
        for path in re.findall(r"(?m)^\s*path\s*=\s*(\S+)", text_of(repo / ".gitmodules")):
            if not (repo / path).is_dir() or not any((repo / path).iterdir()):
                found.append({"kind": "submodule", "path": path})
    total = sum(code.values())
    for language, count in code.most_common():
        readers = LANGUAGES[language][1].split()
        if count >= 3 and count >= total * .04 and not set(readers) & set(used):
            found.append({"kind": "language", "name": language, "files": count, "share": round(100 * count / total)})
    for file, places in sorted(unread.items()):
        found.append({"kind": "no_lock" if file in LOCK else "file", "name": file, "lock": LOCK.get(file, ""), "path": places[0], "count": len(places)})
    return found


def _parents(where):
    while where != ".":
        where = where.rpartition("/")[0] or "."
        yield where


NOT_A_SERVICE = re.compile(r"(^|\.)(w3\.org|example\.(com|org|net)|localhost|schemas?\..*|apache\.org|gnu\.org|opensource\.org|mozilla\.org|stackoverflow\.com|wikipedia\.org|creativecommons\.org|"
                           r"developer\..*|docs?\..*|learn\..*|man7\.org|npmjs\.(com|org)|fsf\.org|xmlsoap\.org|adobe\.com|ietf\.org|rfc-editor\.org|json-schema\.org)$|^(127|192|10|0)\.")


def hints(repo):
    """Addresses in the code, permissions and notes, for what no package file names."""
    from readers import ASIDE, below, text_of, walk
    hosts, where, lines, notes = Counter(), {}, [], []
    for folder, files in walk(repo):
        place = below(folder, repo)
        if ASIDE.search(place) or re.search(r"(^|/)(\w+Test|translations|i18n|locales?)(/|$)", place):
            continue
        for file in files:
            path = folder / file
            if file == "AndroidManifest.xml":
                rights = sorted(set(re.findall(r'uses-permission[^>]*android:name="(?:android\.permission\.)?([\w.]+)"', text_of(path))))
                if rights:
                    lines.append(f'Permissions in {place}: {", ".join(rights)}')
                    if "INTERNET" not in rights:
                        lines.append("  Without INTERNET this part cannot go online by itself.")
            if re.match(r"(third.?party|notice|credits|acknowledg|licenses?[-_.]|dependencies)", file, re.I) or file.endswith((".entitlements", ".iss", ".nsi", ".wxs")):
                notes.append(f"{place}/{file}".removeprefix("./"))
            if os.path.splitext(file)[1].lower() not in ENDINGS or path.stat().st_size > 1_000_000:
                continue
            for line in text_of(path).splitlines():
                if "://" not in line or re.match(r"\s*(//|\*|#|/\*|<!--|///)", line):
                    continue
                for host in re.findall(r"""["'`(](?:https?|wss?)://([a-z0-9][a-z0-9.\-]+\.[a-z]{2,})""", line, re.I):
                    if not NOT_A_SERVICE.search(host.lower()):
                        hosts[host.lower()] += 1
                        where.setdefault(host.lower(), f"{place}/{file}".removeprefix("./"))
    lines += [f"Address in the code: {host} ({count}x, first in {where[host]})" for host, count in hosts.most_common(25)]
    lines += [f"May name shipped parts: {n}" for n in notes[:15]]
    return lines
