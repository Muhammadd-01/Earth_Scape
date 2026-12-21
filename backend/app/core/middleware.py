"""Request metrics, rate limiting, security headers, audit logging and error-event capture."""
from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from .config import get_settings
from .db import get_db, utcnow


@dataclass
class RequestSample:
    at: float
    method: str
    route: str
    status: int
    duration_ms: float


class MetricsRegistry:
    """In-memory ring buffer of recent requests; snapshots are persisted by the monitoring service."""

    def __init__(self, size: int = 20000) -> None:
        self.samples: deque[RequestSample] = deque(maxlen=size)
        self.total_requests = 0
        self.total_errors = 0
        self.started_at = time.time()

    def record(self, sample: RequestSample) -> None:
        self.samples.append(sample)
        self.total_requests += 1
        if sample.status >= 500:
            self.total_errors += 1

    def summary(self, window_seconds: int = 3600) -> dict[str, Any]:
        cutoff = time.time() - window_seconds
        recent = [s for s in self.samples if s.at >= cutoff]
        by_route: dict[str, list[RequestSample]] = defaultdict(list)
        for s in recent:
            by_route[f"{s.method} {s.route}"].append(s)

        def pct(values: list[float], p: float) -> float:
            if not values:
                return 0.0
            v = sorted(values)
            return round(v[min(len(v) - 1, int(p * (len(v) - 1)))], 2)

        durations = [s.duration_ms for s in recent]
        routes = []
        for key, items in by_route.items():
            d = [i.duration_ms for i in items]
            routes.append({"route": key, "count": len(items), "errors": sum(1 for i in items if i.status >= 400),
                           "p50_ms": pct(d, 0.5), "p95_ms": pct(d, 0.95), "avg_ms": round(sum(d) / len(d), 2)})
        routes.sort(key=lambda r: r["count"], reverse=True)
        return {
            "window_seconds": window_seconds,
            "requests": len(recent),
            "failed_requests": sum(1 for s in recent if s.status >= 500),
            "client_errors": sum(1 for s in recent if 400 <= s.status < 500),
            "avg_ms": round(sum(durations) / len(durations), 2) if durations else 0.0,
            "p50_ms": pct(durations, 0.5),
            "p95_ms": pct(durations, 0.95),
            "routes": routes[:25],
            "total_requests_since_start": self.total_requests,
            "total_server_errors_since_start": self.total_errors,
            "uptime_seconds": round(time.time() - self.started_at),
        }


metrics = MetricsRegistry()


class RateLimiter:
    def __init__(self) -> None:
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, limit: int, window: float = 60.0) -> bool:
        now = time.time()
        q = self.hits[key]
        while q and q[0] < now - window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True


rate_limiter = RateLimiter()
AUTH_LIMITED = ("/api/auth/login", "/api/auth/register", "/api/auth/forgot-password", "/api/auth/reset-password")
MUTATING = {"POST", "PUT", "PATCH", "DELETE"}


def _same_site(origin: str, request: Request, allowed: list[str]) -> bool:
    if origin in allowed:
        return True
    host = request.headers.get("host", "")
    try:
        parsed = urlsplit(origin)
    except ValueError:
        return False
    return bool(host) and parsed.netloc == host and parsed.scheme in ("http", "https")


def _secure(response, path: str, s) -> Any:
    """Security headers on every response."""
    h = response.headers
    h["X-Content-Type-Options"] = "nosniff"
    h["X-Frame-Options"] = "DENY"
    h["Referrer-Policy"] = "strict-origin-when-cross-origin"
    h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()"
    h["Cross-Origin-Opener-Policy"] = "same-origin"
    h["Cross-Origin-Resource-Policy"] = "same-origin"
    if path.startswith("/api"):
        # API responses carry personal and restricted data: never cache them, never render them as a page.
        h["Cache-Control"] = "no-store"
        h["Pragma"] = "no-cache"
        h["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    if s.cookie_secure:
        h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


class AppMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        s = get_settings()
        ip = request.client.host if request.client else "unknown"
        path = request.url.path
        # Cross-site request protection: a state-changing request that carries an Origin header must come from
        # this site (its own host) or a configured front-end origin. Blocks CSRF against the refresh cookie.
        if request.method in MUTATING and path.startswith("/api"):
            origin = request.headers.get("origin")
            if origin and origin != "null" and not _same_site(origin, request, s.cors_origins):
                return _secure(JSONResponse({"detail": "This request was blocked because it came from another website."},
                                            status_code=403), path, s)
            if origin == "null":
                return _secure(JSONResponse({"detail": "This request was blocked because it came from another website."},
                                            status_code=403), path, s)
            # Body size cap for everything except multipart file uploads.
            ctype = request.headers.get("content-type", "")
            length = request.headers.get("content-length")
            if not ctype.startswith("multipart/form-data") and length and length.isdigit() \
                    and int(length) > s.max_json_body_kb * 1024:
                return _secure(JSONResponse({"detail": "The request is too large."}, status_code=413), path, s)
        if s.environment != "test":
            limit = s.rate_limit_auth_per_minute if path in AUTH_LIMITED else s.rate_limit_default_per_minute
            bucket = f"{ip}:{path}" if path in AUTH_LIMITED else ip
            if not rate_limiter.allow(bucket, limit):
                return _secure(JSONResponse({"detail": "Too many requests, slow down."}, status_code=429,
                                            headers={"Retry-After": "60"}), path, s)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logging.getLogger("earthscape").exception("Unhandled error on %s %s", request.method, path)
            response = JSONResponse({"detail": "Internal server error"}, status_code=500)
        duration = (time.perf_counter() - start) * 1000
        route = request.scope.get("route")
        route_path = getattr(route, "path", path)
        if path.startswith("/api"):
            metrics.record(RequestSample(time.time(), request.method, route_path, response.status_code, duration))
        _secure(response, path, s)
        response.headers["X-Response-Time-ms"] = f"{duration:.1f}"
        from ..services.cluster import INSTANCE_ID
        response.headers["X-Served-By"] = INSTANCE_ID  # shows which instance behind the load balancer answered
        user = getattr(request.state, "user", None)
        if request.method in MUTATING and path.startswith("/api") and response.status_code < 400 and user:
            try:
                await get_db().audit_logs.insert_one({
                    "at": utcnow(), "user_id": str(user["_id"]), "user_email": user["email"],
                    "method": request.method, "path": path, "route": route_path,
                    "status": response.status_code, "ip": ip,
                })
            except Exception:  # audit failures must be visible but must not break the request
                logging.getLogger("earthscape").exception("audit log write failed")
        return response


class MongoEventHandler(logging.Handler):
    """Persist WARNING+ log records as system events for the monitoring screen."""

    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self._buffer: list[dict] = []

    def emit(self, record: logging.LogRecord) -> None:
        self._buffer.append({
            "at": utcnow(), "level": record.levelname.lower(), "logger": record.name,
            "message": record.getMessage()[:2000],
            "exception": self.format(record).split("\n")[-1][:500] if record.exc_info else None,
        })
        if len(self._buffer) > 500:
            self._buffer = self._buffer[-500:]

    async def flush_to_db(self) -> None:
        if not self._buffer:
            return
        batch, self._buffer = self._buffer, []
        await get_db().system_events.insert_many(batch)


mongo_event_handler = MongoEventHandler()


async def record_event(level: str, message: str, **extra: Any) -> None:
    await get_db().system_events.insert_one({"at": utcnow(), "level": level, "logger": "earthscape.events",
                                             "message": message, **extra})
