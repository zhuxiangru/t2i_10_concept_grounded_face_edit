"""Serve the generated pairwise annotation page and absolute-path images.

Example:
    python -m annotation.pairwise_annotation_server \
      --html annotation/pairwise_annotate_generated.html \
      --allow /home/featurize/work/t2i_10_concept_grounded_face_edit
"""
from __future__ import annotations

import argparse
import http.server
import mimetypes
import os
import socketserver
import threading
import urllib.parse
from pathlib import Path

from src.orchestrator.tools._visualization_common import encode_png
from src.orchestrator.tools.blend import create_blend
from src.orchestrator.tools.canny_black import create_canny_black
from src.orchestrator.tools.canny_overlay import create_canny_overlay
from src.orchestrator.tools.chroma_change import create_chroma_change
from src.orchestrator.tools.difference_heatmap import create_difference_heatmap
from src.orchestrator.tools.lightness_change import create_lightness_change


_CACHE: dict[tuple[str, str, str], bytes] = {}
_CACHE_LOCK = threading.Lock()


_VISUAL_TOOLS = {
    "blend": create_blend,
    "heatmap": create_difference_heatmap,
    "lightness": create_lightness_change,
    "chroma": create_chroma_change,
    "canny_black": create_canny_black,
    "canny_src": create_canny_overlay,
}


def _visualisation(src: str, tgt: str, kind: str) -> bytes:
    """Serve one of the six observation aids; no alignment or numeric verdicts."""
    cache_key = (src, tgt, kind)
    with _CACHE_LOCK:
        cached = _CACHE.get(cache_key)
    if cached is not None:
        return cached
    create_image = _VISUAL_TOOLS.get(kind)
    if create_image is None:
        raise ValueError(f"unknown visualisation: {kind}")
    data = encode_png(create_image(src, tgt))
    with _CACHE_LOCK:
        _CACHE[cache_key] = data
    return data


def make_handler(html_path: str, allow_prefixes: list[str]):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def do_GET(self):  # noqa: N802
            url = urllib.parse.urlparse(self.path)
            if url.path in ("/", "/annotate.html"):
                return self._send_file(html_path, "text/html; charset=utf-8")
            if url.path == "/viz":
                query = urllib.parse.parse_qs(url.query)
                src = self._allowed_path(query.get("src", [None])[0])
                tgt = self._allowed_path(query.get("tgt", [None])[0])
                if not src or not tgt:
                    return self._send_text(403, "source or target path not allowed")
                try:
                    kind = query.get("kind", [None])[0]
                    return self._send_bytes(_visualisation(src, tgt, kind), "image/png")
                except (OSError, RuntimeError, ValueError) as exc:
                    return self._send_text(400, str(exc))
            if url.path != "/img":
                return self._send_text(404, "not found")
            path = urllib.parse.parse_qs(url.query).get("p", [None])[0]
            if not path:
                return self._send_text(400, "missing p")
            real = self._allowed_path(path)
            if not real:
                return self._send_text(403, "path not allowed")
            if not os.path.isfile(real):
                return self._send_text(404, "image not found")
            ctype, _ = mimetypes.guess_type(real)
            return self._send_file(real, ctype or "application/octet-stream")

        def _allowed_path(self, path: str | None) -> str | None:
            if not path:
                return None
            real = os.path.realpath(path)
            if not any(real == prefix or real.startswith(prefix + os.sep) for prefix in allow_prefixes):
                return None
            if not os.path.isfile(real):
                return None
            return real

        def _send_file(self, path: str, ctype: str):
            try:
                data = Path(path).read_bytes()
            except OSError as exc:
                return self._send_text(500, str(exc))
            return self._send_bytes(data, ctype)

        def _send_bytes(self, data: bytes, ctype: str):
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(data)

        def _send_text(self, code: int, message: str):
            data = message.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, required=True)
    parser.add_argument("--allow", action="append", required=True)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--bind", default="127.0.0.1")
    args = parser.parse_args(argv)
    html = os.path.realpath(args.html)
    prefixes = [os.path.realpath(p) for p in args.allow]
    with socketserver.ThreadingTCPServer((args.bind, args.port), make_handler(html, prefixes)) as server:
        print(f"serving http://{args.bind}:{args.port}/annotate.html")
        server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
