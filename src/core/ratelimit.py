"""Oddiy "token bucket" cheklovchi (xotirada).

Serverless'da har bir Vercel instansiyasining o'z xotirasi bor, shuning uchun bu cheklov "instansiya ichida"
ishlaydi: bitta foydalanuvchining ketma-ket so'rovlari odatda bitta iliq instansiyaga tushadi, bu esa
spam/skriptlarni to'xtatishga yetadi. Firestore'ga yozib hisoblash bepul yozish limitini (20k/kun) yeb qo'yardi.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from src.core.names import CHANGE_LIMIT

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


# INCR + (birinchi marta) EXPIRE — bitta Lua buyrug'i: Upstash bepul rejasida 1 buyruq hisoblanadi (oldin 2 ta edi)
_INCR_LUA = "local c=redis.call('INCR',KEYS[1]) if c==1 then redis.call('EXPIRE',KEYS[1],ARGV[1]) end return c"


_fallback_logged = 0.0


def _log_fallback(exc: Exception) -> None:
    """Redis ishlamayotgani haqida daqiqasiga 1 marta log (bilmasdan lokal cheklovda qolib ketmaslik uchun)."""
    global _fallback_logged
    import logging
    if time.monotonic() - _fallback_logged > 60:
        _fallback_logged = time.monotonic()
        logging.getLogger(__name__).warning("Redis cheklovchi ishlamadi, lokal cheklovga qaytildi: %s: %s",
                                            type(exc).__name__, str(exc)[:160])


class DistributedLimiter:
    """Upstash Redis (REST) asosidagi taqsimlangan cheklovchi: barcha Vercel instansiyalari uchun yagona hisob.

    UPSTASH_REDIS_REST_URL/TOKEN berilmasa yoki Redis javob bermasa — xotiradagi (instansiya ichidagi)
    cheklovchiga qaytadi, shuning uchun hech qachon so'rovlarni to'xtatib qo'ymaydi.
    Fixed-window: kalit = nom + foydalanuvchi + vaqt oynasi raqami; INCR + EXPIRE bitta pipeline'da.
    """

    def __init__(self, name: str, capacity: int, per_seconds: int, transport=None, local_free: float = 0.4) -> None:
        # local_free: limitning shu ulushigacha (oddiy foydalanuvchi) Redis'ga bormasdan, lokal hisob bilan ruxsat beriladi.
        # Faol/shubhali trafik (ulushdan oshsa) — taqsimlangan hisob. Tezlik uchun: har so'rovda tarmoq chaqiruvi bo'lmaydi.
        self.name, self.capacity, self.per_seconds, self.local_free = name, capacity, per_seconds, local_free
        self.local = RateLimiter(capacity=capacity, per_seconds=per_seconds)
        self._transport = transport  # testlar uchun: callable(url, token, commands) -> list

    def _call(self, url: str, token: str, commands: list) -> list:
        if self._transport:
            return self._transport(url, token, commands)
        import json
        import urllib.request
        req = urllib.request.Request(f"{url}/pipeline", data=json.dumps(commands).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=1.5) as r:  # noqa: S310 — URL muhit o'zgaruvchisidan
            return json.loads(r.read())

    async def hit(self, key: str, now: float | None = None) -> bool:
        import asyncio
        from src.config import get_settings
        s = get_settings()
        if not (s.redis_url and s.redis_token):
            return self.local.hit(key)
        if not self.local.hit(key, now):
            return False                       # bu instansiyaning o'zida limitdan oshdi — Redis'siz rad etamiz
        b = self.local._buckets.get(key)
        if self.local_free > 0 and b is not None and b.tokens > self.capacity * (1 - self.local_free):
            return True                        # yengil trafik: tarmoq chaqiruvisiz ruxsat
        window = int((time.time() if now is None else now) // self.per_seconds)
        rkey = f"rl:{self.name}:{key}:{window}"
        try:
            res = await asyncio.to_thread(self._call, s.redis_url, s.redis_token,
                                          [["EVAL", _INCR_LUA, 1, rkey, self.per_seconds * 2]])
            return int(res[0]["result"]) <= self.capacity
        except Exception as e:  # noqa: BLE001 — Redis ishlamasa: lokal cheklov (yuqorida allaqachon hisoblangan)
            _log_fallback(e)
            return True

    def retry_after(self, key: str) -> int:
        return max(1, int(self.per_seconds - (time.time() % self.per_seconds)))


# ism o'zgartirish (bot va Mini App uchun umumiy): bir soatda 5 marta (core.names.CHANGE_LIMIT)
RENAMES = DistributedLimiter("rename", capacity=CHANGE_LIMIT, per_seconds=3600)
