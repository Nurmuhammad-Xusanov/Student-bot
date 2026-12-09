"""aiogram FSM holatini Firestore'da saqlash (serverless'da MemoryStorage har so'rovda yo'qoladi).

Tejamkorlik: bitta update davomida (fsm_scope ichida) hujjat bir marta o'qiladi — filtrlar `get_state`ni qayta-qayta
chaqirsa ham; o'zgarmagan yoki bo'sh holatni yozish tashlab yuboriladi (menyu tugmalari `state.clear()` chaqiradi)."""
from __future__ import annotations

import contextlib
import contextvars
from typing import Any, Iterator, Mapping

from aiogram.fsm.state import State
from aiogram.fsm.storage.base import BaseStorage, StateType, StorageKey

from src.db import repo

_scope: contextvars.ContextVar[dict | None] = contextvars.ContextVar("fsm_scope", default=None)


@contextlib.contextmanager
def fsm_scope() -> Iterator[None]:
    """Bitta update uchun xotira: shu doira ichida har bir FSM hujjati faqat bir marta o'qiladi."""
    token = _scope.set({})
    try:
        yield
    finally:
        _scope.reset(token)


def _doc_id(key: StorageKey) -> str:
    parts = [str(key.bot_id), str(key.chat_id), str(key.user_id)]
    if key.thread_id:
        parts.append(str(key.thread_id))
    if key.destiny != "default":
        parts.append(key.destiny)
    return ":".join(parts)


async def _load(doc_id: str) -> dict:
    memo = _scope.get()
    if memo is not None and doc_id in memo:
        return memo[doc_id]
    doc = await repo.fsm_get(doc_id)
    if memo is not None:
        memo[doc_id] = doc
    return doc


async def _save(doc_id: str, field: str, value: Any, empty: Any) -> None:
    cur = await _load(doc_id)
    if cur.get(field, empty) == value or (not cur and value == empty):
        return   # allaqachon shunday yoki hujjat yo'q va bo'sh qiymat yozilmoqchi — yozishning keragi yo'q
    await repo.fsm_set(doc_id, {field: value})
    memo = _scope.get()
    if memo is not None:
        memo[doc_id] = {**cur, field: value}


class FirestoreStorage(BaseStorage):
    async def set_state(self, key: StorageKey, state: StateType = None) -> None:
        value = state.state if isinstance(state, State) else state
        await _save(_doc_id(key), "state", value, None)

    async def get_state(self, key: StorageKey) -> str | None:
        return (await _load(_doc_id(key))).get("state")

    async def set_data(self, key: StorageKey, data: Mapping[str, Any]) -> None:
        await _save(_doc_id(key), "data", dict(data), {})

    async def get_data(self, key: StorageKey) -> dict[str, Any]:
        return dict((await _load(_doc_id(key))).get("data") or {})

    async def close(self) -> None:
        pass
