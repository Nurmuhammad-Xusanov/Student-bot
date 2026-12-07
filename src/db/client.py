"""Firestore klienti.

Sinxron klient ishlatiladi va `aio()` orqali thread'da chaqiriladi: async gRPC kanali
event-loop'ga bog'lanib qoladi, serverless muhitda loop almashsa xato beradi.
"""
from __future__ import annotations

import asyncio
import base64
import functools
import json
import os
from typing import Any, Callable, TypeVar

from google.cloud import firestore
from google.cloud.firestore import Client
from google.oauth2 import service_account

from src.config import get_settings

T = TypeVar("T")

_db: Client | None = None


def db() -> Client:
    global _db
    if _db is None and os.environ.get("FIRESTORE_EMULATOR_HOST"):
        # Lokal sinov: `firebase emulators:start --only firestore`
        _db = Client(project=os.environ.get("GCLOUD_PROJECT", "demo-testbot"))
    if _db is None:
        raw = get_settings().firebase_sa_b64
        if not raw:
            raise RuntimeError("FIREBASE_SERVICE_ACCOUNT_B64 o'rnatilmagan")
        info = json.loads(base64.b64decode(raw))
        # firebase-admin kerak emas (og'ir paket, sovuq ishga tushishni sekinlashtiradi) — to'g'ridan-to'g'ri Firestore klienti
        creds = service_account.Credentials.from_service_account_info(
            info, scopes=["https://www.googleapis.com/auth/datastore"])
        _db = Client(project=info["project_id"], credentials=creds)
    return _db


def aio(fn: Callable[..., T]) -> Callable[..., "asyncio.Future[T]"]:
    """Sinxron Firestore funksiyasini async qiladi (thread'da bajaradi)."""

    @functools.wraps(fn)
    async def wrapper(*args: Any, **kwargs: Any) -> T:
        return await asyncio.to_thread(fn, *args, **kwargs)

    return wrapper


SERVER_TIMESTAMP = firestore.SERVER_TIMESTAMP
Increment = firestore.Increment
ArrayUnion = firestore.ArrayUnion
ArrayRemove = firestore.ArrayRemove
DELETE_FIELD = firestore.DELETE_FIELD
transactional = firestore.transactional
