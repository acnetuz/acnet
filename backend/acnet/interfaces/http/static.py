"""The three frontends, served by Host: `app_url` -> mini app, `admin_url` -> admin, any other host -> public site."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse, Response

from acnet.config import Brand

IMMUTABLE = "public, max-age=31536000, immutable"
ADMIN_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "font-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",
}


def _file(root: Path, relative: str) -> Path | None:
    """A regular file inside `root`; anything resolving outside it (dot segments, symlinks) is refused."""
    try:
        path = (root / relative).resolve()
        return path if path.is_relative_to(root) and path.is_file() else None
    except (OSError, ValueError):
        return None


def _send(request: Request, path: Path, headers: dict[str, str], status: int = 200) -> Response:
    response = FileResponse(path, status_code=status, headers=headers, stat_result=path.stat())
    if status == 200 and request.headers.get("if-none-match") == response.headers["etag"]:
        return Response(status_code=304, headers={**headers, "etag": response.headers["etag"]})
    return response


def install_static(app: FastAPI, static_dir: Path, brand: Brand) -> None:
    """Registered after the API routers: `static_dir` holds `site/`, `webapp/` and `admin/` builds."""
    base = static_dir.resolve()
    hosts = {urlsplit(brand.app_url).hostname: "webapp", urlsplit(brand.admin_url).hostname: "admin"}

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    async def frontend(request: Request, path: str) -> Response:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404)
        name = hosts.get(request.url.hostname, "site")
        root = base / name
        headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"}
        if name == "admin":
            headers |= ADMIN_HEADERS
        hashed = path.startswith("_astro/" if name == "site" else "assets/")

        found = _file(root, path or "index.html")
        if found is None and not hashed:
            if name != "site":
                found = _file(root, "index.html")  # single-page app shell
            elif _file(root, f"{path.rstrip('/')}/index.html"):
                if not path.endswith("/"):
                    # Relative, so the scheme and host seen by the browser are kept behind the proxy.
                    return RedirectResponse(f"/{path.lstrip('/')}/", status_code=301)
                found = _file(root, f"{path}index.html")
            else:
                found = _file(root, f"{path}.html")
        if found is not None:
            return _send(request, found, headers | ({"Cache-Control": IMMUTABLE} if hashed else {}))
        missing = _file(root, "404.html")
        if missing is not None:
            return _send(request, missing, headers, status=404)
        raise HTTPException(status_code=404)
