"""Botning Telegram profilini (tavsif, qisqa tavsif, buyruqlar, menyu tugmasi) production'ga qo'llaydi.

    set -a && . ./.env && set +a && PUBLIC_URL=https://<domen> .venv/bin/python scripts/setup_bot_profile.py
Profil rasmi Bot API orqali o'rnatilmaydi (BotFather: /setuserpic) — assets/bot/ ichidagi PNG'ni yuklang.
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.bot.loader import bot_session  # noqa: E402
from src.services import bot_profile  # noqa: E402


async def main() -> None:
    bad = bot_profile.problems()
    if bad:
        sys.exit("Profil matni chegaradan oshgan: " + "; ".join(bad))
    async with bot_session() as bot:
        print(await bot_profile.apply_bot_profile(bot))
        me = await bot.get_me()
        print("OK:", "@" + me.username)


asyncio.run(main())
