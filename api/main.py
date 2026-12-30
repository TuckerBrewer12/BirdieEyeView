import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager, suppress

import sentry_sdk
from dotenv import load_dotenv
from fastapi import FastAPI, Request, Response
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from api.etags import ETagMiddleware
from api import stats_answers
from api.dependencies import app_histories
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import Receive, Scope, Send

from asgi_correlation_id import CorrelationIdFilter, CorrelationIdMiddleware

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s [%(name)s] [%(correlation_id)s] %(message)s",
)
for _handler in logging.getLogger().handlers:
    _handler.addFilter(CorrelationIdFilter(default_value="-"))

from api.messages import (
    AUTOMATED_TRAFFIC_LIMIT, CHANGES_INVALID, ENDPOINT_RATE_EXCEEDED, ERROR_CODES, ITEM_CONFLICT, ITEM_NOT_FOUND,
    SCAN_LIMIT_REACHED, TOO_MANY_REPORTS, TOO_MANY_REQUESTS, TOO_MANY_UNAUTHENTICATED_REQUESTS, VALUES_INVALID,
)
from api.security import (
    SecurityTrafficMonitor,
    SlidingWindowRateLimiter,
    cors_allowed_origins,
    enforce_https_if_needed,
    parse_allowed_hosts,
    validate_deployment_security,
)
from api.auth_utils import get_access_token_cookie_name
from services.auth_tokens import decode_access_token
from services.card_reads import CardReads
from config import env_bool, env_float, env_int, env_str
from api.dependencies import client_ip
from api.monitoring import init_monitoring, record_scan_failure
from api.error_responses import SERVICE_UNAVAILABLE, UNEXPECTED_ERROR
from api.scan_errors import ScanExtractionError
from api.schemas import ErrorResponse
from api.scan_report_schemas import REPORT_PATH

APP_ENV = env_str("APP_ENV", "development").strip().lower()
IS_PROD_LIKE = APP_ENV in {"production", "prod", "staging"}
if env_bool("LOAD_DOTENV", not IS_PROD_LIKE):
    load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

from fastapi.middleware.cors import CORSMiddleware

from models import Round, User  # noqa: F401 — Round must be imported for User.model_rebuild()
from database.connection import db
from database.db_manager import DatabaseManager
from database.exceptions import DatabaseUnavailableError, DuplicateError, IntegrityError, NotFoundError

User.model_rebuild()


class _GZipOutsideAuthMiddleware(GZipMiddleware):
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"].startswith("/api/auth/"):
            await self.app(scope, receive, send)
            return
        await super().__call__(scope, receive, send)


@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_deployment_security()
    dsn = env_str("DATABASE_URL")

    connect_timeout = max(1.0, env_float("DB_CONNECT_TIMEOUT_SECONDS", 8.0))
    retry_seconds = max(2, env_int("DB_CONNECT_RETRY_SECONDS", 5))
    answer_within = max(1.0, env_float("DB_ANSWER_TIMEOUT_SECONDS", 15.0))
    app.state.db_manager = None
    app.state.db_connect_error = None

    async def _connect_db(log_level: int = logging.WARNING) -> bool:
        try:
            await db.initialize(dsn=dsn, connect_timeout=connect_timeout, answer_within=answer_within)
            app.state.db_manager = DatabaseManager(db.pool)
            app.state.db_connect_error = None
            return True
        except Exception as exc:
            app.state.db_manager = None
            app.state.db_connect_error = str(exc)
            logging.getLogger(__name__).log(
                log_level,
                "Database initialization failed; API running in degraded mode: %s",
                exc,
                exc_info=log_level >= logging.ERROR,
            )
            return False

    await _connect_db(log_level=logging.ERROR)

    retry_task = None
    if app.state.db_manager is None:
        async def _retry_db_until_ready():
            while True:
                await asyncio.sleep(retry_seconds)
                if await _connect_db(log_level=logging.INFO):
                    logging.getLogger(__name__).info("Database connection established after retry.")
                    return

        retry_task = asyncio.create_task(_retry_db_until_ready())

    warming = None
    if app.state.db_manager is not None:
        warming = asyncio.create_task(
            stats_answers.warm_signed_in_players(app.state.db_manager, app_histories(app.state, app.state.db_manager))
        )

    try:
        yield
    finally:
        if warming is not None:
            warming.cancel()
            with suppress(asyncio.CancelledError):
                await warming
        if retry_task is not None:
            retry_task.cancel()
            with suppress(asyncio.CancelledError):
                await retry_task
        await db.close()


def _sign_in_id(request: Request) -> str | None:
    scheme, _, credentials = request.headers.get("authorization", "").partition(" ")
    bearer = credentials.strip() if scheme.lower() == "bearer" else ""
    cookie = request.cookies.get(get_access_token_cookie_name(), "")
    payloads = (decode_access_token(token) for token in (bearer, cookie) if token)
    return next((payload["jti"] for payload in payloads if payload), None)


def _validation_message(errors) -> str:
    first = errors[0] if errors else {}
    if first.get("type") == "value_error":
        return str(first.get("msg", "")).removeprefix("Value error, ") or VALUES_INVALID
    return VALUES_INVALID


def _document_error_responses(schema: dict) -> dict:
    schemas = schema.setdefault("components", {}).setdefault("schemas", {})
    schemas["ErrorResponse"] = ErrorResponse.model_json_schema(ref_template="#/components/schemas/{model}")
    for operation in (op for path in schema.get("paths", {}).values() for op in path.values()):
        invalid = operation.get("responses", {}).get("422")
        if invalid:
            invalid["content"] = {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}}
    for unused in ("HTTPValidationError", "ValidationError"):
        schemas.pop(unused, None)
    return schema


def _database_error_response(status_code: int, detail: str):
    async def respond(request: Request, exc: Exception):
        logging.getLogger(__name__).warning(
            "Unmapped %s answered %s: method=%s path=%s", type(exc).__name__, status_code, request.method,
            request.url.path,
        )
        return JSONResponse(status_code=status_code, content={"detail": detail})
    return respond


def _add_innermost_body_middleware(app: FastAPI) -> None:
    app.add_middleware(ETagMiddleware, prefixes=("/api/stats/",))
    app.add_middleware(_GZipOutsideAuthMiddleware, minimum_size=1024)


def create_app() -> FastAPI:
    init_monitoring()
    app = FastAPI(
        title="Golf Scorecard API",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.card_reads = CardReads()

    _add_innermost_body_middleware(app)

    allowed_hosts = parse_allowed_hosts()
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)

    # capacitor://localhost = iOS native; http://localhost = Android native
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_allowed_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    traffic_monitor = SecurityTrafficMonitor(
        request_window_sec=env_int("TRAFFIC_WINDOW_SECONDS", 60),
        auth_window_sec=env_int("AUTH_FAILURE_WINDOW_SECONDS", 300),
        request_threshold=env_int("TRAFFIC_REQUEST_THRESHOLD", 240),
        auth_failure_threshold=env_int("AUTH_FAILURE_THRESHOLD", 20),
        alert_cooldown_sec=env_int("TRAFFIC_ALERT_COOLDOWN_SECONDS", 60),
    )
    api_rate_limiter = SlidingWindowRateLimiter()
    api_rate_window_sec = env_int("API_RATE_LIMIT_WINDOW_SECONDS", 60)
    api_rate_max_requests = env_int("API_RATE_LIMIT_MAX_REQUESTS", 240)
    api_rate_max_address_requests = env_int("API_RATE_LIMIT_MAX_ADDRESS_REQUESTS", 4800)
    api_rate_max_unauth_requests = env_int("API_RATE_LIMIT_MAX_UNAUTH_REQUESTS", 90)
    api_scan_window_sec = env_int("API_SCAN_LIMIT_WINDOW_SECONDS", 3600)
    api_scan_max_requests = env_int("API_SCAN_LIMIT_MAX_REQUESTS", 60)
    api_scan_max_unauth_requests = env_int("API_SCAN_LIMIT_MAX_UNAUTH_REQUESTS", 6)
    api_report_max_requests = env_int("API_SCAN_REPORT_LIMIT_MAX_REQUESTS", 10)
    api_scrape_window_sec = env_int("API_SCRAPE_LIMIT_WINDOW_SECONDS", 60)
    api_scrape_max_requests = env_int("API_SCRAPE_LIMIT_MAX_REQUESTS", 60)
    api_bot_window_sec = env_int("API_BOT_LIMIT_WINDOW_SECONDS", 60)
    api_bot_max_requests = env_int("API_BOT_LIMIT_MAX_REQUESTS", 30)
    api_rate_exempt_paths = {"/api/health"}
    scrape_heavy_prefixes = ("/api/courses", "/api/stats", "/api/rounds/user")

    def _scrape_group(path: str) -> str:
        if path.startswith("/api/courses"):
            return "courses"
        if path.startswith("/api/stats"):
            return "stats"
        if path.startswith("/api/rounds/user"):
            return "rounds_user"
        return "other"

    def _looks_like_bot_ua(user_agent: str) -> bool:
        ua = (user_agent or "").lower()
        if not ua:
            return True
        bot_markers = ("bot", "crawler", "spider", "scrapy", "curl", "wget", "python-requests", "httpx")
        return any(marker in ua for marker in bot_markers)

    @app.middleware("http")
    async def security_middleware(request: Request, call_next):
        redirect = enforce_https_if_needed(request)
        if redirect is not None:
            return redirect

        t0 = time.perf_counter()
        ip = client_ip(request)
        user_agent = request.headers.get("user-agent", "")[:200]
        path = request.url.path
        is_report = path.rstrip("/") == REPORT_PATH
        log_ip = "anonymous" if is_report else ip
        if is_report:
            user_agent = "anonymous-report"

        if request.method != "OPTIONS" and path.startswith("/api") and path not in api_rate_exempt_paths:
            sign_in_id = None if is_report else _sign_in_id(request)
            has_auth = sign_in_id is not None
            caller = f"sign-in:{sign_in_id}" if has_auth else ip

            allowed, retry_after = api_rate_limiter.check(
                f"api:global:{caller}",
                limit=api_rate_max_requests,
                window_seconds=api_rate_window_sec,
            )
            if allowed and has_auth:
                allowed, retry_after = api_rate_limiter.check(
                    f"api:address:{ip}",
                    limit=api_rate_max_address_requests,
                    window_seconds=api_rate_window_sec,
                )
            if not allowed:
                logging.getLogger(__name__).warning(
                    "API rate-limit hit: category=global ip=%s method=%s path=%s retry_after=%s",
                    log_ip,
                    request.method,
                    path,
                    retry_after,
                )
                return JSONResponse(
                    status_code=429,
                    content={"detail": TOO_MANY_REQUESTS},
                    headers={"Retry-After": str(retry_after)},
                )

            if not has_auth:
                allowed, retry_after = api_rate_limiter.check(
                    f"api:unauth:{ip}",
                    limit=api_rate_max_unauth_requests,
                    window_seconds=api_rate_window_sec,
                )
                if not allowed:
                    logging.getLogger(__name__).warning(
                        "API rate-limit hit: category=unauth ip=%s method=%s path=%s retry_after=%s",
                        log_ip,
                        request.method,
                        path,
                        retry_after,
                    )
                    return JSONResponse(
                        status_code=429,
                        content={"detail": TOO_MANY_UNAUTHENTICATED_REQUESTS},
                        headers={"Retry-After": str(retry_after)},
                    )

            if request.method == "POST" and is_report:
                allowed, retry_after = api_rate_limiter.check(
                    f"api:report:{ip}", limit=api_report_max_requests, window_seconds=api_scan_window_sec,
                )
                if not allowed:
                    return JSONResponse(
                        status_code=429,
                        content={"detail": TOO_MANY_REPORTS},
                        headers={"Retry-After": str(retry_after), "Cache-Control": "no-store"},
                    )

            if request.method == "POST" and path in {"/api/scan/ocr", "/api/scan/extract"}:
                allowed, retry_after = api_rate_limiter.check(
                    f"api:scan:{'auth' if has_auth else 'unauth'}:{ip}",
                    limit=api_scan_max_requests if has_auth else api_scan_max_unauth_requests,
                    window_seconds=api_scan_window_sec,
                )
                if not allowed:
                    logging.getLogger(__name__).warning(
                        "API rate-limit hit: category=scan ip=%s auth=%s path=%s retry_after=%s",
                        ip,
                        has_auth,
                        path,
                        retry_after,
                    )
                    return JSONResponse(
                        status_code=429,
                        content={"detail": SCAN_LIMIT_REACHED},
                        headers={"Retry-After": str(retry_after)},
                    )

            if request.method == "GET" and path.startswith(scrape_heavy_prefixes):
                allowed, retry_after = api_rate_limiter.check(
                    f"api:scrape:{caller}:{_scrape_group(path)}",
                    limit=api_scrape_max_requests,
                    window_seconds=api_scrape_window_sec,
                )
                if not allowed:
                    logging.getLogger(__name__).warning(
                        "API rate-limit hit: category=scrape ip=%s path=%s retry_after=%s ua=%s",
                        ip,
                        path,
                        retry_after,
                        user_agent,
                    )
                    return JSONResponse(
                        status_code=429,
                        content={"detail": ENDPOINT_RATE_EXCEEDED},
                        headers={"Retry-After": str(retry_after)},
                    )

            if _looks_like_bot_ua(user_agent):
                allowed, retry_after = api_rate_limiter.check(
                    f"api:bot:{ip}",
                    limit=api_bot_max_requests,
                    window_seconds=api_bot_window_sec,
                )
                if not allowed:
                    logging.getLogger(__name__).warning(
                        "API rate-limit hit: category=bot ip=%s path=%s retry_after=%s ua=%s",
                        log_ip,
                        path,
                        retry_after,
                        user_agent,
                    )
                    return JSONResponse(
                        status_code=429,
                        content={"detail": AUTOMATED_TRAFFIC_LIMIT},
                        headers={"Retry-After": str(retry_after)},
                    )

        try:
            response = await call_next(request)
        except Exception:
            sentry_sdk.capture_exception()
            latency_ms = (time.perf_counter() - t0) * 1000.0
            if is_report:
                logging.getLogger(__name__).error("Anonymous scan report request failed")
            else:
                logging.getLogger(__name__).exception(
                    "Unhandled API exception: ip=%s method=%s path=%s latency_ms=%.1f ua=%s",
                    ip, request.method, path, latency_ms, user_agent,
                )
            response = JSONResponse(
                status_code=500,
                content={"detail": UNEXPECTED_ERROR},
            )

        latency_ms = (time.perf_counter() - t0) * 1000.0
        if is_report:
            response.headers["Cache-Control"] = "no-store"
        else:
            traffic_monitor.record(
                ip=ip,
                status_code=response.status_code,
                method=request.method,
                path=path,
                latency_ms=latency_ms,
                user_agent=user_agent,
            )

        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").lower().startswith("https"):
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response

    app.add_middleware(CorrelationIdMiddleware)

    @app.exception_handler(StarletteHTTPException)
    async def http_error_response(request: Request, exc: StarletteHTTPException):
        code = ERROR_CODES.get(exc.detail) if isinstance(exc.detail, str) else None
        if code is None:
            return await http_exception_handler(request, exc)
        return JSONResponse(
            status_code=exc.status_code, content={"detail": exc.detail, "code": code}, headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_response(_request: Request, exc: RequestValidationError):
        return JSONResponse(status_code=422, content={"detail": _validation_message(exc.errors())})

    for error, status_code, detail in (
        (NotFoundError, 404, ITEM_NOT_FOUND), (DuplicateError, 409, ITEM_CONFLICT), (IntegrityError, 422, CHANGES_INVALID),
    ):
        app.add_exception_handler(error, _database_error_response(status_code, detail))

    @app.exception_handler(DatabaseUnavailableError)
    async def database_unavailable_response(request: Request, exc: DatabaseUnavailableError):
        logging.getLogger(__name__).error(
            "Database unavailable: method=%s path=%s", request.method, request.url.path, exc_info=exc,
        )
        return JSONResponse(status_code=503, content={"detail": SERVICE_UNAVAILABLE})

    default_openapi = app.openapi
    app.openapi = lambda: app.openapi_schema or _document_error_responses(default_openapi())

    @app.exception_handler(ScanExtractionError)
    async def scan_failure_response(_request: Request, exc: ScanExtractionError):
        record_scan_failure(exc.failure["category"], exc.failure["stage"])
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail, "failure": exc.failure})

    from api.routers import auth, courses, users, rounds, stats, scan, scan_reports
    from api.scan_report_logging import protect_report_access_logs
    from services.scan_report_storage import configured_scan_report_store

    protect_report_access_logs()
    report_store = configured_scan_report_store()
    app.dependency_overrides[scan_reports.get_scan_report_store] = lambda: report_store

    app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
    app.include_router(courses.router, prefix="/api/courses", tags=["courses"])
    app.include_router(users.router, prefix="/api/users", tags=["users"])
    app.include_router(rounds.router, prefix="/api/rounds", tags=["rounds"])
    app.include_router(stats.router, prefix="/api/stats", tags=["stats"])
    app.include_router(scan.router, prefix="/api/scan", tags=["scan"])
    app.include_router(scan_reports.router, prefix="/api/scan", tags=["scan"])

    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    async def root_status(request: Request):
        if request.method == "HEAD":
            return Response(status_code=200)
        return JSONResponse(
            status_code=200,
            content={"status": "ok", "service": "backend"},
        )

    @app.api_route("/health", methods=["GET", "HEAD"], include_in_schema=False)
    @app.api_route("/api/health", methods=["GET", "HEAD"], include_in_schema=False)
    async def health(request: Request):
        include_db_probe = env_bool("HEALTHCHECK_INCLUDE_DB_PROBE", False)
        strict_db = env_bool("HEALTHCHECK_STRICT_DB", False)
        db_ready = bool(getattr(request.app.state, "db_manager", None))

        healthy = db_ready
        if include_db_probe and db_ready:
            healthy = await db.health_check()

        status_code = 503 if (strict_db and not healthy) else 200
        if request.method == "HEAD":
            return Response(status_code=status_code)
        return JSONResponse(
            status_code=status_code,
            content={"status": "ok" if healthy else "degraded", "database": healthy},
        )

    return app


app = create_app()
