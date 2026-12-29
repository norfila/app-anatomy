"""Saving a page or picture with a command, tried in a copy of this folder with a made-up app."""
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "src"))
import drawing  # noqa: E402
import render  # noqa: E402


def pixels(data):
    """(width, height, function that gives the color at x, y) of a PNG made by drawing.py"""
    wide, high = struct.unpack(">II", data[16:24])
    at = data.index(b"IDAT")
    rows = zlib.decompress(data[at + 4:at + 4 + struct.unpack(">I", data[at - 4:at])[0]])
    return wide, high, lambda x, y: tuple(rows[y * (3 * wide + 1) + 1 + 3 * x:][:3])


class Drawing(unittest.TestCase):
    def draw(self, inside, high=100):
        return pixels(drawing.png(f'<svg xmlns="http://www.w3.org/2000/svg" width="200" height="{high}"><rect width="200" height="{high}" fill="#ffffff"/><g>{inside}</g></svg>')[0])

    def test_shapes(self):
        wide, high, at = self.draw('<path transform="translate(10 10) scale(4)" fill="#ff0000" fill-rule="evenodd" d="M5 0A5 5 0 1 1 5 10A5 5 0 1 1 5 0ZM5 2.4A2.6 2.6 0 1 0 5 7.6A2.6 2.6 0 1 0 5 2.4Z"/>'
                                   '<path d="M80 50H180" stroke="#0000ff"/><rect x="100.5" y="10.5" width="40" height="29" rx="4" fill="none" stroke="#00ff00"/>')
        self.assertEqual((wide, high), (400, 200))
        self.assertEqual([at(*p) for p in ((60, 60), (25, 60), (60, 25), (22, 22))], [(255, 255, 255), (255, 0, 0), (255, 0, 0), (255, 255, 255)])  # a ring
        self.assertEqual([at(200, y) for y in (98, 99, 100, 101)], [(255, 255, 255), (0, 0, 255), (0, 0, 255), (255, 255, 255)])
        self.assertEqual([at(*p) for p in ((240, 20), (240, 21), (240, 22), (240, 50), (200, 20))], [(0, 255, 0), (0, 255, 0), (255, 255, 255), (255, 255, 255), (255, 255, 255)])

    def test_text(self):
        def dark(words, weight=400):
            wide, high, at = self.draw(f'<text x="10" y="50" font-size="20" font-weight="{weight}" fill="#000000">{words}</text>')
            return sum(at(x, y)[0] < 128 for x in range(wide) for y in range(high))
        self.assertGreater(dark("l"), 50)
        self.assertGreater(dark("ll", 600), dark("ll"))
        self.assertGreater(dark("Ä"), dark("A"))
        self.assertEqual(dark(" "), 0)
        self.assertGreater(dark("©×…"), 100)

    def test_nearly_level_edges(self):
        """Rounding can make both ends of an edge the same height."""
        cover = drawing.coverage([[(0, 0), (10, 1e-17), (10, 5), (0, 5)], [(0, -1000), (1, -1000 + 1e-13), (1, -999), (0, -999)]])
        self.assertAlmostEqual(sum(map(sum, cover[3])), 51)

    def test_too_high(self):
        with self.assertRaises(drawing.DataError):
            self.draw("", 16001)


class Saving(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp())
        cls.home = cls.folder / "app-anatomy"
        shutil.copytree(HOME, cls.home, ignore=shutil.ignore_patterns(".git", ".local", "out", "apps", "scans", "known.json", "*.app", "__pycache__"))
        (cls.home / "data/apps").mkdir()
        app = cls.folder / "my-app"
        app.mkdir()
        (app / "package.json").write_text(json.dumps({"name": "my-app", "version": "1.2.3", "dependencies": {"react": "19.0.0"}, "devDependencies": {"vite": "7.0.0"}}))
        cls.run_("add", str(app))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder)

    @classmethod
    def run_(cls, *words):
        return subprocess.run([sys.executable, "-B", "app-anatomy.py", *words], cwd=cls.home, capture_output=True, text=True, encoding="utf-8")

    def saved(self, name, *words):
        run = self.run_("save", *words)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn(name, run.stdout)
        return (self.home / "out/saved" / name).read_bytes(), run.stdout

    def test_page(self):
        page = self.saved("my-app.html", "my-app", "--as", "html")[0].decode()
        self.assertTrue("Version 1.2.3" in page and "© 20" in page and ">Vite<" in page and 'data-theme="auto"' in page)
        page, told = self.saved("my-app.html", "my-app", "--as", "html", "--without", "version", "tools", "copyright", "--theme", "dark", "--group", "license")
        page = page.decode()
        self.assertFalse("1.2.3" in page or "<footer" in page or ">Vite<" in page)
        self.assertTrue('data-theme="dark"' in page and '&quot;start&quot;: &quot;license&quot;' in page)
        self.assertIn("Left out: version, tools, copyright", told)
        self.assertIn("Not there to show: summary", told)

    def test_all_apps(self):
        self.saved("app-anatomy.zip", "--as", "html")
        with zipfile.ZipFile(self.home / "out/saved/app-anatomy.zip") as file:
            self.assertEqual(file.namelist(), ["app-anatomy/index.html", "app-anatomy/my-app/index.html"])
        self.saved("overview-en-function-light.png", "--as", "png")

    def test_picture(self):
        svg = self.saved("my-app-en-function-light.svg", "my-app", "--as", "svg")[0].decode()
        self.assertTrue("Version 1.2.3" in svg and "© 20" in svg and "Vite" not in svg)
        svg = self.saved("my-app-de-language-dark.svg", "my-app", "--as", "svg", "--lang", "de", "--group", "language", "--theme", "dark", "--with", "tools", "--without", "title", "version", "date", "legend", "--owner", "Me & Co")[0].decode()
        self.assertTrue("Vite" in svg and "Me &amp; Co" in svg)
        self.assertFalse("1.2.3" in svg or "Was in" in svg.split(">", 1)[1])
        data = self.saved("my-app-en-function-light.png", "my-app", "--as", "png")[0]
        self.assertEqual(struct.unpack(">I", data[16:20])[0], 2000)

    def test_anonymous(self):
        page, told = self.saved("app-a.html", "my-app", "--as", "html", "--anonymous")
        self.assertFalse(b"My App" in page or b"my-app" in page or b"<footer" in page)
        self.assertNotIn("Careful", told)
        svg, told = self.saved("app-a-en-function-light.svg", "my-app", "--as", "svg", "--anonymous", "--with", "copyright")
        self.assertIn("App A", svg.decode())
        self.assertIn("Careful", told)

    def test_what_makes_no_sense(self):
        for words, says in ((("my-app", "--as", "png", "--with", "brought"), 'no "brought"'), (("my-app", "--as", "png", "--theme", "auto"), "either light or dark"),
                            (("my-app", "--as", "html", "--lang", "de"), "only for a picture"), (("other", "--as", "png"), "other"),
                            (("my-app", "--as", "png", "--with", "date", "--without", "date"), "--with and in --without")):
            run = self.run_("save", *words)
            self.assertEqual(run.returncode, 2, words)
            self.assertIn(says, run.stderr)

    def test_help_explains_every_field(self):
        told = self.run_("save", "--help").stdout
        for field, value in render.SHOW.items():
            if isinstance(value, bool):
                self.assertIn(f"\n  {field} ", told)


if __name__ == "__main__":
    unittest.main()
