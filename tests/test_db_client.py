"""Firestore klienti: uzoq jim turgandan keyin ulanish yangidan ochiladi (serverless "uxlash" muammosi)."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("BOT_TOKEN", "123456:TEST-token")


@pytest.fixture()
def fresh(monkeypatch):
    import src.db.client as c

    created: list = []

    class FakeClient:
        def __init__(self, **kw):
            self.closed = False
            created.append(self)

        @property
        def _firestore_api(self):
            outer = self
            return type("A", (), {"transport": type("T", (), {"close": staticmethod(lambda: setattr(outer, "closed", True))})()})()

    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", "127.0.0.1:1")
    monkeypatch.setattr(c, "Client", FakeClient)
    monkeypatch.setattr(c, "_db", None)
    monkeypatch.setattr(c, "_last_use", (0.0, 0.0))
    return c, created


def test_channel_options_shorten_dead_connection_detection():
    import src.db.client as c
    opts = dict(c._bc._DEFAULT_CHANNEL_OPTIONS)
    assert opts["grpc.keepalive_timeout_ms"] <= 3000 and opts["grpc.keepalive_time_ms"] <= 15000


def test_same_client_while_active_new_client_after_idle(fresh, monkeypatch):
    c, created = fresh
    clock = {"w": 1000.0, "m": 50.0}
    monkeypatch.setattr(c.time, "time", lambda: clock["w"])
    monkeypatch.setattr(c.time, "monotonic", lambda: clock["m"])
    a = c.db()
    clock["w"] += 30; clock["m"] += 30
    assert c.db() is a and len(created) == 1                      # faol — o'sha klient
    clock["w"] += c.IDLE_RESET_S + 5; clock["m"] += 1               # devor soati sakradi (monotonic to'xtab qolgan)
    b = c.db()
    assert b is not a and len(created) == 2 and a.closed is True   # eski ulanish yopildi, yangisi ochildi
    clock["w"] += 1; clock["m"] += c.IDLE_RESET_S + 5               # monotonic sakradi (devor soati to'xtagan)
    assert c.db() is not b and len(created) == 3


def test_no_reset_for_short_pauses(fresh, monkeypatch):
    c, created = fresh
    clock = {"w": 10.0, "m": 10.0}
    monkeypatch.setattr(c.time, "time", lambda: clock["w"])
    monkeypatch.setattr(c.time, "monotonic", lambda: clock["m"])
    c.db()
    for _ in range(20):
        clock["w"] += 60; clock["m"] += 60                          # har daqiqa so'rov — hech qachon qayta yaratilmasin
        c.db()
    assert len(created) == 1
