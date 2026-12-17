from __future__ import annotations

import logging
import re
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

logger = logging.getLogger("app.request")

HEADER = "X-Request-ID"
_HEADER_BYTES = HEADER.lower().encode()
_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


def request_id_of(request: Request) -> str:
    return request.scope.get("state", {}).get("request_id") or "unknown"


class RequestIdMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = next((value.decode("latin-1") for key, value in scope.get("headers", []) if key == _HEADER_BYTES), "")
        request_id = incoming if _SAFE_ID.match(incoming) else uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id

        async def send_with_id(message):
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != _HEADER_BYTES]
                headers.append((_HEADER_BYTES, request_id.encode()))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_id)


def install(app: FastAPI) -> None:
    app.add_middleware(RequestIdMiddleware)

    @app.exception_handler(Exception)
    async def unexpected_failure(request: Request, exc: Exception):
        support_id = request_id_of(request)
        logger.exception("Unhandled error support_id=%s %s %s", support_id, request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": {
                "message": "Something went wrong on the server and the request did not complete. If it keeps happening, contact support with this support ID.",
                "supportId": support_id,
            }},
            headers={HEADER: support_id},
        )
