import ipaddress
import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import get_settings
from app.core.db import ping_pool
from app.core.errors import DomainError, map_db_error
from app.core.http import COMMON_ERROR_RESPONSES, error_response

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    from app.core.realtime import start_realtime, stop_realtime
    from app.workers.scheduler import start_scheduler, stop_scheduler

    start_realtime()
    start_scheduler()
    try:
        yield
    finally:
        await stop_scheduler()
        await stop_realtime()


def create_app() -> FastAPI:
    settings = get_settings()
    settings.validate_runtime()
    app = FastAPI(
        title="LeakeyBid API",
        version="1.0.0",
        description="Repossessed-vehicle auction backend. Surfaces: public, me, admin, yard, gate, hooks.",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        client_host = request.client.host if request.client else None
        try:
            request.state.client_ip = str(ipaddress.ip_address(client_host)) if client_host else None
        except ValueError:
            request.state.client_ip = "127.0.0.1"
        max_bytes = settings.MAX_UPLOAD_BYTES
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > max_bytes + 65536:
            response = error_response(413, "payload_too_large", "Request body is too large", request_id=request_id)
            response.headers["X-Request-ID"] = request_id
            return response
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(DomainError)
    async def domain_error_handler(request: Request, exc: DomainError):
        return error_response(exc.status_code, exc.code, exc.message, exc.details, getattr(request.state, "request_id", None))

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        details = [{"loc": list(e.get("loc", [])), "msg": e.get("msg", ""), "type": e.get("type", "")} for e in exc.errors()]
        return error_response(422, "validation_error", "Request validation failed", details, getattr(request.state, "request_id", None))

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException):
        code = "not_found" if exc.status_code == 404 else "http_error"
        return error_response(
            exc.status_code,
            code,
            str(exc.detail),
            request_id=getattr(request.state, "request_id", None),
            headers=exc.headers,
        )

    @app.exception_handler(DBAPIError)
    async def db_error_handler(request: Request, exc: DBAPIError):
        mapped = map_db_error(exc)
        if mapped.status_code >= 500:
            logging.getLogger("leakeybid").exception("unhandled database error")
        return error_response(mapped.status_code, mapped.code, mapped.message, mapped.details, getattr(request.state, "request_id", None))

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception):
        logging.getLogger("leakeybid").exception("unhandled error")
        return error_response(500, "internal_error", "Internal server error", request_id=getattr(request.state, "request_id", None))

    from app.api_contracts.system import HealthResponse

    @app.get("/health", tags=["health"], response_model=HealthResponse, responses=COMMON_ERROR_RESPONSES)
    async def health():
        pools = {}
        all_ok = True
        for pool in ("app", "backoffice", "worker", "reporting", "auditor"):
            try:
                await ping_pool(pool)
                pools[pool] = "ok"
            except Exception:
                pools[pool] = "error"
                all_ok = False
        return {"status": "ok" if all_ok else "error", "pools": pools}

    from app.api import register_routers

    register_routers(app)

    # Build the contract after all module routers have been registered.
    # FastAPI caches the result, so this remains cheap for /docs and /redoc.
    from app.core.openapi import build_openapi

    app.openapi = lambda: build_openapi(app)
    return app


app = create_app()
