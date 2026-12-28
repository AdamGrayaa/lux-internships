"""The only Vercel-specific code: answers GET /api/jobs."""
import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tracker import collect  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        result = collect()
        healthy = all(source["ok"] for source in result["sources"])
        # Vercel keeps a good answer for 6 hours, so employers aren't asked on every
        # visit. If a source failed, try again after 5 minutes.
        cache = "s-maxage=21600, stale-while-revalidate=86400" if healthy else "s-maxage=300"
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", f"public, max-age=0, {cache}")
        self.end_headers()
        self.wfile.write(json.dumps(result).encode())
