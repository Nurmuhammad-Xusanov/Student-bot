"""Oddiy "token bucket" cheklovchi (xotirada).

Serverless'da har bir Vercel instansiyasining o'z xotirasi bor, shuning uchun bu cheklov "instansiya ichida"
ishlaydi: bitta foydalanuvchining ketma-ket so'rovlari odatda bitta iliq instansiyaga tushadi, bu esa
spam/skriptlarni to'xtatishga yetadi. Firestore'ga yozib hisoblash bepul yozish limitini (20k/kun) yeb qo'yardi.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

MAX_KEYS = 20_000


@dataclass
class Bucket:
    tokens: float
    ts: float


@dataclass
class RateLimiter:
    capacity: int            # bir zumda ruxsat etilgan so'rovlar
    per_seconds: float       # shu vaqtda to'liq tiklanadi
    _buckets: dict[str, Bucket] = field(default_factory=dict)

    def hit(self, key: str, now: float | None = None) -> bool:
        """True — ruxsat; False — limitdan oshdi."""
        now = time.monotonic() if now is None else now
        rate = self.capacity / self.per_seconds
        b = self._buckets.get(key)
        if b is None:
            if len(self._buckets) >= MAX_KEYS:
                self._prune(now)
            b = self._buckets[key] = Bucket(self.capacity, now)
        b.tokens = min(self.capacity, b.tokens + (now - b.ts) * rate)
        b.ts = now
        if b.tokens < 1:
            return False
        b.tokens -= 1
        return True

    def retry_after(self, key: str) -> int:
        b = self._buckets.get(key)
        if not b:
            return 0
        return max(1, int((1 - b.tokens) * self.per_seconds / self.capacity) + 1)

    def _prune(self, now: float) -> None:
        full = [k for k, b in self._buckets.items() if now - b.ts > self.per_seconds]
        for k in full:
            del self._buckets[k]
        if len(self._buckets) >= MAX_KEYS:  # baribir to'la — eng eskilarini tashlash
            for k in sorted(self._buckets, key=lambda k: self._buckets[k].ts)[: MAX_KEYS // 2]:
                del self._buckets[k]
