"""python3 -m unittest discover tests     (small made-up projects, nothing is downloaded)"""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "src"))
import formats  # noqa: E402
import model  # noqa: E402
import render  # noqa: E402
import sorting  # noqa: E402
import versions  # noqa: E402
from readers import ReadError, cargo, read_project  # noqa: E402

TAXONOMY = model.load("data/taxonomy.json")


def project(files):
    folder = tempfile.TemporaryDirectory()
    for name, text in files.items():
        path = Path(folder.name) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")
    return folder


class Readers(unittest.TestCase):
    def read(self, files):
        with project(files) as folder:
            data = read_project(folder)
        self.direct = {p["id"].split(":", 1)[1]: (p["version"], p["kind"]) for p in data["direct"]}
        self.indirect = {p["id"].split(":", 1)[1]: (p["version"], p["via"]) for p in data["indirect"]}
        self.licenses = {p["id"].split(":", 1)[1]: p["license"] for p in data["direct"] + data["indirect"]}
        return data

    def test_cargo(self):
        source = 'source = "registry+https://github.com/rust-lang/crates.io-index"\n'
        data = self.read({
            "Cargo.toml": '[package]\nname = "mine"\n[dependencies]\na-lib = "1"\nren = { package = "real-name", version = "2" }\n'
                          '[target.\'cfg(windows)\'.dependencies]\nwin = "1"\n[dev-dependencies]\ntester = "1"\n',
            "Cargo.lock": '[[package]]\nname = "mine"\nversion = "0.1.0"\ndependencies = ["a-lib 1.2.0", "real-name", "win", "tester"]\n'
                          + "".join(f'[[package]]\nname = "{n}"\nversion = "{v}"\n{source}dependencies = {json.dumps(d)}\n' for n, v, d in
                                    [("a-lib", "1.2.0", ["deep"]), ("a-lib", "0.9.0", []), ("real-name", "2.0.0", ["a-lib 0.9.0"]),
                                     ("win", "1.0.0", []), ("tester", "1.0.0", []), ("deep", "3.0.0", [])])})
        self.assertEqual(self.direct, {"a-lib": ("1.2.0", "runtime"), "real-name": ("2.0.0", "runtime"), "win": ("1.0.0", "runtime"), "tester": ("1.0.0", "build")})
        self.assertEqual(self.indirect, {"a-lib": ("0.9.0", ["real-name"]), "deep": ("3.0.0", ["a-lib"])})
        self.assertEqual([p["systems"] for p in data["direct"] if p["id"] == "cargo:win"], [["windows"]])

    def test_cargo_systems(self):
        for target, systems in {"cfg(unix)": ["macos", "linux"], 'cfg(all(unix, not(target_os = "macos")))': ["linux"],
                                'cfg(any(windows, target_os = "linux"))': ["windows", "linux"], "x86_64-apple-darwin": ["macos"], "cfg(any(unix, windows))": None}.items():
            self.assertEqual(cargo.cfg_systems(target), systems, target)

    def test_npm(self):
        self.read({"package-lock.json": {"packages": {
            "": {"name": "mine", "dependencies": {"a": "^1"}, "devDependencies": {"@x/tool": "^2"}},
            "node_modules/a": {"version": "1.1.0", "license": "MIT", "dependencies": {"b": "1"}},
            "node_modules/a/node_modules/b": {"version": "1.0.0", "license": "ISC"},
            "node_modules/b": {"version": "2.0.0"}, "node_modules/@x/tool": {"version": "2.0.0", "dependencies": {"b": "2"}}}}})
        self.assertEqual(self.direct, {"a": ("1.1.0", "runtime"), "@x/tool": ("2.0.0", "build")})
        files = {"package.json": {"dependencies": {"a": "^1.0.0"}}, "node_modules/a/package.json": {"version": "1.4.0", "license": "MIT"}}
        for more in ({}, {"pnpm-lock.yaml": ""}):  # an empty lock file must not look like "uses nothing"
            data = self.read({**files, **more})
            self.assertEqual((self.direct, data["complete"]), ({"a": ("1.4.0", "runtime")}, False))
            self.assertEqual([g["name"] for g in data["gaps"] if g["kind"] == "file"], list(more))

    def test_workspaces(self):
        people = {"package.json": {"name": "mine", "workspaces": ["packages/*"]}, "packages/web/package.json": {"name": "web", "dependencies": {"a": "^1", "api": "workspace:*"}},
                  "packages/api/package.json": {"name": "api", "devDependencies": {"t": "^2"}, "dependencies": {"b": "^3"}}}
        want = {"a": ("1.1.0", "runtime"), "b": ("3.0.0", "runtime"), "t": ("2.0.0", "build")}
        self.read({**people, "yarn.lock": '# yarn lockfile v1\n\na@^1:\n  version "1.1.0"\n  dependencies:\n    deep "^4"\n\nb@^3:\n  version "3.0.0"\n\ndeep@^4:\n  version "4.0.0"\n\nt@^2:\n  version "2.0.0"\n'})
        self.assertEqual((self.direct, self.indirect), (want, {"deep": ("4.0.0", ["a"])}))
        entry = lambda deps: "".join(f"      {n}:\n        specifier: x\n        version: {v}\n" for n, v in deps.items())
        self.read({**people, "pnpm-workspace.yaml": "packages:\n  - packages/*\n", "pnpm-lock.yaml": "lockfileVersion: '9.0'\n\nimporters:\n\n  .: {}\n\n  packages/web:\n    dependencies:\n" + entry({"a": "1.1.0", "api": "link:../api"})
                   + "\n  packages/api:\n    dependencies:\n" + entry({"b": "3.0.0"}) + "    devDependencies:\n" + entry({"t": "2.0.0"})
                   + "\npackages:\n\n" + "".join(f"  {n}:\n    resolution: {{integrity: x}}\n\n" for n in ("a@1.1.0", "b@3.0.0", "deep@4.0.0", "t@2.0.0"))
                   + "snapshots:\n\n  a@1.1.0:\n    dependencies:\n      deep: 4.0.0\n\n  b@3.0.0: {}\n\n  deep@4.0.0: {}\n\n  t@2.0.0: {}\n"})
        self.assertEqual((self.direct, self.indirect), (want, {"deep": ("4.0.0", ["a"])}))

    def test_ruby(self):
        self.read({"Gemfile": 'gem "rails"\ngroup :development, :test do\n  gem "rspec-rails"\nend\n',
                   "Gemfile.lock": "GEM\n  remote: https://rubygems.org/\n  specs:\n    rack (3.2.0)\n    rails (8.1.0)\n      rack (>= 3)\n    rspec-rails (8.0.0)\n\nPLATFORMS\n  ruby\n\nDEPENDENCIES\n  rails\n  rspec-rails\n"})
        self.assertEqual((self.direct, self.indirect), ({"rails": ("8.1.0", "runtime"), "rspec-rails": ("8.0.0", "build")}, {"rack": ("3.2.0", ["rails"])}))

    def test_native(self):
        data = self.read({"vcpkg.json": {"dependencies": ["zlib", {"name": "qtbase"}]}, "CMakeLists.txt": "project(mine)\nfind_package(ZLIB REQUIRED)\nfind_package(Botan 3)\n", "main.cpp": "int main(){}"})
        self.assertEqual({p["id"].split(":")[0]: p["id"] for p in data["direct"] if "otan" in p["id"]}, {"cmake": "cmake:Botan"})
        self.assertEqual(sum("zlib" in p["id"].lower() for p in data["direct"]), 1)
        self.read({"Podfile": "pod 'FMDB'\n", "Podfile.lock": "PODS:\n  - FMDB (2.7.12):\n    - FMDB/standard (= 2.7.12)\n  - FMDB/standard (2.7.12)\n\nDEPENDENCIES:\n  - FMDB\n"})
        self.assertEqual(self.direct["FMDB"], ("2.7.12", "runtime"))

    def test_from_git(self):
        self.read({"Cargo.toml": '[package]\nname = "mine"\n[dependencies]\nfork = { git = "https://github.com/me/fork" }\n',
                   "Cargo.lock": '[[package]]\nname = "mine"\nversion = "0.1.0"\ndependencies = ["fork"]\n[[package]]\nname = "fork"\nversion = "1.0.0"\nsource = "git+https://github.com/me/fork?rev=1#abc"\n'})
        self.assertEqual(self.direct, {"fork": ("1.0.0", "runtime")})

    def test_gaps(self):
        kinds = lambda files: {g["kind"] for g in self.read(files)["gaps"]}
        self.assertEqual(kinds({"package.json": {"dependencies": {"a": "1.0.0"}}, **{f"src/{n}.zig": "x\n" * 50 for n in range(9)}} | {f"src/{n}.rb": "x\n" * 50 for n in range(9)}), {"language"})
        self.assertEqual(kinds({"Gemfile": 'gem "a"\n', "package-lock.json": {"packages": {"": {}}}}), {"no_lock"})
        self.assertIn("unreadable", kinds({"package-lock.json": "{ broken", "go.mod": "module me\nrequire a.b/c v1.0.0\n"}))
        self.assertEqual(self.direct, {"a.b/c": ("1.0.0", "runtime")}, "the other readers go on")
        self.assertIn("submodule", kinds({".gitmodules": '[submodule "x"]\n\tpath = libs/x\n\turl = https://example.org/x\n', "go.mod": "module me\n"}))

    def test_shipped(self):
        self.read({"package.json": {}, "assets/Roboto-Regular.woff2": "x", "assets/Roboto-Bold.woff2": "x", "win/heif-" + "0a" * 16 + ".dll": "x", "tests/other.dll": "x"})
        self.assertEqual({n for n, (_, kind) in self.direct.items() if kind == "runtime"}, {"Roboto", "heif"})

    def test_version(self):
        for files, want in (({"Cargo.toml": '[package]\nname = "a"\nversion = "1.2.3"\n'}, "1.2.3"), ({"package.json": {"version": "2.0.0"}}, "2.0.0"),
                            ({"app/build.gradle.kts": 'android { defaultConfig {\n versionName = "3.1"\n} }'}, "3.1"), ({"CMakeLists.txt": "project(mine VERSION 4.5.6)"}, "4.5.6")):
            with project(files) as folder:
                self.assertEqual(versions.find(Path(folder))[1], want)

    def test_gradle(self):
        data = self.read({
            "settings.gradle.kts": "",
            "gradle/libs.versions.toml": '[versions]\nroom = "2.7.0"\n[libraries]\nroom-runtime = { module = "androidx.room:room-runtime", version.ref = "room" }\n'
                                         'room-compiler = { group = "androidx.room", name = "room-compiler", version.ref = "room" }\nui = { module = "androidx.compose.ui:ui" }\njunit = "junit:junit:4.13.2"\n'
                                         '[bundles]\nbase = ["room-runtime", "ui"]\n[plugins]\nandroid = { id = "com.android.application", version = "9.0.0" }\n',
            "app/build.gradle.kts": 'plugins {\n  alias(libs.plugins.android)\n}\ndependencies {\n  implementation(libs.bundles.base)\n  implementation(platform("androidx.compose:compose-bom:2026.10.00"))\n'
                                    '  // implementation("not:used:1")\n  ksp(libs.room.compiler)\n  testImplementation(libs.junit)\n  debugImplementation("x:debug-tool:1.0")\n}\n'})
        self.assertEqual(self.direct, {
            "androidx.room:room-runtime": ("2.7.0", "runtime"), "androidx.compose.ui:ui": ("", "runtime"), "androidx.compose:compose-bom": ("2026.10.00", "runtime"),
            "androidx.room:room-compiler": ("2.7.0", "build"), "junit:junit": ("4.13.2", "build"), "x:debug-tool": ("1.0", "build"), "com.android.application": ("9.0.0", "build")})
        self.assertFalse(data["complete"])

    def test_maven(self):
        self.read({"pom.xml": '<project xmlns="http://maven.apache.org/POM/4.0.0"><groupId>me</groupId><properties><v>3.1</v></properties><dependencies>'
                              "<dependency><groupId>g</groupId><artifactId>a</artifactId><version>${v}</version></dependency>"
                              "<dependency><groupId>j</groupId><artifactId>t</artifactId><version>5</version><scope>test</scope></dependency></dependencies></project>"})
        self.assertEqual(self.direct, {"g:a": ("3.1", "runtime"), "j:t": ("5", "build")})

    def test_python(self):
        self.read({"pyproject.toml": '[project]\nname = "mine"\ndependencies = ["Requests[socks]>=2"]\n[dependency-groups]\ndev = ["pytest"]\n',
                   "uv.lock": '[[package]]\nname = "requests"\nversion = "2.40.0"\ndependencies = [{ name = "idna" }]\n[[package]]\nname = "idna"\nversion = "3.9"\n[[package]]\nname = "pytest"\nversion = "9.0"\n'})
        self.assertEqual((self.direct, self.indirect), ({"requests": ("2.40.0", "runtime"), "pytest": ("9.0", "build")}, {"idna": ("3.9", ["requests"])}))
        self.read({"requirements.txt": "# note\nFlask==3.1.0  # web\n-r other.txt\n", "requirements-dev.txt": "black\n",
                   ".venv/lib/site-packages/flask-3.1.0.dist-info/METADATA": "Name: Flask\nVersion: 3.1.0\nLicense-Expression: BSD-3-Clause\n\ntext"})
        self.assertEqual(self.direct, {"flask": ("3.1.0", "runtime"), "black": ("", "build")})
        self.assertEqual(self.licenses["flask"], "BSD-3-Clause")

    def test_go(self):
        self.read({"go.mod": "module me\n\nrequire github.com/a/b v1.2.3\nrequire (\n\tgolang.org/x/net v0.40.0 // indirect\n)\n"})
        self.assertEqual((self.direct, self.indirect), ({"github.com/a/b": ("1.2.3", "runtime")}, {"golang.org/x/net": ("0.40.0", [])}))

    def test_dotnet(self):
        self.read({"App/App.csproj": '<Project><ItemGroup><PackageReference Include="A" /><PackageReference Include="Tool" Version="1.0" PrivateAssets="all" /></ItemGroup></Project>',
                   "Directory.Packages.props": '<Project><PackageVersion Include="A" Version="4.0" /></Project>',
                   "App/packages.lock.json": {"dependencies": {"net10.0": {"A": {"type": "Direct", "resolved": "4.0.1", "dependencies": {"B": "1.0"}}, "B": {"type": "Transitive", "resolved": "1.0.0"}}}}})
        self.assertEqual((self.direct, self.indirect), ({"A": ("4.0.1", "runtime"), "Tool": ("1.0", "build")}, {"B": ("1.0.0", ["A"])}))

    def test_dart_swift_php(self):
        self.read({"pubspec.lock": 'packages:\n  http:\n    dependency: "direct main"\n    source: hosted\n    version: "1.5.0"\n  meta:\n    dependency: transitive\n    source: hosted\n    version: "1.16.0"\n'})
        self.assertEqual((self.direct, self.indirect), ({"http": ("1.5.0", "runtime")}, {"meta": ("1.16.0", [])}))
        self.read({"Package.swift": '.package(url: "https://github.com/x/Alamo.git", from: "5.0.0")',
                   "Package.resolved": {"pins": [{"identity": "alamo", "state": {"version": "5.1.0"}}, {"identity": "nio", "state": {"version": "2.0.0"}}]}})
        self.assertEqual((set(self.direct), set(self.indirect)), ({"alamo"}, {"nio"}))
        self.read({"composer.json": {"require": {"php": ">=8", "a/b": "^1"}}, "composer.lock": {"packages": [{"name": "a/b", "version": "v1.2", "license": ["MIT"], "require": {"c/d": "1"}}, {"name": "c/d", "version": "1.0"}]}})
        self.assertEqual((self.direct, self.indirect), ({"a/b": ("1.2", "runtime")}, {"c/d": ("1.0", ["a/b"])}))

    def test_nothing_to_read(self):
        with project({"readme.txt": ""}) as folder, self.assertRaises(ReadError):
            read_project(folder)


class OnlyReads(unittest.TestCase):
    def attempt(self, code, folder, how=""):
        run = subprocess.run([sys.executable, "-B", "-c", f"import sys; sys.path.insert(0, 'src'); import guard; guard.install({how})\nimport os, pathlib, shutil, subprocess, socket\nF = {str(folder)!r}\n{code}"],
                             cwd=HOME, capture_output=True, text=True)
        return "guard.Refused" in run.stderr

    def test_everything_else_is_refused(self):
        with project({"a.txt": "same", "sub/b.txt": "same"}) as folder:
            for code in ('open(F + "/a.txt", "w")', 'open(F + "/a.txt", "a")', 'open(F + "/a.txt", "r+")', 'open(F + "/new.txt", "x")',
                         'pathlib.Path(F, "a.txt").write_text("x")', 'os.open(F + "/a.txt", os.O_RDWR)', 'os.remove(F + "/a.txt")', 'os.mkdir(F + "/new")',
                         'os.rmdir(F + "/sub")', 'shutil.rmtree(F)', 'os.rename(F + "/a.txt", F + "/c.txt")', 'os.chmod(F + "/a.txt", 0)', 'os.utime(F + "/a.txt")',
                         'os.truncate(F + "/a.txt", 0)', 'shutil.copy(F + "/a.txt", F + "/c.txt")', 'os.symlink(F, "out/link")',
                         'open("out/../README.md", "a")', 'open("outside.txt", "w")', 'open("data/catalog.txt", "a")', 'open("src/new.py", "w")', 'os.system("true")', 'subprocess.run(["git", "status"])', 'socket.create_connection(("127.0.0.1", 9))'):
                self.assertTrue(self.attempt(code, folder), code)
            self.assertFalse(self.attempt('open(F + "/a.txt").read()', folder))
            self.assertEqual(sorted(p.name for p in Path(folder).rglob("*")), ["a.txt", "b.txt", "sub"])
            self.assertEqual((Path(folder) / "a.txt").read_text(), "same")
        self.assertFalse((HOME / "outside.txt").exists())

    def test_lookup_may_do_one_thing_more(self):
        """The online program reaches only the named hosts and writes only its own file."""
        how = 'files=["data/known.json"], hosts=["allowed.invalid"]'
        with project({"a.txt": "same"}) as folder:
            for code in ('open(F + "/a.txt", "w")', 'open("data/apps/new.json", "w")', 'open("data/scans/new.json", "w")', 'socket.getaddrinfo("other.invalid", 443)',
                         'import urllib.request; urllib.request.urlopen("https://other.invalid/")', 'import urllib.request; urllib.request.urlopen("http://allowed.invalid/")', 'subprocess.run(["true"])'):
                self.assertTrue(self.attempt(code, folder, how), code)
            self.assertFalse(self.attempt('socket.getaddrinfo("allowed.invalid", 443)', folder, how))


class Sorting(unittest.TestCase):
    def test_catalog(self):
        catalog = sorting.read_catalog("id | name | function | packages | en | de\n# note\nx | X | media | npm:x npm:x-* | Shows x | Zeigt x | license=MIT\ny | Y | data | npm:x-long* | y | y\n")
        owner = sorting.owners(catalog)
        self.assertEqual([owner(i) and owner(i)["id"] for i in ("npm:x", "npm:x-a", "npm:x-long-b", "npm:z")], ["x", "x", "y", None])
        self.assertEqual((catalog["items"][0]["use"]["de"], catalog["items"][0]["license"]), ("Zeigt x", "MIT"))
        for wrong in ("x | X | media", "id | name | function | packages | en\nx | X | media | npm:x\n"):
            self.assertRaises(sorting.CatalogError, sorting.read_catalog, wrong)

    def test_rules(self):
        for name, about, group in (("npm:video.js", "", "media"), ("npm:abc", "A tiny JSON parser", "data"), ("pypi:httpx", "", None), ("npm:abc", "", None), ("cargo:reqwest", "", "online")):
            self.assertEqual(sorting.by_rule({"id": name, "kind": "runtime", "about": about}), group, name)
        self.assertEqual(sorting.by_rule({"id": "npm:abc", "kind": "build"}), "build")

    def test_license_names(self):
        for text, want in {"The Apache Software License, Version 2.0": "Apache-2.0", "MIT License": "MIT", "mit": "MIT"}.items():
            self.assertEqual(formats.license_name(text), want)


class Licenses(unittest.TestCase):
    def test_groups(self):
        for text, group in {"MIT": "permissive", "MIT/Apache-2.0": "permissive", "MIT OR GPL-3.0": "permissive", "LGPL-2.1-or-later": "copyleft",
                            "(MIT OR Apache-2.0) AND GPL-2.0": "copyleft", "Apache-2.0 WITH LLVM-exception": "permissive", "MPL-2.0": "copyleft",
                            "Made up": "unclear", "": "unclear", "MIT AND Made up": "unclear"}.items():
            self.assertEqual(model.license_group(text, TAXONOMY), group, text)


class Pages(unittest.TestCase):
    def view(self):
        base = {"function": "data", "language": "rust", "license_group": "permissive", "url": "", "use": {"en": "x"}, "note": None, "systems": None,
                "versions": ["1.0"], "packages": [], "parts": [], "by_rule": False, "license": ["MIT"], "variants": None, "by_hand": False}
        app = {"id": "secret-app", "name": "Secret App", "summary": {"en": "s"}, "version": "1", "offline": True, "as_of": "2026-01-02", "complete": True, "indirect": [], "gaps": [], "parts": [],
               "components": [dict(base, id="a", name="<b>lib</b>", general_use={"en": "general"}, use={"en": "only in Secret App"}),
                              dict(base, id="p", name="Own thing", general_use={"en": "x"}, private=True)]}
        return app

    def html(self, app):
        text = model.load("src/locales/en.json")
        view = model.single_view(app)
        return render.page(view, TAXONOMY, {"en": text}, {}) + render.picture(view, TAXONOMY, text, "en", "function", "light")

    def test_names_are_escaped(self):
        self.assertNotIn("<b>lib", self.html(self.view()))

    def test_anonymous(self):
        page = self.html(model.anonymous(self.view(), 0))
        self.assertIsNone(re.search("secret|own thing", page, re.I))
        self.assertIn("App A", page)

    def test_anonymous_leaves_out_names_that_tell(self):
        app = self.view()
        one = app["components"][0]
        lib = lambda name, version="1.0": {"name": name, "version": version}
        app["components"] = [dict(one, id="t", name="Tools", packages=[lib("tool", "1.0+secret.3"), lib("secret-app-tool")], versions=["1.0+secret.3"], url="https://example.org/secretapp"),
                             dict(one, id="s", name="helper", private=True, packages=[lib("helper")]), dict(one, id="u", name="@secretapp/ui", packages=[lib("@secretapp/ui")])]
        app["indirect"] = [{"name": n, "version": "1.0", "license": "MIT", "via": ["helper", "tool"], "kind": "runtime", "ecosystem": "npm", "private": p} for n, p in (("deep", False), ("fork", True))]
        hidden = model.anonymous(app, 0)
        self.assertEqual([[p["name"] for p in c["packages"]] for c in hidden["components"]], [["tool"]])
        self.assertEqual([(p["name"], p["via"]) for p in hidden["indirect"]], [("deep", ["tool"])])
        self.assertIsNone(re.search("secret|helper|fork", json.dumps(hidden), re.I))

    def test_not_checked_is_not_yes(self):
        """Nobody looked: the page must not claim that the app goes online, nor that it does not."""
        page = self.html(dict(self.view(), offline=None))
        text = model.load("src/locales/en.json")
        self.assertTrue(text["not_checked"] in page and text["offline"] not in page)

    def test_build_tools_can_be_left_out(self):
        view = self.view()
        view["components"].append(dict(view["components"][0], id="tool", name="Toolbox", function="build", packages=[{"name": "toolbox", "version": "9"}]))
        view["indirect"] = [{"name": "both", "version": "1", "kind": "runtime", "via": ["lib", "toolbox"]}, {"name": "only", "version": "1", "kind": "build", "via": ["toolbox"]}]
        left = model.without(view, render.wanted({"tools": False, "theme": "pink", "title": "no", "what": True}))
        self.assertEqual([c["name"] for c in left["components"]], ["<b>lib</b>", "Own thing"])
        self.assertEqual([(p["name"], p["via"]) for p in left["indirect"]], [("both", ["lib"])])
        self.assertEqual(len(view["indirect"]), 2)
        self.assertEqual(render.wanted({"theme": "pink", "title": "no", "what": True}), render.SHOW)

    def test_picture_parts_can_be_left_out(self):
        """src/view/look.js looks for these parts and where they stand."""
        import re
        text = model.load("src/locales/en.json")
        picture = render.picture(model.single_view(self.view()), TAXONOMY, text, "en", "function", "light")
        self.assertEqual(re.findall(r'data-part="(\w+)" data-at="(\d+)"', picture), [("title", "48"), ("about", "72"), ("legend", "102"), ("rows", "120")])
        self.assertTrue('data-version="' in picture and 'data-date="' in picture and 'data-soft="#' in picture)
        self.assertEqual(set(text["look"]), set(model.load("src/locales/de.json")["look"]))
        used = set(re.findall(r"\btexts\.(\w+)", (model.HOME / "src/view/look.js").read_text(encoding="utf-8")))
        self.assertEqual(used - set(render.look_texts(text)), set())

    def test_picture_has_fixed_sizes(self):
        """macOS turns "100%" into 100 pixels when it makes a PNG."""
        picture = render.picture(model.single_view(self.view()), TAXONOMY, model.load("src/locales/en.json"), "en", "function", "dark")
        self.assertNotIn('%"', picture)

    def test_website_part_needs_no_exception(self):
        """The website forbids scripts, styles and handlers written into the page."""
        part = render.block(model.single_view(self.view()), TAXONOMY, model.load("src/locales/en.json"), "en", "dark", 3)
        self.assertIsNone(re.search(r"<script|<style|\sstyle=|\son\w+=", part))


if __name__ == "__main__":
    unittest.main()
