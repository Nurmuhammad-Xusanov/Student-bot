"""aiogram FSM holatini Firestore'da saqlash (serverless'da MemoryStorage har so'rovda yo'qoladi)."""
from __future__ import annotations

from typing import Any, Mapping

from aiogram.fsm.state import State
from aiogram.fsm.storage.base import BaseStorage, StateType, StorageKey

from src.db import repo


def _doc_id(key: StorageKey) -> str:
    parts = [str(key.bot_id), str(key.chat_id), str(key.user_id)]
    if key.thread_id:
        parts.append(str(key.thread_id))
    if key.destiny != "default":
        parts.append(key.destiny)
    return ":".join(parts)


class FirestoreStorage(BaseStorage):
    async def set_state(self, key: StorageKey, state: StateType = None) -> None:
        value = state.state if isinstance(state, State) else state
        await repo.fsm_set(_doc_id(key), {"state": value})

    async def get_state(self, key: StorageKey) -> str | None:
        return (await repo.fsm_get(_doc_id(key))).get("state")

    async def set_data(self, key: StorageKey, data: Mapping[str, Any]) -> None:
        await repo.fsm_set(_doc_id(key), {"data": dict(data)})

    async def get_data(self, key: StorageKey) -> dict[str, Any]:
        return dict((await repo.fsm_get(_doc_id(key))).get("data") or {})

    async def close(self) -> None:
        pass
