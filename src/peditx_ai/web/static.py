"""Serving the bundled page, logo, icons, and PWA files."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..paths import AppPaths

TOKEN_PLACEHOLDER = "__TOKEN__"
_PAGE_CSP = (
    "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
    "connect-src 'self'; img-src 'self'; worker-src 'self'; object-src 'none'; "
    "base-uri 'none'; frame-ancestors 'none'"
)
_ICON_FILES = {
    "/icons/apple-touch-icon.png": "apple-touch-icon.png",
    "/icons/android-192.png": "android-192.png",
    "/icons/android-512.png": "android-512.png",
}
_FONT_FILES = {"/fonts/DepartureMono-Regular.woff2": "DepartureMono-Regular.woff2"}
_PWA_FILES = {
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json; charset=utf-8"),
    "/sw.js": ("sw.js", "application/javascript; charset=utf-8"),
}


class AssetNotFound(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class StaticResource:
    body: bytes
    content_type: str
    headers: dict[str, str] = field(default_factory=dict)


class StaticAssets:
    def __init__(self, paths: AppPaths) -> None:
        self._paths = paths

    def lookup(self, request_path: str) -> StaticResource | None:
        """Return the public static resource for a path, or None if it is not one."""
        if request_path == "/logo.png":
            return self._logo()
        if request_path in _ICON_FILES:
            return self._icon(_ICON_FILES[request_path])
        if request_path in _FONT_FILES:
            return self._font(_FONT_FILES[request_path])
        if request_path in _PWA_FILES:
            return self._pwa_file(request_path)
        return None

    def page(self, token: str) -> StaticResource:
        """The single-page UI with this launch's bearer token embedded."""
        try:
            html = self._paths.html_page.read_text(encoding="utf-8")
        except OSError as exc:
            raise AssetNotFound(500, "UI file missing") from exc
        return StaticResource(
            html.replace(TOKEN_PLACEHOLDER, token).encode(),
            "text/html; charset=utf-8",
            {"Cache-Control": "no-store", "Content-Security-Policy": _PAGE_CSP},
        )

    # --- helpers ---------------------------------------------------------
    def _logo(self) -> StaticResource:
        body = self._read(self._paths.logo, "logo not installed")
        return StaticResource(body, "image/png", {"Cache-Control": "public, max-age=3600"})

    def _icon(self, filename: str) -> StaticResource:
        body = self._read(self._paths.pwa_icon_dir / filename, "PWA icon missing")
        return StaticResource(
            body,
            "image/png",
            {"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"},
        )

    def _font(self, filename: str) -> StaticResource:
        body = self._read(self._paths.web_dir / "fonts" / filename, "font missing")
        return StaticResource(
            body,
            "font/woff2",
            {"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"},
        )

    def _pwa_file(self, request_path: str) -> StaticResource:
        filename, content_type = _PWA_FILES[request_path]
        body = self._read(self._paths.web_dir / filename, "PWA resource missing")
        headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
        if filename == "sw.js":
            headers["Service-Worker-Allowed"] = "/"
        return StaticResource(body, content_type, headers)

    @staticmethod
    def _read(path, missing_message: str) -> bytes:
        try:
            return path.read_bytes()
        except OSError as exc:
            raise AssetNotFound(404, missing_message) from exc
