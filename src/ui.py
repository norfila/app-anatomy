"""The same tool with a small page to click on instead of commands. Start it with a double
click on "App Anatomy" (see README.md), or with:

    python3 app-anatomy.py ui [--no-browser]

It runs only on this computer: it listens on 127.0.0.1, and only to a page that knows the
secret part of its address. Before guard.py takes over, it does three things that are
refused afterwards: open that one port, open the browser, and start lookup.py, which waits
and goes online only when the user has agreed on the page. From then on this program, too,
can only read the apps."""
import contextlib
import io
import json
import os
import secrets
import socketserver
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, quote, unquote, urlsplit

import guard

HOME = Path(__file__).resolve().parent.parent
RUNNING = HOME / "out/ui.json"
PORT = 8791  # if it is taken, any free one
IDLE = 60 * 60  # seconds without a sign of the page, then it ends by itself
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml", ".json": "application/json", ".zip": "application/zip"}
FILES = {"": "src/view/ui/index.html", "ui.css": "src/view/ui/ui.css", "ui.js": "src/view/ui/ui.js", "look.js": "src/view/look.js", "page.css": "src/view/page.css", "app-anatomy.css": "src/view/app-anatomy.css"}
OWN_PAGE = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src data:; frame-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
# a made page holds names out of package files, so it gets no access to this program
MADE_PAGE = "sandbox allow-scripts allow-downloads allow-popups allow-popups-to-escape-sandbox"


class Problem(Exception):
    """key: a text in src/locales/ui/<language>.json"""
    def __init__(self, key, detail=""):
        super().__init__(key)
        self.key, self.detail = key, detail


# ---------------------------------------------------------------- what the page can ask for

class Work:
    """One thing at a time: all of it reads and writes the same few files."""

    def __init__(self, helper):
        self.helper, self.lock = helper, threading.RLock()
        import commands  # not at the top: it calls guard.install(), and main() has to do three things first
        import model
        import readers
        self.program, self.model, self.readers = commands, model, readers

    def run(self, command, /, **given):
        with contextlib.redirect_stdout(io.StringIO()):
            getattr(self.program, command)(SimpleNamespace(**given))

    def app(self, app_id):
        if app_id not in self.model.app_ids():
            raise Problem("unknown_app")
        return self.model.load(f"data/apps/{app_id}.json")

    def folder_of(self, app):
        return (HOME / app["repo"]).resolve()

    def state(self):
        taxonomy, catalog, apps = self.model.load("data/taxonomy.json"), self.model.load_catalog(), []
        for number, app_id in enumerate(self.model.app_ids()):
            app = self.model.load(f"data/apps/{app_id}.json")
            whole = self.model.load_app(app_id, taxonomy, catalog)
            inside = [c for c in whole["components"] if c["function"] != "build"]
            apps.append({
                "id": app_id, "name": app["name"], "summary": app.get("summary", {}), "offline": app.get("offline"),
                "version": whole["version"], "date": whole["as_of"], "count": len(inside),
                "unclear": sum(c["license_group"] == "unclear" for c in inside), "unsorted": sum(c["function"] == "unsorted" for c in inside),
                "gaps": len(whole["gaps"]), "tools": len(inside) < len(whole["components"]), "brought": bool(whole["indirect"]), "found": self.folder_of(app).is_dir(), "folder": str(self.folder_of(app)),
                "hidden_id": self.model.anonymous(whole, number)["id"]})
        settings = self.model.load("settings.json")
        return {"apps": apps, "languages": settings["languages"], "copyright": settings.get("copyright", "")}

    def texts(self):
        """Of this page, with those of src/view/look.js, which the made pages use as well."""
        result = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((HOME / "src/locales/ui").glob("*.json"))}
        for lang, text in result.items():
            text["look"] = self.program.render.look_texts(self.model.load(f"src/locales/{lang}.json"))
        return result

    def add(self, path):
        repo = Path(path).resolve()
        if not repo.is_dir():
            raise Problem("no_folder", str(repo))
        there = {self.folder_of(self.model.load(f"data/apps/{i}.json")): i for i in self.model.app_ids()}
        if repo in there:
            return self.update(there[repo])
        base = self.model.slug(repo.name) or "app"
        app_id, number = base, 2
        while (HOME / f"data/apps/{app_id}.json").exists():
            app_id, number = f"{base}-{number}", number + 1
        try:
            self.run("add", repo=str(repo), id=app_id, name=None)
        except self.readers.ReadError:
            raise Problem("nothing_found", repo.name) from None
        kept = HOME / f"data/apps/removed/{app_id}.json"
        if kept.exists():  # it was here before: its own details come back
            before = self.model.load(f"data/apps/removed/{app_id}.json")
            if self.folder_of(before) == repo:
                self.program.save(f"data/apps/{app_id}.json", before)
                self.run("scan", apps=[app_id])
        return {"id": app_id}

    def update(self, app_id):
        app = self.app(app_id)
        if not self.folder_of(app).is_dir():
            raise Problem("no_folder", str(self.folder_of(app)))
        old = self.model.load(f"data/scans/{app_id}.json")
        self.run("scan", apps=[app_id])
        return {"id": app_id, "changes": len(self.program.changes(old, self.model.load(f"data/scans/{app_id}.json")))}

    def edit(self, app_id, name, summary, offline):
        app = self.app(app_id)
        name = name.strip()
        if not name:
            raise Problem("no_name")
        app.update(name=name, summary={**app.get("summary", {}), **{k: str(v).strip() for k, v in summary.items()}}, offline=offline if offline in (True, False) else None)
        self.program.save(f"data/apps/{app_id}.json", app)
        return {"id": app_id}

    def remove(self, app_id):
        """Only from this list. What was entered by hand is kept in data/apps/removed/."""
        self.program.save(f"data/apps/removed/{app_id}.json", self.app(app_id))
        for path in (HOME / f"data/apps/{app_id}.json", HOME / f"data/scans/{app_id}.json"):
            if path.exists():
                os.remove(path)
        if not self.model.app_ids():
            for kind in ("apps", "anonymous"):
                self.program.clear(HOME / "out" / kind)
        return {"id": app_id}

    def lookup(self, app_id, send):
        self.app(app_id)
        try:
            self.helper.stdin.write(json.dumps({"apps": [app_id], "send": send is True}) + "\n")
            self.helper.stdin.flush()
            answer = json.loads(self.helper.stdout.readline())
        except (OSError, ValueError):
            raise Problem("no_helper") from None
        if "error" in answer:
            raise Problem("failed", answer["error"])
        return answer

    # ------------------------------------------------------------ finding a folder

    def looks_like_project(self, folder):
        try:
            entries = list(os.scandir(folder))
        except OSError:
            return False
        files = {e.name for e in entries if e.is_file()}
        return any(e.name == ".git" for e in entries) or any(r.is_root(files) for r in self.readers.modules())

    def inside(self, folder):
        try:
            found = [Path(e.path) for e in os.scandir(folder) if e.is_dir() and not e.name.startswith((".", "$"))]
        except OSError:
            raise Problem("not_readable", str(folder)) from None
        # looking into the folders right in the home folder would make macOS ask for permission for each
        look = Path(folder) != Path.home()
        return [{"name": p.name, "path": str(p), "project": look and self.looks_like_project(p)} for p in sorted(found, key=lambda p: p.name.lower())]

    def folders(self, path):
        folder = Path(path).expanduser().resolve() if path else None
        known = {str(self.folder_of(self.model.load(f"data/apps/{i}.json"))) for i in self.model.app_ids()}
        near = []
        if folder is None:
            places = {HOME.parent} | {Path(k).parent for k in known}
            for place in sorted(p for p in places if p.is_dir()):
                near += [f for f in self.inside(place) if f["project"] and f["path"] != str(HOME) and f["path"] not in known]
            folder = HOME.parent
        if not folder.is_dir():
            raise Problem("no_folder", str(folder))
        drives = [f"{c}:\\" for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if os.path.exists(f"{c}:\\")] if os.name == "nt" else []
        return {"path": str(folder), "parent": str(folder.parent) if folder.parent != folder else "", "home": str(Path.home()), "drives": drives,
                "folders": self.inside(folder), "near": near, "known": sorted(known)}

    # ------------------------------------------------------------ the made pages

    def fresh(self, kind):
        """Makes the pages again if anything they are made of is newer, also if an AI or a person changed it."""
        if not self.model.app_ids():
            raise Problem("no_apps")
        page = HOME / "out" / kind / "index.html"
        sources = [HOME / "settings.json"]
        for folder in ("data", "data/apps", "data/scans", "src", "src/locales", "src/view"):
            sources += [HOME / folder, *(HOME / folder).glob("*")]
        if not page.exists() or max(p.stat().st_mtime_ns for p in sources) >= page.stat().st_mtime_ns:
            self.run("build", anonymous=kind == "anonymous")

    def page(self, kind, path):
        if kind not in ("apps", "anonymous"):
            raise Problem("not_there")
        self.fresh(kind)
        top = (HOME / "out" / kind).resolve()
        file = (top / path).resolve()
        if not file.is_relative_to(top) or not file.is_file() or file.suffix not in TYPES:
            raise Problem("not_there")
        return file.read_bytes(), file.suffix

    def chosen(self, kind, app_id, show, all_pages=False):
        """{path: page} with only what the person wants to show; nothing of it is written to out/."""
        if kind not in ("apps", "anonymous"):
            raise Problem("not_there")
        try:
            show = self.program.render.wanted(json.loads(show)) if show else None
        except (ValueError, AttributeError):
            raise Problem("not_there") from None
        files = self.program.content(kind == "anonymous", show, None if all_pages else app_id)[2]
        pages = {path: text.encode() for path, text in files.items() if path.endswith("index.html")}
        if not pages:
            raise Problem("unknown_app")
        return pages

    def preview(self, kind, app_id, show):
        return next(iter(self.chosen(kind, app_id, show).values())), ".html"

    def download(self, kind, app_id, show):
        """(file name, content): one page, or all of them with the overview as a zip file."""
        if app_id:
            return f"{app_id}.html", self.preview(kind, app_id, show)[0]
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
            for path, page in sorted(self.chosen(kind, "", show, all_pages=True).items(), key=lambda p: ("/" in p[0], p[0])):
                archive.writestr("app-anatomy/" + path, page)
        return "app-anatomy.zip", packed.getvalue()


ORDERS = {"add": ("path",), "update": ("app_id",), "edit": ("app_id", "name", "summary", "offline"), "remove": ("app_id",), "lookup": ("app_id", "send")}


# ---------------------------------------------------------------- server

class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"  # on Windows it would let two programs share the port
    seen = time.monotonic()

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)  # without asking the network for this computer's name
        self.server_name, self.server_port = self.server_address[:2]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def answer(self, status, content, kind, policy=OWN_PAGE, **more):
        self.send_response(status)
        text = kind in (".html", ".css", ".js", ".json", ".svg")
        for name, value in {"Content-Type": TYPES[kind] + ("; charset=utf-8" if text else ""), "Content-Length": len(content), "Cache-Control": "no-store",
                            "Content-Security-Policy": policy, "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff", **more}.items():
            self.send_header(name, str(value))
        self.end_headers()
        with contextlib.suppress(OSError):  # the page was closed
            self.wfile.write(content)

    def json(self, data, status=200):
        self.answer(status, json.dumps(data, ensure_ascii=False).encode(), ".json")

    def rest(self):
        """The address after the secret part, or None if this is not our page."""
        path = unquote(urlsplit(self.path).path)
        start = f"/{self.server.token}/"
        if self.headers.get("Host") != self.server.host or not secrets.compare_digest(path[:len(start)].encode(), start.encode()):
            return None
        self.server.seen = time.monotonic()
        return path[len(start):]

    def attempt(self, action, page=False):
        try:
            with self.server.work.lock:
                return action()
        except Problem as error:
            problem = {"error": error.key, "detail": error.detail}
        except Exception as error:
            problem = {"error": "failed", "detail": str(error) or type(error).__name__}
        if page:  # opened in a tab of its own
            self.answer(404 if problem["error"] == "not_there" else 500, f'<!doctype html><meta charset="utf-8"><title>App Anatomy</title><p>{html_text(problem["detail"] or problem["error"])}</p>'.encode(), ".html")
        else:
            self.json(problem, 400)
        return None

    def do_GET(self):
        rest, asked = self.rest(), parse_qs(urlsplit(self.path).query)
        work, first = self.server.work, lambda key: asked.get(key, [""])[0]
        if rest is None:
            return self.answer(404, b"", ".html")
        if rest in FILES:
            return self.answer(200, (HOME / FILES[rest]).read_bytes(), Path(FILES[rest]).suffix)
        if rest == "ping":
            return self.json({})
        if rest in ("texts", "state", "folders"):
            result = self.attempt({"texts": work.texts, "state": work.state, "folders": lambda: work.folders(first("path"))}[rest])
            return result is None or self.json(result)
        if rest.startswith("pages/"):
            _, kind, path = (rest + "/").split("/", 2)
            result = self.attempt(lambda: work.page(kind, path.rstrip("/") or "index.html"), page=True)
            return result is None or self.answer(200, *result, policy=MADE_PAGE)
        if rest == "preview":
            result = self.attempt(lambda: work.preview(first("kind"), first("app"), first("show")), page=True)
            return result is None or self.answer(200, *result, policy=MADE_PAGE)
        if rest == "download":
            result = self.attempt(lambda: work.download(first("kind"), first("app"), first("show")), page=True)
            return result is None or self.answer(200, result[1], Path(result[0]).suffix, policy=MADE_PAGE,
                                                 **{"Content-Disposition": f"attachment; filename*=UTF-8''{quote(result[0])}"})
        self.answer(404, b"", ".html")

    def do_POST(self):
        rest = self.rest()
        size = int(self.headers.get("Content-Length") or 0)
        if rest is None or self.headers.get("Origin") != f"http://{self.server.host}" or size > 100_000:
            return self.answer(403, b"", ".html")
        given = json.loads(self.rfile.read(size) or b"{}")
        if rest == "quit":
            self.json({})
            return threading.Thread(target=self.server.shutdown).start()
        if rest not in ORDERS or not isinstance(given, dict) or set(given) != set(ORDERS[rest]):
            return self.answer(404, b"", ".html")
        result = self.attempt(lambda: getattr(self.server.work, rest)(**given))
        self.server.seen = time.monotonic()
        return result is None or self.json(result)


def html_text(text):
    return text.replace("&", "&amp;").replace("<", "&lt;")


def already_running():
    """The address of an App Anatomy that is still open, so that a second double click shows it again."""
    try:
        there = json.loads(RUNNING.read_text(encoding="utf-8"))
        address = f'http://127.0.0.1:{int(there["port"])}/{there["token"]}/'
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(address + "ping", timeout=2) as answer:
            return address if answer.status == 200 else None
    except (OSError, ValueError, KeyError):
        return None


def main():
    if sys.stdout is None or sys.stderr is None:  # started without a window on Windows
        sys.stdout = sys.stderr = open(os.devnull, "w")
    show = "--no-browser" not in sys.argv
    address = already_running()
    if address:
        print(address, flush=True)
        if show:
            webbrowser.open(address)
        return
    try:
        server = Server(("127.0.0.1", PORT), Handler)
    except OSError:
        server = Server(("127.0.0.1", 0), Handler)
    server.token, server.host = secrets.token_urlsafe(24), f"127.0.0.1:{server.server_port}"
    hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    helper = subprocess.Popen([sys.executable, "-B", str(HOME / "app-anatomy.py"), "lookup", "--serve"], cwd=HOME, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, text=True, encoding="utf-8", **hidden)
    address = f"http://{server.host}/{server.token}/"
    print(address, flush=True)
    if show:
        webbrowser.open(address)
    guard.install()  # from here on nothing outside data/apps/, data/scans/ and out/ can be changed
    try:
        server.work = Work(helper)
        RUNNING.parent.mkdir(exist_ok=True)
        if RUNNING.exists():
            os.remove(RUNNING)
        with os.fdopen(os.open(RUNNING, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
            json.dump({"port": server.server_port, "token": server.token}, file)

        def watch():
            while time.monotonic() - server.seen < IDLE:
                time.sleep(30)
            server.shutdown()
        threading.Thread(target=watch, daemon=True).start()
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        helper.stdin.close()  # it ends by itself then
        if RUNNING.exists() and server.token in RUNNING.read_text(encoding="utf-8"):
            os.remove(RUNNING)
