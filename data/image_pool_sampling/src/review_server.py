"""Tiny HTTP server for the annotation HTML.

Serves:
  /                  -> annotate.html
  /annotate.html
  /index.json        -> the file at --index
  /img?p=<urlencoded absolute path>  -> raw image bytes

Path serving is restricted to a configurable allow-list of root prefixes to
avoid arbitrary file access.

Usage:
  python -m src.review_server --port 8765 \\
      --index review/index.json \\
      --html review/annotate.html \\
      --allow /home/featurize/work/t2i_10_concept_grounded_face_edit
"""

import argparse
import http.server
import json
import logging
import mimetypes
import os
import socketserver
import urllib.parse
from pathlib import Path


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


def make_handler(index_path, html_path, allow_prefixes):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *a):
            log.info("%s - %s", self.client_address[0], fmt % a)

        def do_GET(self):
            url = urllib.parse.urlparse(self.path)
            path = url.path
            if path in ("/", "/annotate.html"):
                return self._send_file(html_path, "text/html; charset=utf-8")
            if path == "/index.json":
                return self._send_file(index_path, "application/json")
            if path == "/img":
                qs = urllib.parse.parse_qs(url.query)
                p = qs.get("p", [None])[0]
                if not p:
                    return self._send_text(400, "missing p")
                ap = os.path.realpath(p)
                if not any(ap.startswith(pref) for pref in allow_prefixes):
                    return self._send_text(403, "path not allowed")
                if not os.path.isfile(ap):
                    return self._send_text(404, "not found: " + ap)
                ctype, _ = mimetypes.guess_type(ap)
                return self._send_file(ap, ctype or "application/octet-stream")
            return self._send_text(404, "not found")

        def _send_file(self, path, ctype):
            try:
                with open(path, "rb") as f:
                    data = f.read()
            except OSError as e:
                return self._send_text(500, str(e))
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(data)

        def _send_text(self, code, msg):
            data = msg.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
    return Handler


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--bind", default="127.0.0.1")
    ap.add_argument("--index", required=True)
    ap.add_argument("--html",  required=True)
    ap.add_argument("--allow", action="append", required=True,
                    help="allowed root prefix for /img?p=...; pass multiple "
                         "--allow to add more roots")
    args = ap.parse_args()

    index_path = os.path.realpath(args.index)
    html_path  = os.path.realpath(args.html)
    allow      = [os.path.realpath(p) for p in args.allow]

    handler = make_handler(index_path, html_path, allow)
    with socketserver.ThreadingTCPServer((args.bind, args.port), handler) as srv:
        log.info("serving %s:%d", args.bind, args.port)
        log.info("  index: %s", index_path)
        log.info("  html:  %s", html_path)
        log.info("  allow: %s", allow)
        srv.serve_forever()


if __name__ == "__main__":
    main()
