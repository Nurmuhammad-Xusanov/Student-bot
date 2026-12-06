"""Mini App API uchun so'rovlar cheklovi (Firestore kunlik bepul limitini himoya qilish)."""
from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from src.config import get_settings
from src.core.ratelimit import RateLimiter
from src.web.auth import InitDataError, validate_init_data

GENERAL = RateLimiter(capacity=60, per_seconds=60)
HEAVY = RateLimiter(capacity=15, per_seconds=60)
UNAUTH = RateLimiter(capacity=20, per_seconds=60)

SKIP = ("/api/webhook", "/api/cron/", "/api/health", "/api/set-webhook")
HEAVY_PARTS = ("/students/", "/matrix", "/export", "/results", "/import", "/finish", "/broadcast")


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() or (request.client.host if request.client else "?")


def limiter_key(request: Request) -> tuple[str, bool]:
    """(kalit, imzo to'g'rimi). Imzolangan initData bo'lsa — foydalanuvchi ID, aks holda IP."""
    raw = request.headers.get("x-telegram-init-data", "")
    if raw:
        try:
            return f"u{validate_init_data(raw, get_settings().bot_token)['id']}", True
        except InitDataError:
            pass
    return f"ip{client_ip(request)}", False


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if not path.startswith("/api/") or path.startswith(SKIP):
            return await call_next(request)
        key, authed = limiter_key(request)
        heavy = any(p in path for p in HEAVY_PARTS) or path.endswith("/search")
        checks = [(GENERAL if authed else UNAUTH, key)] + ([(HEAVY, key)] if heavy else [])
        for lim, k in checks:
            if not lim.hit(k):
                wait = lim.retry_after(k)
                return JSONResponse({"detail": f"Juda ko'p so'rov. {wait} soniyadan keyin qayta urinib ko'ring."},
                                    status_code=429, headers={"Retry-After": str(wait)})
        return await call_next(request)
