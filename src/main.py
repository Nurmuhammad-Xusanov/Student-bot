from __future__ import annotations

import logging
import re

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from src.config import enforce_production_secrets
from src.web import routes_admin, routes_groups, routes_mcp, routes_tests, routes_webhook
from src.web.limits import RateLimitMiddleware

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger(__name__)

_RESERVED_ID = re.compile(r"\.\.?|__.*__")   # Firestore hujjat ID'si bo'la olmaydi — so'rov bazada 500 bilan yiqilardi


def create_app() -> FastAPI:
    enforce_production_secrets()
    app = FastAPI(title="Test bot API", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(RateLimitMiddleware)

    @app.middleware("http")
    async def reserved_ids(request: Request, call_next):
        if any(_RESERVED_ID.fullmatch(part) for part in request.url.path.split("/")):
            return JSONResponse({"detail": "Topilmadi."}, status_code=404)
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Yuborilgan qiymatni qaytarmaymiz (NaN javobni JSON'ga aylantirishda 500 berardi)
        return JSONResponse({"detail": [{"loc": list(e.get("loc", [])), "msg": e.get("msg", ""), "type": e.get("type", "")}
                                        for e in exc.errors()]}, status_code=422)

    app.include_router(routes_webhook.router)
    app.include_router(routes_tests.router)
    app.include_router(routes_groups.router)
    app.include_router(routes_admin.router)
    app.include_router(routes_mcp.router)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error on %s", request.url.path)
        return JSONResponse({"detail": "Serverda xatolik. Birozdan keyin qayta urinib ko'ring."}, status_code=500)

    return app


app = create_app()
