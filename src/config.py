"""Muhit o'zgaruvchilarini o'qish. Bir marta o'qiladi va keshlanadi."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Settings:
    bot_token: str
    bot_username: str
    webhook_secret: str
    setup_key: str
    cron_secret: str
    public_url: str
    firebase_sa_b64: str
    super_admin_id: int
    tz_name: str

    @property
    def webapp_url(self) -> str:
        return f"{self.public_url.rstrip('/')}/webapp/"

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.tz_name)

    def webapp_route(self, route: str = "") -> str:
        """Mini App sahifasiga havola. Hash emas, query ishlatiladi (Telegram hash'ni o'zi band qiladi)."""
        return f"{self.webapp_url}?r={route}" if route else self.webapp_url

    def bot_link(self, payload: str) -> str:
        return f"https://t.me/{self.bot_username}?start={payload}"


def _int(name: str, default: int = 0) -> int:
    raw = os.environ.get(name, "").strip()
    try:
        return int(raw) if raw else default
    except ValueError:
        return default


def _public_url() -> str:
    """PUBLIC_URL berilmasa — Vercel avtomatik beradigan production domeni ishlatiladi."""
    url = os.environ.get("PUBLIC_URL", "").strip()
    if not url and os.environ.get("VERCEL_PROJECT_PRODUCTION_URL"):
        url = f"https://{os.environ['VERCEL_PROJECT_PRODUCTION_URL']}"
    return url.rstrip("/")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    env = os.environ.get
    return Settings(
        bot_token=env("BOT_TOKEN", ""),
        bot_username=env("BOT_USERNAME", "").lstrip("@"),
        webhook_secret=env("WEBHOOK_SECRET", ""),
        setup_key=env("SETUP_KEY", ""),
        cron_secret=env("CRON_SECRET", ""),
        public_url=_public_url(),
        firebase_sa_b64=env("FIREBASE_SERVICE_ACCOUNT_B64", ""),
        super_admin_id=_int("SUPER_ADMIN_ID"),
        tz_name=env("TZ_NAME", "Asia/Tashkent"),
    )
