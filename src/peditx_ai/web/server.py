"""The loopback-only HTTP server for the desktop web UI."""
from __future__ import annotations

import errno
import json
import os
import secrets
import threading
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from ..constants import DESKTOP_PORT
from ..services import Services
from .api import ApiController, NotFound
from .static import AssetNotFound, StaticAssets, StaticResource

HOST = "127.0.0.1"
_APP_TITLE_MARKER = "<title>PeDitX-AI</title>"


def make_handler(
    controller: ApiController, assets: StaticAssets, token: str
) -> type[BaseHTTPRequestHandler]:
    """Build the request handler class bound to one controller and launch token."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args) -> None:
            pass

        # --- responses ---------------------------------------------------
        def _send(self, status: int, body: bytes, content_type: str, headers: dict[str, str]) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, status: int = 200) -> None:
            self._send(
                status,
                json.dumps(obj, ensure_ascii=False).encode(),
                "application/json; charset=utf-8",
                {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
            )

        def _resource(self, resource: StaticResource) -> None:
            self._send(200, resource.body, resource.content_type, resource.headers)

        def _authorized(self) -> bool:
            return secrets.compare_digest(self.headers.get("Authorization", ""), "Bearer " + token)

        # --- GET ---------------------------------------------------------
        def do_GET(self) -> None:
            try:
                resource = assets.lookup(self.path)
            except AssetNotFound as exc:
                self._json({"error": str(exc)}, exc.status)
                return
            if resource:
                self._resource(resource)
                return

            handler = controller.get_routes.get(self.path)
            if handler or self.path.startswith("/api/session?"):
                self._api_get(handler)
                return
            if self.path != "/":
                self._json({"error": "not found"}, 404)
                return
            try:
                self._resource(assets.page(token))
            except AssetNotFound as exc:
                self._json({"error": str(exc)}, exc.status)

        def _api_get(self, handler) -> None:
            if not self._authorized():
                self._json({"error": "unauthorized"}, 401)
                return
            try:
                if handler:
                    self._json(handler())
                else:
                    session_id = parse_qs(urlparse(self.path).query).get("id", [""])[0]
                    self._json(controller.get_session(session_id))
            except NotFound as exc:
                self._json({"error": str(exc)}, 404)
            except Exception as exc:
                self._json({"error": str(exc)}, 500)

        # --- POST --------------------------------------------------------
        def do_POST(self) -> None:
            if not self._authorized():
                self._json({"error": "unauthorized"}, 401)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length > controller.body_limit(self.path):
                    self._json({"error": "Request body is too large."}, 413)
                    return
                body = json.loads(self.rfile.read(length))
            except Exception:
                self._json({"error": "Invalid JSON"}, 400)
                return

            try:
                if self.path == "/api/stop":
                    self._json({"ok": True})
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                    return
                handler = controller.post_routes.get(self.path)
                if handler is None:
                    self._json({"error": "not found"}, 404)
                    return
                self._json(handler(body))
            except Exception as exc:
                self._json({"error": str(exc)}, 400)

    return Handler


def _open_in_browser(url: str) -> None:
    opener = getattr(os, "startfile", None)
    try:
        if opener:
            opener(url)
        else:
            webbrowser.open(url)
    except OSError:
        print("Open this address in your browser:", url)


def _existing_instance_is_running(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            return _APP_TITLE_MARKER in response.read(4096).decode(errors="replace")
    except Exception:
        return False


def run_web_server(services: Services) -> None:
    """Serve the UI on the stable loopback port until interrupted or stopped from the UI."""
    services.paths.app_dir.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(32)
    handler = make_handler(ApiController(services), StaticAssets(services.paths), token)
    try:
        server = ThreadingHTTPServer((HOST, DESKTOP_PORT), handler)
    except OSError as exc:
        url = f"http://{HOST}:{DESKTOP_PORT}/"
        if exc.errno == errno.EADDRINUSE and _existing_instance_is_running(url):
            _open_in_browser(url)
            return
        raise RuntimeError(
            f"Could not start PeDitX-AI on its stable local port {DESKTOP_PORT}. "
            "Close the other service using that port and try again."
        ) from exc

    server.daemon_threads = True
    _open_in_browser(f"http://{HOST}:{server.server_port}/")
    print("PeDitX-AI local server is running. Close this terminal to stop it.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
