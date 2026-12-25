"""Перевірки чистої логіки (core.py). Запуск:  python -m pytest test_core.py"""
from pathlib import Path

import pytest

import lang
from core import (BATTERY, CHARGING, DRAINING, IDLE, ErrorLimiter, PowerTracker, classify_power,
                  cut_log_tail, error_key, power_message, power_tip, tray_icon)


@pytest.fixture(autouse=True)
def ukrainian():
    """Ці перевірки звіряють українські тексти, тож не залежимо від мови Windows."""
    before = lang._current
    lang.set_lang("uk")
    yield
    lang.set_lang(before)


def bat(online=True, charging=False, charge=0, discharge=0, discharging=None):
    if discharging is None:
        discharging = discharge > 0
    return {"online": online, "charging": charging, "discharging": discharging,
            "charge_mw": charge, "discharge_mw": discharge, "remaining_mwh": 50000, "voltage_mv": 15000}


ON_BATTERY = bat(online=False, discharge=15000)
CHARGING_43W = bat(charging=True, charge=43000)
STALE = bat(online=True, charging=False, discharge=15000)      # живлення вже є, а цифри ще «від батареї»
GAME_DRAIN = bat(online=True, charging=False, discharge=22000)  # блок 65 Вт, ноут тягне більше
FULL = bat(online=True, charging=False)


def run(tracker, frames):
    """frames: [(секунда, bat)] → список подій (секунда, старий, новий)."""
    out = []
    for t, b in frames:
        ev = tracker.update(b, t)
        if ev:
            out.append((t, *ev))
    return out


def test_classify():
    assert classify_power(None) is None
    assert classify_power(ON_BATTERY) == BATTERY
    assert classify_power(CHARGING_43W) == CHARGING
    assert classify_power(GAME_DRAIN) == DRAINING
    assert classify_power(FULL) == IDLE
    assert classify_power(bat(discharge=1000)) == IDLE          # менше 3 Вт — шум
    assert classify_power(bat(charging=True, charge=0)) == IDLE


def test_plug_in_with_firmware_lag_has_no_false_alarm():
    """Перші 4 с після підключення цифри ще «від батареї» — це не має стати «не встигає»."""
    tr = PowerTracker(ON_BATTERY)
    frames = [(t, STALE) for t in range(1, 5)] + [(t, CHARGING_43W) for t in range(5, 15)]
    ev = run(tr, frames)
    assert [(o, n) for _, o, n in ev] == [(BATTERY, CHARGING)]
    assert ev[0][0] <= 10


def test_unplug_is_reported_after_settle():
    tr = PowerTracker(CHARGING_43W)
    ev = run(tr, [(t, ON_BATTERY) for t in range(1, 8)])
    assert [(o, n) for _, o, n in ev] == [(CHARGING, BATTERY)]
    assert ev[0][0] == 5          # 1 с — початок відліку, +4 с стабільності


def test_weak_charger_under_load_is_reported():
    """Головний баг: блок 65 Вт, ноут тягне більше → «не встигає», а не «вже повна»."""
    tr = PowerTracker(CHARGING_43W)
    ev = run(tr, [(t, GAME_DRAIN) for t in range(1, 15)])
    assert [(o, n) for _, o, n in ev] == [(CHARGING, DRAINING)]
    assert ev[0][0] == 11


def test_short_load_spike_is_ignored():
    tr = PowerTracker(CHARGING_43W)
    frames = [(t, GAME_DRAIN) for t in range(1, 6)] + [(t, CHARGING_43W) for t in range(6, 30)]
    assert run(tr, frames) == []


def test_recovery_after_load_drops():
    tr = PowerTracker(GAME_DRAIN)
    ev = run(tr, [(t, CHARGING_43W) for t in range(1, 15)])
    assert [(o, n) for _, o, n in ev] == [(DRAINING, CHARGING)]


def test_no_battery_data_is_ignored_and_first_reading_is_silent():
    tr = PowerTracker(None)
    assert tr.update(None, 1) is None
    assert tr.update(CHARGING_43W, 2) is None
    assert tr.state == CHARGING
    assert tr.update(None, 3) is None
    assert tr.state == CHARGING


def test_flapping_does_not_emit():
    tr = PowerTracker(CHARGING_43W)
    frames = [(t, ON_BATTERY if t % 2 else CHARGING_43W) for t in range(1, 40)]
    assert run(tr, frames) == []


@pytest.mark.parametrize("code", lang.LANGS)
def test_messages_fit_windows_limits_and_flag_the_warning(code):
    lang.set_lang(code)
    pairs = [(BATTERY, CHARGING), (DRAINING, CHARGING), (IDLE, CHARGING), (CHARGING, BATTERY),
             (CHARGING, DRAINING), (BATTERY, DRAINING), (DRAINING, IDLE), (BATTERY, IDLE)]
    for old, new in pairs:
        b = {"BATTERY": ON_BATTERY, "CHARGING": CHARGING_43W, "DRAINING": GAME_DRAIN, "IDLE": FULL}[new.upper()]
        title, body, warn = power_message(old, new, b)
        assert 0 < len(title) <= 63 and 0 < len(body) <= 255
        assert warn == (new == DRAINING)


def test_message_texts():
    title, body, _ = power_message(CHARGING, DRAINING, GAME_DRAIN)
    assert "22.0" in body and "не встигає" in title
    assert "повна" in power_message(BATTERY, IDLE, FULL)[1]


def test_charging_stops_under_load_or_when_full():
    """Із журналу 2026-12-19, блок 65 Вт і гра: charging=True, а в батарею 0 Вт."""
    busy = bat(charging=True, charge=0)
    assert classify_power(busy) == IDLE
    title, body, warn = power_message(CHARGING, IDLE, busy)
    assert "перестала" in title and "ноут" in body and "повна" not in body and not warn
    title, body, warn = power_message(CHARGING, IDLE, FULL)
    assert "перестала" in title and "повна" in body and not warn


def test_tip_lines():
    assert "43" in power_tip(CHARGING_43W)
    assert "22" in power_tip(GAME_DRAIN) and "не встигає" in power_tip(GAME_DRAIN)
    assert "15" in power_tip(ON_BATTERY)
    assert power_tip(None) == ""


def test_error_limiter():
    lim = ErrorLimiter(window=60)
    assert lim.check("E", 0) == (True, 0)
    for t in (1, 2, 3):
        assert lim.check("E", t) == (False, 0)
    assert lim.check("other", 4) == (True, 0)
    assert lim.check("E", 61) == (True, 3)       # через хвилину: пишемо й кажемо, скільки пропущено
    assert lim.check("E", 62) == (False, 0)


def test_error_limiter_does_not_grow_forever():
    lim = ErrorLimiter(max_keys=10)
    for i in range(50):
        lim.check(f"e{i}", i)
    assert len(lim.last) <= 11


def test_error_key_and_log_cut():
    tb = "Traceback (most recent call last):\n  File x\npywintypes.error: (5, 'x', 'Access')\n"
    assert error_key(tb) == "pywintypes.error: (5, 'x', 'Access')"
    assert error_key("") == "?"
    assert cut_log_tail(b"rtial line\nfull line 1\nfull line 2\n") == b"full line 1\nfull line 2\n"
    assert cut_log_tail("кінець\nрядок\n".encode()) == "рядок\n".encode()
    assert cut_log_tail(b"no newline") == b""


@pytest.mark.parametrize("power, slow, plugged_at, icon", [
    (BATTERY, False, None, "usbpeek.ico"),
    (IDLE, False, None, "usbpeek.ico"),
    (None, False, None, "usbpeek.ico"),          # настільний ПК без батареї
    (CHARGING, False, None, "charge.ico"),
    (CHARGING, False, 98, "plug.ico"),           # щойно підключили пристрій: 2 секунди тому
    (CHARGING, False, 90, "charge.ico"),         # минуло 10 секунд: зелений уже згас
    (BATTERY, False, 200, "usbpeek.ico"),        # годинник перевели назад: зелений не зависає
    (DRAINING, False, 98, "alert.ico"),
    (CHARGING, True, 98, "alert.ico"),
])
def test_tray_icon(power, slow, plugged_at, icon):
    assert tray_icon(power, slow, plugged_at, now=100) == icon


def test_every_tray_icon_is_shipped():
    """Значок стану має лежати поруч із програмою і потрапляти в .exe."""
    root = Path(__file__).parent
    build = (root / "tools" / "build_exe.py").read_text(encoding="utf-8")
    for name in ("usbpeek.ico", "plug.ico", "charge.ico", "alert.ico"):
        assert (root / name).exists() and f'"{name}"' in build
