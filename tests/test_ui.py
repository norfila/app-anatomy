"""The page to click on: started as a copy in a temporary folder, with a made-up app. Nothing goes online."""
import base64
import gzip
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from io import BytesIO
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.top = Path(cls.folder.name).resolve()
        cls.home = cls.top / "app-anatomy"
        shutil.copytree(HOME, cls.home, ignore=shutil.ignore_patterns(".git", ".local", "out", "apps", "scans", "known.json", "*.app", "__pycache__"))
        (cls.home / "data/apps").mkdir()
        for name, files in {"my-app": {"package.json": '{"version": "1.4.0", "dependencies": {"react": "19.0.0", "zzz-unknown": "1.0.0"}}', "main.js": "1"}, "empty": {"a.txt": ""}}.items():
            (cls.top / name).mkdir()
            for file, text in files.items():
                (cls.top / name / file).write_text(text)
        cls.before = cls.content()
        cls.program = subprocess.Popen([sys.executable, "-B", "app-anatomy.py", "ui", "--no-browser"], cwd=cls.home, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        cls.address = cls.program.stdout.readline().strip()
        cls.origin = "/".join(cls.address.split("/")[:3])

    @classmethod
    def content(cls):
        return {p.name: p.read_text() for n in ("my-app", "empty") for p in (cls.top / n).rglob("*")}

    @classmethod
    def tearDownClass(cls):
        cls.program.terminate()
        cls.program.wait(10)
        cls.program.stdout.close()
        cls.folder.cleanup()

    def ask(self, path, body=None, **headers):
        request = urllib.request.Request(self.address + path if not path.startswith("http") else path, headers={"Origin": self.origin, **headers} if body is not None else headers,
                                         data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=30) as answer:
                self.headers, data = answer.headers, answer.read()
                return answer.status, json.loads(data) if "json" in answer.headers["Content-Type"] else data
        except urllib.error.HTTPError as error:
            with error:
                data = error.read()
                return error.code, json.loads(data) if error.code == 400 else data

    def test_from_adding_to_removing(self):
        near = self.ask("folders")[1]["near"]
        self.assertEqual([f["name"] for f in near], ["my-app"])
        self.assertEqual(self.ask("add", {"path": str(self.top / "empty")})[1]["error"], "nothing_found")
        self.assertEqual(self.ask("add", {"path": str(self.top / "nowhere")})[1]["error"], "no_folder")
        self.assertEqual(self.ask("add", {"path": near[0]["path"]}), (200, {"id": "my-app"}))
        app, = self.ask("state")[1]["apps"]
        self.assertEqual((app["name"], app["version"], app["count"], app["unsorted"], app["offline"]), ("My App", "1.4.0", 2, 1, None))
        self.assertEqual(self.ask("edit", {"app_id": "my-app", "name": " ", "summary": {}, "offline": None})[1]["error"], "no_name")
        self.ask("edit", {"app_id": "my-app", "name": "Übersicht <b>", "summary": {"en": "Short"}, "offline": True})
        page = self.ask("pages/apps/my-app/index.html")[1].decode()  # made again by itself, since the name changed
        self.assertTrue("Übersicht &lt;b&gt;" in page and "Übersicht <b>" not in page)
        self.assertTrue(self.headers["Content-Security-Policy"].startswith("sandbox"))
        self.assertNotIn("allow-same-origin", self.headers["Content-Security-Policy"])
        hidden = self.ask(f"download?kind=anonymous&app={app['hidden_id']}")[1].decode()
        self.assertTrue("App A" in hidden and "bersicht" not in hidden.replace("Übersicht über", ""))
        self.assertIn("attachment", self.headers["Content-Disposition"])
        owner = self.ask("state")[1]["copyright"]
        self.assertTrue(owner and owner not in hidden, "it would tell whose app it is")
        self.assertRegex(page, r"<footer[^>]*>© \d{4} " + owner + "</footer>")
        self.assertIn("App A", self.ask(f"pages/anonymous/{app['hidden_id']}/images/en-function-dark.svg")[1].decode())
        self.assertEqual(self.ask("look.js")[0], 200)
        self.assertIn("preview", self.ask("texts")[1]["de"]["look"])
        self.assertEqual(self.ask("preview?kind=apps&app=nothing")[0], 500)
        little = {k: False for k in ("title", "summary", "version", "date", "legend", "tools", "brought")}
        chosen = {**little, "copyright": True, "owner": "<i>Me", "grouping": "license", "theme": "dark"}
        asked = "kind=apps&app=my-app&show=" + urllib.parse.quote(json.dumps(chosen))
        trimmed = self.ask("preview?" + asked)[1].decode()
        self.assertTrue(self.headers["Content-Security-Policy"].startswith("sandbox"))
        self.assertEqual(self.ask("download?" + asked)[1].decode(), trimmed, "the preview is what is saved")
        inside = gzip.decompress(base64.b64decode(re.search(r'id="as-images"[^>]*>([^<]+)<', trimmed)[1])).decode()
        for gone in (r"1\.4\.0", r"As of \d", r"Stand \d", "Short", 'class="as-legend"'):
            self.assertRegex(page, gone)
            self.assertNotRegex(trimmed + inside, gone, "what is not wanted is not in the file either")
        self.assertRegex(trimmed, r"<footer[^>]*>© \d{4} &lt;i&gt;Me</footer>")
        self.assertIn('data-theme="dark"', trimmed)
        self.assertEqual(self.ask("pages/apps/my-app/index.html")[1].decode(), page, "the page itself stays as it is")
        packed = zipfile.ZipFile(BytesIO(self.ask("download?kind=apps&app=")[1]))
        self.assertEqual(packed.namelist(), ["app-anatomy/index.html", "app-anatomy/my-app/index.html"])
        self.assertEqual(self.ask("update", {"app_id": "my-app"})[1]["changes"], 0)
        self.assertEqual(sorted(self.ask("lookup", {"app_id": "my-app", "send": False})[1]["names"]), ["npm:react@19.0.0", "npm:zzz-unknown@1.0.0"])
        self.ask("remove", {"app_id": "my-app"})
        self.assertEqual(self.ask("state")[1]["apps"], [])
        self.ask("add", {"path": near[0]["path"]})
        self.assertEqual(self.ask("state")[1]["apps"][0]["name"], "Übersicht <b>", "own details come back")
        self.assertEqual(self.content(), self.before, "the apps are only read")

    def test_only_its_own_page_gets_in(self):
        port = self.origin.rpartition(":")[2]
        self.assertEqual(self.ask(f"{self.origin}/wrong/state")[0], 404)
        self.assertEqual(self.ask("state", Host="evil.invalid")[0], 404)
        self.assertEqual(self.ask("quit", {}, Origin="null")[0], 403, "a made page may not give orders")
        self.assertEqual(self.ask("quit", {}, Origin=f"http://localhost:{port}")[0], 403)
        for path in ("pages/apps/../../data/apps/my-app.json", "pages/apps/%2e%2e/%2e%2e/settings.json", "pages/embed/x", "pages/apps//etc/passwd"):
            self.assertIn(self.ask(path)[0], (404, 500), path)
        self.assertEqual(self.ask("run", {"name": "build"})[0], 404)

    def test_second_start_shows_the_first(self):
        again = subprocess.run([sys.executable, "-B", "app-anatomy.py", "ui", "--no-browser"], cwd=self.home, capture_output=True, text=True, timeout=20)
        self.assertEqual(again.stdout.strip(), self.address)


class Texts(unittest.TestCase):
    def test_same_in_every_language(self):
        texts = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (HOME / "src/locales/ui").glob("*.json")}
        flat = lambda t: {k: set(re.findall(r"\{\w+\}", v)) for k, v in {**t, **{f"errors.{k}": v for k, v in t["errors"].items()}}.items() if isinstance(v, str)}
        self.assertEqual(set(texts), set(json.loads((HOME / "settings.json").read_text())["languages"]))
        self.assertEqual(flat(texts["en"]), flat(texts["de"]))
        used = set(re.findall(r'data-(?:text|label)="(\w+)"', (HOME / "src/view/ui/index.html").read_text())) | set(re.findall(r'say\("(\w+)"', (HOME / "src/view/ui/ui.js").read_text()))
        self.assertEqual(used - set(texts["en"]), set())
        errors = set(re.findall(r'Problem\("(\w+)"', (HOME / "src/ui.py").read_text())) - {"not_there"}
        self.assertEqual(errors - set(texts["en"]["errors"]), set())


if __name__ == "__main__":
    unittest.main()
