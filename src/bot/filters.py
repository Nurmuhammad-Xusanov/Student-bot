from aiogram import F

from src.bot.keyboards import MENU_BUTTONS

# FSM holatida kutilayotgan "oddiy matn": menyu tugmasi yoki /buyruq emas
TEXT_INPUT = F.text & ~F.text.in_(MENU_BUTTONS) & ~F.text.startswith("/")
