"""
usbpeek / lang.py
Усі тексти, які бачить користувач, двома мовами: українською та англійською.

Мову беремо з Windows: якщо інтерфейс системи український — показуємо українською,
інакше — англійською. Щоб спробувати іншу мову, не чіпаючи Windows, є змінна середовища:
    PowerShell:  $env:USBPEEK_LANG = "en"      (або "uk")

Щоб додати текст: новий рядок у TEXTS і виклик t("ключ", назва=значення).
"""

import ctypes
import os

LANGS = ("uk", "en")
LANG_UKRAINIAN = 0x22      # основна мова в LANGID Windows (молодші 10 бітів): 0x0422 = uk-UA

TEXTS = {
    # --- одиниці ---
    "watts":            {"uk": "{n} Вт",        "en": "{n} W"},
    "watt_hours":       {"uk": "{n} Вт·год",    "en": "{n} Wh"},
    "rate_1.5m":        {"uk": "1,5 Мбіт/с",    "en": "1.5 Mbit/s"},
    "rate_12m":         {"uk": "12 Мбіт/с",     "en": "12 Mbit/s"},
    "rate_480m":        {"uk": "480 Мбіт/с",    "en": "480 Mbit/s"},
    "rate_5g":          {"uk": "5 Гбіт/с",      "en": "5 Gbit/s"},
    "rate_10g":         {"uk": "10+ Гбіт/с",    "en": "10+ Gbit/s"},

    # --- сповіщення про USB (тримаємо коротко: Windows показує ~4 рядки під заголовком) ---
    "usb_unknown":      {"uk": "невідомо",      "en": "unknown"},
    "usb_warn":         {"uk": "Може {best}. Обмежує кабель, порт або хаб",
                         "en": "Can do {best}. Limited by cable, port or hub"},
    "usb_port":         {"uk": "порт USB",      "en": "USB port"},
    "usb_where":        {"uk": "{where} · хаб #{hub}, порт {port}",
                         "en": "{where} · hub #{hub}, port {port}"},
    "no_name":          {"uk": "(без назви)",   "en": "(no name)"},
    "warn_icon":        {"uk": "yoy.ico",       "en": "oops.ico"},      # файл значка для сповіщень із ⚠

    # --- сповіщення про живлення ---
    "on_battery":       {"uk": "🔋 Працюємо від батареї",           "en": "🔋 Running on battery"},
    "on_battery_body":  {"uk": "Споживання: {w}",                   "en": "Using {w}"},
    "plugged":          {"uk": "⚡ Зарядку підключено",              "en": "⚡ Charger connected"},
    "keeps_up_again":   {"uk": "⚡ Зарядка знову справляється",      "en": "⚡ Charger is keeping up again"},
    "charging_again":   {"uk": "⚡ Батарея знову заряджається",      "en": "⚡ Battery is charging again"},
    "charging_body":    {"uk": "У батарею: {w}",                    "en": "Into the battery: {w}"},
    "draining":         {"uk": "⚠ Зарядка не встигає",              "en": "⚠ Charger can't keep up"},
    "draining_body":    {"uk": "Живлення підключене, але батарея віддає {w}: "
                               "ноут споживає більше, ніж дає блок",
                         "en": "Plugged in, but the battery is losing {w}: "
                               "the laptop uses more than the charger provides"},
    "load_dropped":     {"uk": "⚡ Навантаження спало",              "en": "⚡ Load has dropped"},
    "load_dropped_body": {"uk": "Батарея більше не віддає енергію й не заряджається",
                          "en": "The battery is no longer draining, but it isn't charging either"},
    "charge_stopped":   {"uk": "⚡ Батарея перестала заряджатися",   "en": "⚡ Battery stopped charging"},
    "busy_body":        {"uk": "Схоже, ноут забирає всю потужність блока",
                         "en": "The laptop seems to be using all the charger's power"},
    "idle_body":        {"uk": "Батарея не заряджається (можливо, вже повна)",
                         "en": "The battery isn't charging (it may already be full)"},

    # --- підказка над значком і меню ---
    "tip_battery":      {"uk": "🔋 споживання {n} Вт",              "en": "🔋 using {n} W"},
    "tip_charging":     {"uk": "⚡ у батарею {n} Вт",                "en": "⚡ charging at {n} W"},
    "tip_draining":     {"uk": "⚠ не встигає: −{n} Вт з батареї",   "en": "⚠ can't keep up: −{n} W from battery"},
    "tip_idle":         {"uk": "⚡ живлення є, батарея не заряджається", "en": "⚡ plugged in, not charging"},
    "menu_autostart":   {"uk": "Запускати разом із Windows", "en": "Start with Windows"},
    "menu_exit":        {"uk": "Вийти",         "en": "Exit"},

    # --- журнал usbpeek.log ---
    "log_started":      {"uk": "usbpeek запущено. Іконка в треї; вийти — права кнопка → «Вийти».",
                         "en": "usbpeek started. The icon is in the tray; to quit, right-click it → Exit."},
    "log_stopped":      {"uk": "usbpeek зупинено.",                 "en": "usbpeek stopped."},
    "log_second_copy":  {"uk": "usbpeek уже запущено — друга копія закривається.",
                         "en": "usbpeek is already running; this second copy is closing."},
    "log_at_start":     {"uk": "на старті: {name} · {speed}",       "en": "at startup: {name} · {speed}"},
    "log_unplugged":    {"uk": "відʼєднано: {name}",                "en": "unplugged: {name}"},
    "log_explorer":     {"uk": "Провідник перезапустився — повертаю іконку в трей.",
                         "en": "Explorer restarted; putting the tray icon back."},
    "log_wmi_back":     {"uk": "WMI (батарея) перепідключено.",     "en": "WMI (battery) reconnected."},
    "log_autostart_on": {"uk": "автозапуск увімкнено",              "en": "autostart is on"},
    "log_autostart_off": {"uk": "автозапуск вимкнено",              "en": "autostart is off"},
    "log_app_id":       {"uk": "не вдалося зареєструвати AppID: {e}", "en": "could not register the AppID: {e}"},
    "err":              {"uk": "ПОМИЛКА",                           "en": "ERROR"},
    "err_same":         {"uk": "(такі самі помилки між записами: {n})", "en": "(same errors skipped since the last entry: {n})"},
    "err_battery":      {"uk": "ПОМИЛКА читання батареї",           "en": "ERROR reading the battery"},
    "err_wmi":          {"uk": "ПОМИЛКА перепідключення WMI",       "en": "ERROR reconnecting to WMI"},
    "err_worker":       {"uk": "ПОМИЛКА у фоновому потоці ({job})", "en": "ERROR in the background thread ({job})"},
    "err_autostart":    {"uk": "ПОМИЛКА автозапуску",               "en": "ERROR with autostart"},
    "err_start":        {"uk": "ПОМИЛКА під час запуску",           "en": "ERROR at startup"},

    # --- install.py ---
    "inst_startup":     {"uk": "Автозавантаження",                  "en": "Startup"},
    "inst_start_menu":  {"uk": "Меню Пуск",                         "en": "Start menu"},
    "inst_no_venv":     {"uk": "Не знайдено {path}. Спершу створи .venv (python -m venv .venv).",
                         "en": "{path} not found. Create .venv first (python -m venv .venv)."},
    "inst_descr":       {"uk": "usbpeek — швидкість USB і потужність заряджання",
                         "en": "usbpeek — USB speed and charging power"},
    "inst_removed":     {"uk": "✗ прибрано з «{label}»: {path}",    "en": "✗ removed from {label}: {path}"},
    "inst_nothing":     {"uk": "– у «{label}» ярлика не було",      "en": "– no shortcut in {label}"},

    # --- консольні usb_list.py і power_watch.py ---
    "con_hub":          {"uk": "Хаб #{no} {name} · порт {port}",    "en": "Hub #{no} {name} · port {port}"},
    "con_is_hub":       {"uk": " (хаб)",                            "en": " (hub)"},
    "con_no_devices":   {"uk": "Підключених USB-пристроїв не знайдено.", "en": "No connected USB devices found."},
    "con_no_battery":   {"uk": "Батарею не знайдено через WMI.",    "en": "No battery found through WMI."},
    "con_start":        {"uk": "Старт. Стан: {state}",              "en": "Started. State: {state}"},
    "con_ctrl_c":       {"uk": "Ctrl+C — зупинити.",                "en": "Press Ctrl+C to stop."},
    "con_stopped":      {"uk": "Зупинено.",                         "en": "Stopped."},
    "con_level":        {"uk": "заряд: {cap}",                      "en": "charge: {cap}"},
    "con_charging":     {"uk": "у батарею: {w}",                    "en": "into the battery: {w}"},
    "con_draining":     {"uk": "⚠ не встигає, батарея віддає {w}",  "en": "⚠ can't keep up, the battery is losing {w}"},
    "con_idle":         {"uk": "на живленні, батарея не заряджається", "en": "plugged in, the battery isn't charging"},
    "con_battery":      {"uk": "споживання: {w}",                   "en": "using: {w}"},
}


def detect():
    """'uk' або 'en': спершу змінна USBPEEK_LANG, потім мова інтерфейсу Windows."""
    forced = os.environ.get("USBPEEK_LANG", "").strip().lower()
    if forced in LANGS:
        return forced
    windll = getattr(ctypes, "windll", None)       # не на Windows (тести в Linux) його немає
    if windll is None:
        return "en"
    langid = windll.kernel32.GetUserDefaultUILanguage()
    return "uk" if langid & 0x3FF == LANG_UKRAINIAN else "en"


_current = detect()


def set_lang(code):
    """Перемкнути мову вручну (потрібно для тестів)."""
    global _current
    if code not in LANGS:
        raise ValueError(code)
    _current = code


def t(key, **values):
    """Текст поточною мовою з підставленими значеннями."""
    return TEXTS[key][_current].format(**values)
