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
    redis_url: str = ""
    redis_token: str = ""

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
        # Upstash'ni to'g'ridan-to'g'ri yoki Vercel Marketplace (KV_REST_API_*) orqali ulash mumkin
        redis_url=(env("UPSTASH_REDIS_REST_URL") or env("KV_REST_API_URL", "")).rstrip("/"),
        redis_token=env("UPSTASH_REDIS_REST_TOKEN") or env("KV_REST_API_TOKEN", ""),
    )


# .env.example dagi namunaviy qiymatlar — productionda bularning birortasi ishlatilsa, ilova ishga tushmaydi
EXAMPLE_DEFAULTS = {"change-me-random", "change-me-random-32-chars", "123456:ABC-your-token",
                    "base64-of-service-account-json", "change-me", "secret", "test", "dev"}
MIN_SECRET_LEN = 24


def weak_secrets(s: Settings) -> list[str]:
    """Zaif yoki namunaviy maxfiy qiymatlar ro'yxati (nomlari). Bo'sh ro'yxat — hammasi yaxshi."""
    bad = []
    for name, value in (("WEBHOOK_SECRET", s.webhook_secret), ("SETUP_KEY", s.setup_key),
                        ("CRON_SECRET", s.cron_secret)):
        v = (value or "").strip()
        if len(v) < MIN_SECRET_LEN or v.lower() in EXAMPLE_DEFAULTS or "change-me" in v.lower():
            bad.append(name)
    if len({s.webhook_secret, s.setup_key, s.cron_secret}) < 3:
        bad.append("WEBHOOK_SECRET/SETUP_KEY/CRON_SECRET bir xil")
    if ":" not in (s.bot_token or "") or "ABC-your-token" in (s.bot_token or ""):
        bad.append("BOT_TOKEN")
    if not s.firebase_sa_b64 or s.firebase_sa_b64 == "base64-of-service-account-json":
        bad.append("FIREBASE_SERVICE_ACCOUNT_B64")
    if not s.super_admin_id:
        bad.append("SUPER_ADMIN_ID")
    return bad


def enforce_production_secrets(s: Settings | None = None, env: str | None = None) -> None:
    """Vercel production'da zaif/namunaviy kalit bo'lsa — ilova ataylab ishga tushmaydi (fail hard)."""
    env = env if env is not None else os.environ.get("VERCEL_ENV", "")
    if env != "production":
        return
    bad = weak_secrets(s or get_settings())
    if bad:
        raise RuntimeError("Xavfsizlik: zaif yoki namunaviy maxfiy qiymatlar — " + ", ".join(bad)
                           + ". Vercel Environment Variables'da kuchli (>=24 belgi) tasodifiy qiymat qo'ying.")
