"""Ilova marshrutlarini tekshirish uchun yordamchi: yangi FastAPI marshrutlarni «_IncludedRouter» ichiga o'raydi — tekis ro'yxatga yoyamiz."""
from __future__ import annotations

from fastapi.routing import APIRoute


def iter_routes(app):
    stack = list(getattr(app, "routes", []))
    while stack:
        r = stack.pop(0)
        inner = getattr(r, "original_router", None)
        if inner is not None:
            stack = list(inner.routes) + stack
        elif isinstance(r, APIRoute):
            yield r
        elif hasattr(r, "routes"):
            stack = list(r.routes) + stack


def api_routes(app) -> list[APIRoute]:
    return list(iter_routes(app))
