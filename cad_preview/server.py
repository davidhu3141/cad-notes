"""Loopback-only model replay and Markdown showcase, managed by any Agent."""

import argparse
from contextlib import contextmanager
import hashlib
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time
from urllib.error import URLError
from urllib.request import Request, urlopen
from urllib.parse import unquote, quote

from .recorder import atomic_write, encode
from .showcase import Showcase, find_showcase, markdown_parser

WEB = Path(__file__).parent / "web"
DEFAULT_IDLE_SECONDS = 30 * 60
SHUTDOWN_GRACE_SECONDS = 3
_children = {}  # Retain and reap children when start/stop are used in one process.


def project_paths(project):
    project = Path(project).resolve()
    return project, project / ".cad-preview"


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def request_service(state, route="status", *, stop=False):
    if not state:
        return None
    # State is local metadata, but do not send its control token off this machine.
    port = state.get("port")
    if type(port) is not int or not 1 <= port <= 65535:
        return None
    url = f"http://127.0.0.1:{port}/api/{route}"
    request = Request(url, data=b"{}" if stop else None,
                      headers={"X-Preview-Token": state.get("token", "")} if stop else {})
    try:
        with urlopen(request, timeout=1) as response:
            value = json.load(response)
        if value.get("instance") == state.get("instance"):
            return value
    except (OSError, ValueError, URLError):
        pass
    return None


@contextmanager
def startup_lock(directory):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "start.lock"
    deadline = time.monotonic() + 15
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            break
        except FileExistsError:
            try:
                if time.time() - path.stat().st_mtime > 30:
                    path.unlink(missing_ok=True)
                    continue
            except FileNotFoundError:
                continue
            if time.monotonic() > deadline:
                raise RuntimeError("Another preview startup is still in progress")
            time.sleep(0.1)
    try:
        yield
    finally:
        path.unlink(missing_ok=True)


def start(project, *, idle_seconds=DEFAULT_IDLE_SECONDS):
    project, directory = project_paths(project)
    if not (directory / "replay.json").is_file():
        if not (project / "showcase").is_dir():
            raise FileNotFoundError("Build replay.json, or start the repo directory to browse showcase")
        markdown_parser()  # Fail with an actionable install command before launching a child.
    with startup_lock(directory):
        state = read_json(directory / "server.json")
        status = request_service(state)
        if status and status["state"] == "running":
            # Opening an existing preview counts as activity; polling does not.
            with urlopen(Request(state["url"] + "api/activity", data=b"{}"), timeout=1):
                pass
            return state
        if status:
            # Let a previously requested graceful shutdown finish before starting.
            for _ in range(50):
                if request_service(state) is None:
                    break
                time.sleep(0.1)
            else:
                raise RuntimeError("The previous preview is still stopping")
        instance = secrets.token_hex(16)
        command = [sys.executable, "-m", "cad_preview", "serve", str(project),
                   "--idle-seconds", str(idle_seconds), "--instance", instance]
        options = {"cwd": str(Path(__file__).resolve().parents[1]),
                   "stdin": subprocess.DEVNULL}
        if os.name == "nt":
            options["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            options["start_new_session"] = True
        with (directory / "server.log").open("ab") as log:
            process = subprocess.Popen(command, stdout=log, stderr=log, **options)
        _children[process.pid] = process
        for _ in range(100):
            state = read_json(directory / "server.json")
            if state and state.get("instance") == instance and request_service(state):
                return state
            if process.poll() is not None:
                _children.pop(process.pid, None)
                raise RuntimeError(f"Preview failed to start; see {directory / 'server.log'}")
            time.sleep(0.1)
        process.terminate()  # Only our own newly launched child, never an arbitrary PID.
        process.wait(timeout=2)
        _children.pop(process.pid, None)
        raise RuntimeError("Preview startup timed out")


def stop(project):
    _, directory = project_paths(project)
    state = read_json(directory / "server.json")
    def reap():
        child = _children.pop((state or {}).get("pid"), None)
        if child is not None:
            child.wait(timeout=2)
    if request_service(state) is None:
        reap()
        return False
    if request_service(state, "stop", stop=True) is None:
        raise RuntimeError("The preview did not accept the stop request")
    for _ in range(70):
        if request_service(state) is None:
            reap()
            return True
        time.sleep(0.1)
    raise RuntimeError("The preview has not stopped yet")


class PreviewServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, project, port, idle_seconds, instance):
        self.project, self.directory = project_paths(project)
        repo = find_showcase(self.project)
        self.showcase = Showcase(repo) if repo else None
        self.mode = "replay" if (self.directory / "replay.json").is_file() else "showcase"
        self.instance = instance
        self.token = secrets.token_urlsafe(32)
        self.project_id = hashlib.sha256(os.path.normcase(str(self.project)).encode()).hexdigest()
        self.idle_seconds = idle_seconds
        self.last_activity = time.monotonic()
        self.active_transfers = 0
        self.closing_at = None
        self.mutex = threading.Lock()
        self.document_key = None
        self.document_bytes = None
        self.revision = None
        self.shared_recordings = {}
        super().__init__(("127.0.0.1", port), Handler)

    def document(self):
        with self.mutex:
            path = self.directory / "replay.json"
            stat = path.stat()
            key = (stat.st_mtime_ns, stat.st_size)
            if key != self.document_key:
                data = path.read_bytes()
                payload = json.loads(data)
                if payload.get("schema") != 1 or not payload.get("steps"):
                    raise ValueError("Invalid replay data")
                self.document_bytes = data
                self.revision = payload["revision"]
                self.document_key = key
            return self.document_bytes

    def status(self):
        if self.mode == "replay":
            self.document()
        elif self.showcase:
            self.revision = hashlib.sha256(encode([
                (path.name, path.stat().st_mtime_ns, path.stat().st_size)
                for path in self.showcase.paths()
            ]).encode()).hexdigest()
        else:
            raise FileNotFoundError("No replay or showcase data")
        return {"instance": self.instance, "project": self.project_id,
                "revision": self.revision, "mode": self.mode,
                "state": "stopping" if self.closing_at is not None else "running"}

    def shared_recording(self, slug):
        if not self.showcase:
            raise FileNotFoundError("No showcase")
        path = self.showcase.replay_path(slug)
        with self.mutex:
            stat = path.stat()
            key = (stat.st_mtime_ns, stat.st_size)
            cached = self.shared_recordings.get(path)
            if cached is None or cached[0] != key:
                data = path.read_bytes()
                payload = json.loads(data)
                if payload.get("schema") != 1 or not payload.get("steps"):
                    raise ValueError("Invalid recorded steps")
                cached = (key, data, payload["revision"])
                self.shared_recordings[path] = cached
            return cached[1], cached[2]

    def activity(self):
        with self.mutex:
            self.last_activity = time.monotonic()

    def begin_stop(self):
        with self.mutex:
            if self.closing_at is None:
                self.closing_at = time.monotonic() + SHUTDOWN_GRACE_SECONDS

    def watch_idle(self):
        while True:
            time.sleep(0.2)
            with self.mutex:
                now = time.monotonic()
                if (self.idle_seconds > 0 and self.closing_at is None and not self.active_transfers
                        and now - self.last_activity >= self.idle_seconds):
                    self.closing_at = now + SHUTDOWN_GRACE_SECONDS
                finished = self.closing_at is not None and now >= self.closing_at
            if finished:
                self.shutdown()
                return


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        pass  # Avoid a constantly growing log from background polling.

    def reply(self, data, status=200, mime="application/json; charset=utf-8", *,
              cache_control="no-store", headers=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache_control)
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def valid_host(self):
        port = self.server.server_port
        return self.headers.get("Host", "").lower() in {
            f"127.0.0.1:{port}", f"localhost:{port}",
        }

    def serve_showcase(self, route):
        showcase = self.server.showcase
        if not showcase or not (route.startswith("/showcase/") or route == "/showcase"
                                or (route == "/" and self.server.mode == "showcase")):
            return False
        try:
            self.server.activity()
            if route in {"/", "/showcase", "/showcase/"}:
                self.reply(showcase.index(), mime="text/html; charset=utf-8")
            elif route.startswith("/showcase/assets/"):
                path = showcase.asset(unquote(route.removeprefix("/showcase/assets/")))
                mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
                self.reply(path.read_bytes(), mime=mime,
                           cache_control="private, max-age=31536000, immutable" if "?v=" in self.path else "private, max-age=60")
            elif route.startswith("/showcase/files/"):
                path = showcase.download(unquote(route.removeprefix("/showcase/files/")))
                self.reply(path.read_bytes(), mime="application/octet-stream", headers={
                    "Content-Disposition": "attachment; filename*=UTF-8''" + quote(path.name),
                })
            else:
                slug = unquote(route.removeprefix("/showcase/").rstrip("/")).removesuffix(".md")
                self.reply(showcase.page(slug), mime="text/html; charset=utf-8")
        except FileNotFoundError:
            self.reply(b'<h1>Page or image not found</h1><a href="/showcase/">Showcase</a>',
                       404, "text/html; charset=utf-8")
        except (ValueError, RuntimeError) as error:
            self.reply(f'<h1>Showcase unavailable</h1><p>{escape(str(error))}</p>'.encode(),
                       503, "text/html; charset=utf-8")
        return True

    def do_GET(self):
        if not self.valid_host():
            self.reply(encode({"error": "Unsupported preview address",
                               "url": f"http://127.0.0.1:{self.server.server_port}/"}).encode(), 403)
            return
        route = self.path.split("?", 1)[0]
        try:
            if self.serve_showcase(route):
                return
            if route.startswith("/replay/"):
                slug = unquote(route.removeprefix("/replay/").rstrip("/"))
                try:
                    self.server.shared_recording(slug)
                except FileNotFoundError:
                    self.reply(b'<h1>Recorded steps not found</h1><a href="/showcase/">Showcase</a>',
                               404, "text/html; charset=utf-8")
                    return
                self.server.activity()
                self.reply((WEB / "index.html").read_bytes(), mime="text/html; charset=utf-8")
                return
            if route.startswith("/api/replay/"):
                is_status = route.endswith("/status")
                slug = unquote(route.removeprefix("/api/replay/").removesuffix("/status"))
                try:
                    data, revision = self.server.shared_recording(slug)
                except FileNotFoundError:
                    self.reply(b'{"error":"Recorded steps not found"}', 404)
                    return
                if is_status:
                    status = self.server.status()
                    status["revision"] = revision
                    self.reply(encode(status).encode())
                else:
                    self.server.activity()
                    self.reply(data)
                return
            if route == "/api/status":
                self.reply(encode(self.server.status()).encode("utf-8"))
            elif route == "/api/project":
                if self.server.mode != "replay":
                    self.reply(b'{"error":"This is a showcase service"}', 404)
                    return
                with self.server.mutex:
                    self.server.active_transfers += 1
                try:
                    self.reply(self.server.document())
                finally:
                    with self.server.mutex:
                        self.server.active_transfers -= 1
                        self.server.last_activity = time.monotonic()
            else:
                relative = "index.html" if route == "/" else route.removeprefix("/")
                allowed = {"index.html", "app.js", "style.css", "showcase.css", "showcase.js", "vendor/three.module.js",
                           "vendor/three.core.js", "vendor/OrbitControls.js"}
                if relative not in allowed:
                    self.reply(b"{}", 404)
                    return
                path = WEB / relative
                mime = "text/javascript" if path.suffix == ".js" else mimetypes.guess_type(path)[0]
                self.reply(path.read_bytes(), mime=(mime or "application/octet-stream") + "; charset=utf-8")
        except (OSError, ValueError, KeyError):
            self.reply(b'{"error":"Preview data is not ready"}', 503)

    def do_POST(self):
        origin = self.headers.get("Origin")
        expected = f"http://{self.headers.get('Host', '').lower()}"
        if not self.valid_host() or (origin is not None and origin != expected):
            self.reply(b"{}", 403)
            return
        # Consume the tiny request, so keep-alive requests remain well-formed.
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.close_connection = True
            self.reply(b"{}", 400)
            return
        if length > 1024 or length < 0:
            self.close_connection = True
            self.reply(b"{}", 413)
            return
        self.rfile.read(length)
        if self.path == "/api/activity":
            self.server.activity()
            self.reply(encode({"ok": True}).encode())
        elif (self.path == "/api/stop"
              and secrets.compare_digest(self.headers.get("X-Preview-Token", ""), self.server.token)):
            self.server.begin_stop()
            self.reply(encode(self.server.status()).encode())
        else:
            self.reply(b"{}", 403)


def serve(project, idle_seconds, instance):
    _, directory = project_paths(project)
    previous = read_json(directory / "server.json") or {}
    preferred = previous.get("port", 0)
    try:
        server = PreviewServer(project, preferred, idle_seconds, instance)
    except OSError:
        server = PreviewServer(project, 0, idle_seconds, instance)
    with server:
        server.status()  # Validate before publishing the address.
        atomic_write(directory / "server.json", {
            "pid": os.getpid(), "port": server.server_port,
            "url": f"http://127.0.0.1:{server.server_port}/",
            "project": server.project_id, "instance": instance, "token": server.token,
        })
        threading.Thread(target=server.watch_idle, daemon=True).start()
        server.serve_forever(poll_interval=0.1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("start", "status", "stop", "serve"))
    parser.add_argument("project", type=Path)
    parser.add_argument("--idle-seconds", type=float, default=DEFAULT_IDLE_SECONDS,
                        help="0 disables automatic shutdown")
    parser.add_argument("--instance", default=None, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.idle_seconds < 0:
        parser.error("--idle-seconds must be non-negative")
    if args.command == "serve":
        serve(args.project, args.idle_seconds, args.instance or secrets.token_hex(16))
    elif args.command == "start":
        print(start(args.project, idle_seconds=args.idle_seconds)["url"], flush=True)
    elif args.command == "stop":
        print("Stopped" if stop(args.project) else "Already stopped")
    else:
        _, directory = project_paths(args.project)
        state = read_json(directory / "server.json")
        print(encode({"running": bool(request_service(state)),
                      "url": state["url"] if state else None}))
