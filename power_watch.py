"""
usbpeek / power_watch.py
Крок 1: стежимо за зарядкою на Windows.

Що робить:
- раз на секунду читає BatteryStatus з WMI (той самий, що ми дивились у PowerShell);
- про зміни стану (підключили / відʼєднали зарядку, зарядка не встигає) повідомляє
  так само, як трей-аплікація: стан підтверджується кілька секунд (див. core.py);
- кожні 5 секунд друкує поточні цифри.

Запуск (у середовищі .venv):  python power_watch.py
Зупинка: Ctrl+C
"""

import time
from datetime import datetime

import wmi  # бібліотека для запитів до WMI (Windows Management Instrumentation)

from core import (BATTERY, CHARGING, DRAINING, IDLE, PowerTracker, classify_power,
                  power_message, watts)
from lang import t

POLL_SECONDS = 1      # як часто опитуємо батарею
REPORT_EVERY = 5      # як часто друкуємо поточні цифри


def read_battery(conn):
    """Повертає словник зі станом першої батареї або None, якщо батареї не знайдено."""
    items = conn.BatteryStatus()
    if not items:
        return None
    b = items[0]
    return {
        "online": bool(b.PowerOnline),          # чи підключене живлення
        "charging": bool(b.Charging),           # чи йде заряд у батарею
        "discharging": bool(b.Discharging),     # чи батарея віддає енергію (навіть коли живлення є)
        "charge_mw": b.ChargeRate or 0,         # мВт у батарею
        "discharge_mw": b.DischargeRate or 0,   # мВт споживання від батареї
        "remaining_mwh": b.RemainingCapacity or 0,
        "voltage_mv": b.Voltage or 0,
    }


def stamp():
    return datetime.now().strftime("%H:%M:%S")


def main():
    conn = wmi.WMI(namespace="root\\wmi")
    state = read_battery(conn)
    if state is None:
        print(t("con_no_battery"))
        return

    tracker = PowerTracker(state)
    print(f"[{stamp()}] {t('con_start', state=tracker.state)}")
    print(t("con_ctrl_c") + "\n")

    last_report = 0.0
    while True:
        state = read_battery(conn)
        now = time.time()
        if state is None:                 # WMI на мить нічого не віддав — пробуємо ще раз
            time.sleep(POLL_SECONDS)
            continue

        event = tracker.update(state, now)
        if event:
            title, body, _ = power_message(event[0], event[1], state)
            print(f"[{stamp()}] {title} — {body}")

        if now - last_report >= REPORT_EVERY:
            cap = t("watt_hours", n=f"{state['remaining_mwh'] / 1000:.1f}")
            level = t("con_level", cap=cap)
            s = classify_power(state)
            if s == CHARGING:
                print(f"[{stamp()}]   {t('con_charging', w=watts(state['charge_mw']))}  | {level}")
            elif s == DRAINING:
                print(f"[{stamp()}]   {t('con_draining', w=watts(state['discharge_mw']))}  | {level}")
            elif s == IDLE:
                print(f"[{stamp()}]   {t('con_idle')} | {level}")
            elif s == BATTERY:
                print(f"[{stamp()}]   {t('con_battery', w=watts(state['discharge_mw']))}  | {level}")
            last_report = now

        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n" + t("con_stopped"))
