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
import threading
import time
from typing import Any, Callable, TypeVar

from google.cloud import firestore
from google.cloud.firestore import Client
from google.cloud.firestore_v1 import base_client as _bc
from google.oauth2 import service_account

from src.config import get_settings

T = TypeVar("T")

# Serverless'da funksiya "uxlatilganda" Firestore bilan ochiq gRPC ulanishi o'lik bo'lib qoladi. Standart sozlamada
# (keepalive_timeout=20 s) uyg'ongach birinchi so'rov 10–20 soniya osilib qoladi. Shuning uchun:
#  1) o'lik ulanishni 2 soniyada aniqlaymiz;
#  2) uzoq (IDLE_RESET_S) jim turgandan keyin klientni yangidan yaratamiz — eski ulanishga umuman tegmaymiz.
_bc._DEFAULT_CHANNEL_OPTIONS[:] = [("grpc.keepalive_time_ms", 10000), ("grpc.keepalive_timeout_ms", 2000),
                                   *_bc._GRPC_MSG_SIZE_OPTIONS]
IDLE_RESET_S = 120

_db: Client | None = None
_creds = None            # token keshi saqlansin: klient qayta yaratilganda yangi token so'ramaymiz
_last_use = (0.0, 0.0)   # (wall-clock, monotonic): zamonaviy "uxlatish" soatni to'xtatishi ham, o'tkazib yuborishi ham mumkin
_lock = threading.Lock()
_inflight = 0            # hozir bajarilayotgan @aio amallari soni (uzoq amal ulanishi o'rtasida yopib yuborilmasin)


def _idle_gap(now_wall: float, now_mono: float) -> float:
    return max(now_wall - _last_use[0], now_mono - _last_use[1])


def _close(client: Client | None) -> None:
    try:
        if client is not None:
            client._firestore_api.transport.close()
    except Exception:  # noqa: BLE001 — eski ulanish allaqachon o'lik bo'lishi mumkin
        pass


def db() -> Client:
    global _db, _creds, _last_use
    with _lock:
        now = (time.time(), time.monotonic())
        if _db is not None and _idle_gap(*now) > IDLE_RESET_S and _inflight <= 1:   # 1 — shu chaqiruvning o'zi
            old, _db = _db, None
            _close(old)
        _last_use = now
        if _db is not None:
            return _db
        if os.environ.get("FIRESTORE_EMULATOR_HOST"):
            # Lokal sinov: `firebase emulators:start --only firestore`
            _db = Client(project=os.environ.get("GCLOUD_PROJECT", "demo-testbot"))
            return _db
        raw = get_settings().firebase_sa_b64
        if not raw:
            raise RuntimeError("FIREBASE_SERVICE_ACCOUNT_B64 o'rnatilmagan")
        info = json.loads(base64.b64decode(raw))
        if _creds is None:
            _creds = service_account.Credentials.from_service_account_info(
                info, scopes=["https://www.googleapis.com/auth/datastore"])
        _db = Client(project=info["project_id"], credentials=_creds)
        return _db


def aio(fn: Callable[..., T]) -> Callable[..., "asyncio.Future[T]"]:
    """Sinxron Firestore funksiyasini async qiladi (thread'da bajaradi)."""

    @functools.wraps(fn)
    async def wrapper(*args: Any, **kwargs: Any) -> T:
        global _inflight, _last_use
        with _lock:
            _inflight += 1
        try:
            return await asyncio.to_thread(fn, *args, **kwargs)
        finally:
            with _lock:
                _inflight -= 1
                _last_use = (time.time(), time.monotonic())   # uzoq amal tugagach "bo'sh turish" qaytadan sanaladi

    return wrapper


SERVER_TIMESTAMP = firestore.SERVER_TIMESTAMP
Increment = firestore.Increment
ArrayUnion = firestore.ArrayUnion
ArrayRemove = firestore.ArrayRemove
DELETE_FIELD = firestore.DELETE_FIELD
transactional = firestore.transactional
