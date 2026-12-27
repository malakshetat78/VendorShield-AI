from __future__ import annotations

from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core.config import get_settings
from app.core.errors import body

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Resource-Policy": "same-origin",
}


async def security_middleware(request: Request, call_next):
    s = get_settings()
    if request.method in ("POST", "PUT", "PATCH"):
        # Refuse oversized bodies before they are parsed or spooled to disk
        length = request.headers.get("content-length")
        if length is None and "chunked" in request.headers.get("transfer-encoding", "").lower():
            return JSONResponse(body("length_required", "Content-Length is required"), 411)
        is_upload = request.headers.get("content-type", "").startswith("multipart/")
        cap = s.max_upload_bytes + 64 * 1024 if is_upload else 1024 * 1024
        if length and (not length.isdigit() or int(length) > cap):
            msg = f"The file is larger than the {s.max_upload_mb} MB limit" if is_upload else "Request body is too large"
            return JSONResponse(body("file_too_large" if is_upload else "body_too_large", msg), 413)

    response = await call_next(request)
    for k, v in SECURITY_HEADERS.items():
        response.headers.setdefault(k, v)
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
    if s.is_production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response
