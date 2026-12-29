"""Runs the whole tracker as one ordinary web server, so it works in any container.

On Vercel, api/jobs.py and Vercel's own cache do this job instead.
"""
import json
import os
import signal
import sys
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tracker import collect

PUBLIC = Path(__file__).resolve().parent / "public"


class JobsCache:
    """Keeps the last answer in memory, so employers aren't asked on every visit."""

    def __init__(self, collect=collect, clock=time.monotonic):
        self.collect, self.clock = collect, clock
        self.lock = threading.Lock()
        self.body, self.expires = None, 0

    def get(self):
        with self.lock:  # visitors who arrive during a refresh share its result
            if self.body is None or self.clock() >= self.expires:
                result = self.collect()
                healthy = all(source["ok"] for source in result["sources"])
                self.body = json.dumps(result).encode()
                # 6 hours, or 5 minutes if an employer's feed failed
                self.expires = self.clock() + (21600 if healthy else 300)
            return self.body


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, cache, **kwargs):
        self.cache = cache
        super().__init__(*args, directory=str(PUBLIC), **kwargs)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/health":  # Azure asks this to know whether the container works
            self.reply(b'{"ok": true}')
        elif path == "/api/jobs":
            self.reply(self.cache.get())
        else:
            super().do_GET()

    def reply(self, body):
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def make_server(port, cache=None):
    return ThreadingHTTPServer(("", port), partial(Handler, cache=cache or JobsCache()))


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # stop at once when Azure asks
    make_server(int(os.environ.get("PORT", "8080"))).serve_forever()
