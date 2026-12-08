"""Local collection, smoke-test and HTTP server commands."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address
import json
import os
from pathlib import Path
import sys
from typing import Optional, Sequence
from urllib.parse import parse_qs, urlsplit

from hotboard.api import BoardApi
from hotboard.collectors import build_collectors
from hotboard.config import ConfigurationError, Settings
from hotboard.http_client import HttpClient
from hotboard.pipeline import CollectionPipeline
from hotboard.sources import SOURCE_NAMES
from hotboard.storage import StorageError, build_storage
from hotboard.utils import isoformat_seconds, now_china


def _collect(settings: Settings) -> int:
    storage = build_storage(settings)
    result = CollectionPipeline(settings, storage).run()
    board = result["board"]
    print(
        json.dumps(
            {
                "generated_at": board.get("generated_at"),
                "stale": board.get("stale"),
                "counts": {
                    key: len(board.get(key) or [])
                    for key in ("combined",) + SOURCE_NAMES
                },
                "snapshot_key": result["snapshot_key"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _smoke(settings: Settings) -> int:
    client = HttpClient(timeout_seconds=settings.request_timeout_seconds)
    timestamp = isoformat_seconds(now_china())
    counts = {}
    for collector in build_collectors(settings):
        result = collector.collect(client, timestamp, settings.hotboard_limit)
        counts[collector.source] = len(result.items)
        first = result.items[0].title if result.items else ""
        print(
            "{}: {} items; provider={}; first={}".format(
                collector.source, len(result.items), result.provider, first
            )
        )
    return 0 if all(value > 0 for value in counts.values()) else 1


def _serve(settings: Settings, host: str, port: int) -> int:
    storage = build_storage(settings)
    api = BoardApi(settings, storage)
    local_token = settings.require_api_token()
    preview_path = Path(__file__).with_name("static") / "preview.html"
    preview_html = preview_path.read_bytes()

    def is_loopback(value: str) -> bool:
        try:
            return ip_address(value).is_loopback
        except ValueError:
            return value.lower() == "localhost"

    class Handler(BaseHTTPRequestHandler):
        def _send_payload(self, status, headers, payload):
            self.send_response(status)
            for key, value in headers.items():
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):  # noqa: N802 - required by BaseHTTPRequestHandler
            parsed = urlsplit(self.path)
            preview_request = parsed.path in {
                "/",
                "/preview",
                "/preview/",
                "/preview/board/latest",
            }
            if preview_request and not is_loopback(self.client_address[0]):
                self._send_payload(
                    404,
                    {"Content-Type": "application/json; charset=utf-8"},
                    b'{"error":"not_found"}',
                )
                return

            if parsed.path == "/":
                self._send_payload(
                    302,
                    {"Location": "/preview/", "Cache-Control": "no-store"},
                    b"",
                )
                return
            if parsed.path in {"/preview", "/preview/"}:
                self._send_payload(
                    200,
                    {
                        "Content-Type": "text/html; charset=utf-8",
                        "Cache-Control": "no-store",
                        "Content-Security-Policy": (
                            "default-src 'self'; style-src 'unsafe-inline'; "
                            "script-src 'unsafe-inline'; img-src 'none'; "
                            "connect-src 'self'; base-uri 'none'; "
                            "frame-ancestors 'none'; form-action 'none'"
                        ),
                        "Referrer-Policy": "no-referrer",
                        "X-Content-Type-Options": "nosniff",
                    },
                    preview_html,
                )
                return

            query = {
                key: values[-1]
                for key, values in parse_qs(
                    parsed.query, keep_blank_values=True
                ).items()
                if values
            }
            if parsed.path == "/preview/board/latest":
                api_path = "/v1/board/latest"
                headers = {"Authorization": "Bearer " + local_token}
            else:
                api_path = parsed.path
                headers = {key: value for key, value in self.headers.items()}
            status, response_headers, body = api.handle(
                "GET", api_path, headers, query
            )
            if parsed.path == "/preview/board/latest":
                response_headers["Cache-Control"] = "no-store"
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self._send_payload(status, response_headers, payload)

        def log_message(self, fmt, *args):
            print("[hotboard-api] " + (fmt % args))

    server = ThreadingHTTPServer((host, port), Handler)
    print("Hot-board preview: http://{}:{}/preview/".format(host, port))
    print("Hot-board API: http://{}:{}/v1/board/latest".format(host, port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ADP realtime hot-board backend")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("collect", help="collect and persist one board snapshot")
    subparsers.add_parser("smoke", help="fetch all configured upstream sources without writing")
    serve = subparsers.add_parser("serve", help="serve the authenticated API locally")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8080)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = Settings.from_env()
        if args.command == "collect":
            return _collect(settings)
        if args.command == "smoke":
            return _smoke(settings)
        if args.command == "serve":
            return _serve(settings, args.host, args.port)
        raise AssertionError("unreachable")
    except (ConfigurationError, StorageError, RuntimeError) as exc:
        print("error: {}".format(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
