"""App factory: health probes, correlation IDs and one error envelope for every service."""
import logging
import re
import uuid
from collections.abc import Awaitable, Callable

import sentry_sdk
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from .config import get_settings
from .logging import configure_logging, correlation_id

log = logging.getLogger("twiggy")
SAFE_ID = re.compile(r"[A-Za-z0-9-]{1,64}")


def error(status: int, code: str, message: str, details: list | None = None) -> JSONResponse:
    body = {"error": {"code": code, "message": message, "details": details or []}}
    return JSONResponse(body, status_code=status)


def create_app(service: str, ready: Callable[[], Awaitable[None]] | None = None, **kw) -> FastAPI:
    configure_logging(service, get_settings().log_level)
    s = get_settings()
    if dsn := s.sentry_dsn.get_secret_value():
        # Local variables can hold passwords and tokens, so they are never sent.
        sentry_sdk.init(
            dsn=dsn,
            environment=s.app_env,
            server_name=service,
            send_default_pii=False,
            include_local_variables=False,
            max_request_body_size="never",
        )
    app = FastAPI(title=service, **kw)

    @app.middleware("http")
    async def correlate(request: Request, call_next):
        supplied = request.headers.get("x-correlation-id", "")
        cid = supplied if SAFE_ID.fullmatch(supplied) else uuid.uuid4().hex
        token = correlation_id.set(cid)
        try:
            try:
                response = await call_next(request)
            except Exception:
                log.exception("unhandled error")
                response = error(500, "internal_error", "Unexpected server error")
            response.headers["x-correlation-id"] = cid
            return response
        finally:
            correlation_id.reset(token)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException):
        return error(exc.status_code, "http_error", str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError):
        # Drop submitted values so secrets are never echoed back.
        details = [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]
        return error(422, "validation_error", "Invalid request", details)

    @app.get("/health/live")
    async def live():
        return {"status": "ok", "service": service}

    @app.get("/health/ready")
    async def readiness():
        if ready:
            try:
                await ready()
            except Exception:
                log.warning("readiness check failed", exc_info=True)
                return error(503, "not_ready", "A dependency is unavailable")
        return {"status": "ready", "service": service}

    return app
