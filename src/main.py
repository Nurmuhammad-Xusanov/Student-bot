from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.config import enforce_production_secrets
from src.web import routes_admin, routes_groups, routes_mcp, routes_parent, routes_tests, routes_webhook
from src.web.limits import RateLimitMiddleware

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger(__name__)


def create_app() -> FastAPI:
    enforce_production_secrets()
    app = FastAPI(title="Test bot API", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(RateLimitMiddleware)
    app.include_router(routes_webhook.router)
    app.include_router(routes_tests.router)
    app.include_router(routes_groups.router)
    app.include_router(routes_admin.router)
    app.include_router(routes_parent.router)
    app.include_router(routes_mcp.router)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error on %s", request.url.path)
        return JSONResponse({"detail": "Serverda xatolik. Birozdan keyin qayta urinib ko'ring."}, status_code=500)

    return app


app = create_app()
