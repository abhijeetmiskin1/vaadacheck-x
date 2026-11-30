"""Enforce the single-user loopback browser boundary before request parsing."""
import re
from urllib.parse import urlsplit

from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse


_AUTHORITY = re.compile(r"(localhost|127\.0\.0\.1|\[::1\])(?::([0-9]{1,5}))?", re.IGNORECASE)
_SUPPORTING_UPLOAD = re.compile(r"/api/cases/[^/]+/supporting-documents/?")
_MULTIPART_ALLOWANCE = 64 * 1024
_DOCUMENT_BODY_LIMIT = 12 * 1024 * 1024 + _MULTIPART_ALLOWANCE
_VOICE_BODY_LIMIT = 15 * 1024 * 1024 + _MULTIPART_ALLOWANCE
_OTHER_BODY_LIMIT = 1024 * 1024


def _authority(raw, default_port):
    value = _AUTHORITY.fullmatch(raw)
    if value is None:
        return None
    port = int(value[2]) if value[2] else default_port
    return (value[1].lower(), port) if 1 <= port <= 65535 else None


def _origin_matches(raw, scheme, authority):
    try:
        parsed = urlsplit(raw)
    except ValueError:
        return False
    return (parsed.scheme == scheme and not any((parsed.path, parsed.query, parsed.fragment))
            and _authority(parsed.netloc, 443 if scheme == "https" else 80) == authority)


def _body_limit(path, method):
    if method == "POST":
        if path.rstrip("/") == "/api/voice/transcribe":
            return _VOICE_BODY_LIMIT
        if path.rstrip("/") == "/api/documents" or _SUPPORTING_UPLOAD.fullmatch(path):
            return _DOCUMENT_BODY_LIMIT
    return _OTHER_BODY_LIMIT


class LoopbackBoundary:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {}
        for key, value in scope["headers"]:
            if key in {b"host", b"origin", b"sec-fetch-site", b"content-length"}:
                headers.setdefault(key, []).append(value.decode("latin-1"))

        async def reject(status, detail):
            response = JSONResponse({"detail": detail}, status_code=status, headers={"Cache-Control": "no-store"})
            await response(scope, receive, send)

        host = headers.get(b"host", [])
        scheme = scope.get("scheme", "http")
        authority = _authority(host[0], 443 if scheme == "https" else 80) if len(host) == 1 else None
        if authority is None:
            await reject(400, "Use a loopback address to open VaadaCheck.")
            return
        if not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return

        origin = headers.get(b"origin", [])
        fetch_site = headers.get(b"sec-fetch-site", [])
        if (origin and (len(origin) != 1 or not _origin_matches(origin[0], scheme, authority))) or (
                fetch_site and fetch_site not in (["same-origin"], ["none"])):
            await reject(403, "Open VaadaCheck directly to use its local API.")
            return

        limit = _body_limit(scope["path"], scope["method"])
        lengths = headers.get(b"content-length", [])
        if lengths:
            if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,20}", lengths[0]):
                await reject(400, "Invalid request length.")
                return
            if int(lengths[0]) > limit:
                await reject(413, "The request is too large.")
                return

        total = 0

        async def bounded_receive():
            nonlocal total
            message = await receive()
            if message["type"] == "http.request":
                total += len(message.get("body", b""))
                if total > limit:
                    raise HTTPException(413, "The request is too large.")
            return message

        async def private_response(message):
            if message["type"] == "http.response.start":
                fields = MutableHeaders(scope=message)
                fields["cache-control"] = "no-store"
            await send(message)

        await self.app(scope, bounded_receive, private_response)
