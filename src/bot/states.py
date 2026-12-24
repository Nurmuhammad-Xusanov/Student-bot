from aiogram.fsm.state import State, StatesGroup


class Reg(StatesGroup):
    name = State()


class SettingsSt(StatesGroup):
    name = State()


class AdminSt(StatesGroup):
    add_id = State()
    del_query = State()


class GroupSt(StatesGroup):
    name = State()


class TestSt(StatesGroup):
    assign = State()     # data: draft
    deadline = State()   # data: tid
    bonus = State()      # data: tid, uid


class FixSt(StatesGroup):
    collect = State()   # data: items
