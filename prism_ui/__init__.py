"""Loopback UI. The set of executable snapshots and check are fixed at launch."""
import argparse
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading

from mergeprism import analyze, resolve
from .sample import fixture, git


def page(report=None, config=None):
    if report:
        report = {k: v for k, v in report.items() if k != "command"}
    payload = json.dumps(dict(report=report, config=config)).replace("<", r"\u003c")
    return Path(__file__).with_name("index.html").read_text(encoding="utf8").replace(
        "/*BOOT*/null", payload)


def server(repo, refs, history, command, port=0, demo=False, junit=None, repeat=1, isolate=0):
    pins = {name: resolve(repo, name) for name in refs}
    interval = [resolve(repo, name) for name in history] if history else []
    key = secrets.token_hex(24)
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, body, mime="application/json"):
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", mime+"; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy",
                "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path != "/" or self.headers.get("Host") != host:
                return self.send_error(404)
            self.reply(200, page(config=dict(refs=refs, history=history, key=key, demo=demo,
                                            repo=repo.name)), "text/html")

        def do_POST(self):
            if (self.path != "/run" or self.headers.get("Host") != host or
                    self.headers.get("Origin") != "http://"+host or
                    self.headers.get("X-Prism") != key):
                return self.send_error(403)
            if not lock.acquire(False):
                return self.reply(409, json.dumps("Another analysis is running"))
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 8192:
                    raise ValueError("Invalid request size")
                selection = json.loads(self.rfile.read(size))
                replay = selection == "history" and interval
                if not replay and (not isinstance(selection, list) or
                                   not 2 <= len(selection) <= 6):
                    raise ValueError("Select 2–6 refs")
                names = [] if replay else [pins[name] for name in selection]
                args = argparse.Namespace(refs=names, history=interval if replay else None,
                                          isolate=isolate, verbose=False, junit=junit, repeat=repeat, timeout=60, plan=True)
                report = analyze(args, command, repo)
                if not replay:
                    labels = dict(zip(names, selection))
                    report["tips"] = {labels[n]: n for n in names}
                    for row in report["rows"] + report["probes"]:
                        row["refs"] = [labels[n] for n in row["refs"]]
                    report["plans"] = [[labels[n] for n in plan] for plan in report["plans"]]
                report.pop("command")
                self.reply(200, json.dumps(report))
            except (KeyError, TypeError, ValueError, OSError) as exc:
                self.reply(400, json.dumps(str(exc)))
            finally:
                lock.release()

    http = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    host = f"127.0.0.1:{http.server_port}"
    return http


def browser():
    paths = ["chromium", "chromium-browser", "google-chrome", "msedge",
             "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
             "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
    for var in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        if os.getenv(var):
            paths.extend(str(Path(os.environ[var])/p) for p in (
                "Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"))
    for path in paths:
        if found := shutil.which(path):
            return found
    raise SystemExit("Install Chromium, Chrome or Edge, or use mergeprism-web")


def desktop():
    web(True)


def web(window=False):
    parser = argparse.ArgumentParser(description="Use only trusted local code. No arguments runs a demo.")
    parser.add_argument("--isolate", type=int, default=None, metavar="N")
    parser.add_argument("--junit", metavar="FILE")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--desktop", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--history", nargs=2, metavar=("FROM", "TO"))
    parser.add_argument("refs", nargs="*")
    argv = sys.argv[1:]
    split = argv.index("--") if "--" in argv else len(argv)
    opts = parser.parse_args(argv[:split])
    if opts.isolate is not None and opts.isolate < 0:
        parser.error("Isolation budget must be nonnegative")
    if opts.repeat < 1:
        parser.error("Repeat must be positive")
    command = argv[split+1:]
    repo = Path.cwd()
    refs, history = opts.refs, opts.history
    with ExitStack() as stack:
        demo = not refs and not history and not command
        if demo:
            repo = Path(stack.enter_context(tempfile.TemporaryDirectory())) / "MemoryLab"
            repo.mkdir()
            opts.junit = "prism.xml"
            refs = fixture(repo)
            git(repo, "tag", "v1")
            for name in refs:
                git(repo, "merge", "--no-ff", "-qm", name, name)
            git(repo, "tag", "v2")
            history = ["v1", "v2"]
            command = [sys.executable, "check.py"]
        if not command or (not refs and not history) or (refs and not 2 <= len(refs) <= 6):
            parser.error("Supply 2–6 trusted refs or --history FROM TO, then -- COMMAND")
        budget = (3 if demo else 0) if opts.isolate is None else opts.isolate
        http = stack.enter_context(server(repo, refs, history, command, opts.port,
                                          demo, opts.junit, opts.repeat, budget))
        url = f"http://127.0.0.1:{http.server_port}/"
        print(url, flush=True)
        if window or opts.desktop:
            profile = stack.enter_context(tempfile.TemporaryDirectory())
            threading.Thread(target=http.serve_forever, daemon=True).start()
            stack.callback(http.shutdown)
            sys.exit(subprocess.call([browser(), "--app="+url, "--no-first-run",
                "--disable-background-mode", "--no-default-browser-check", "--disable-background-networking",
                "--user-data-dir="+profile]))
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
