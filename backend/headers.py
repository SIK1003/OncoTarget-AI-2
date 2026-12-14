"""Browser-facing safety headers, and validation errors that never echo what was sent."""
from __future__ import annotations

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

_SENSITIVE_PREFIXES = ("/auth", "/account", "/billing", "/team", "/projects")

_FIXED = [
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"x-frame-options", b"DENY"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
    (b"cross-origin-resource-policy", b"cross-origin"),  # the web app lives on another origin and reads these replies
]


class SecurityHeadersMiddleware:
    """Add the headers to every reply, and keep account replies out of any cache."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        request_headers = {name for name, _ in scope.get("headers") or []}
        private = path.startswith(_SENSITIVE_PREFIXES) or b"authorization" in request_headers

        async def wrapped(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers") or [])
                present = {name.lower() for name, _ in headers}
                for name, value in _FIXED:
                    if name not in present:
                        headers.append((name, value))
                if private and b"cache-control" not in present:
                    headers.append((b"cache-control", b"no-store"))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, wrapped)


async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """FastAPI's default reply repeats the submitted value, which can be a password. Name the field only."""
    problems = []
    for item in exc.errors()[:5]:
        field = ".".join(str(part) for part in item.get("loc", ()) if part != "body") or "request"
        problems.append(f"{field}: {item.get('msg', 'is not valid')}")
    return JSONResponse(status_code=422, content={"detail": "Invalid request. " + "; ".join(problems)})
