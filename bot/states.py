"""FSM holatlari."""

from aiogram.fsm.state import State, StatesGroup


class LoginForm(StatesGroup):
    contact = State()  # saytga kirish: kontakt kutilmoqda


class RequestForm(StatesGroup):
    vin = State()
    vehicle = State()
    parts = State()
    contact = State()
    region = State()
    confirm = State()


class ManagerForm(StatesGroup):
    needs_info = State()  # mijozga yuboriladigan aniqlashtirish matni
