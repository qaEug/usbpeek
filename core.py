"""
usbpeek / core.py
Чиста логіка без жодних залежностей від Windows. Її можна перевірити де завгодно:
    python -m pytest test_core.py

Що тут:
- classify_power / PowerTracker — визначають стан живлення і «зважують» його, щоб прошивка
  зі своїм запізненням не вигадувала зайвих сповіщень;
- tray_icon — який значок показати в треї;
- power_message / power_tip — тексти для сповіщення і підказки;
- ErrorLimiter — щоб однакова помилка не засмічувала журнал щосекунди;
- cut_log_tail — акуратне обрізання журналу по рядках.
"""

from lang import t

# Стани живлення
BATTERY = "battery"      # працюємо від батареї
CHARGING = "charging"    # живлення є, батарея заряджається
DRAINING = "draining"    # живлення є, але ноут споживає більше, ніж дає блок: батарея віддає енергію
IDLE = "idle"            # живлення є, батарея ні заряджається, ні віддає (повна або «тримає рівень»)

DRAIN_MIN_MW = 3000      # менше 3 Вт розряду при живленні вважаємо шумом, а не станом «не встигає»

# Скільки секунд новий стан має триматись, перш ніж про нього сповіщати.
# Прошивка оновлює потужність із запізненням 2–4 с, тож одразу після підключення
# цифри ще «старі» (з режиму батареї) і можуть виглядати як розряд.
SETTLE_PLUG = 4.0        # батарея ↔ живлення (підключили / відʼєднали)
SETTLE_PLUG_IDLE = 6.0   # з батареї одразу в «не заряджається»: ще раз перестрахуємось
SETTLE_LEVEL = 10.0      # зміни всередині живлення, і будь-який перехід у «не встигає»


def classify_power(bat):
    """bat — словник з power_watch.read_battery (або None). Повертає один зі станів."""
    if not bat:
        return None
    if not bat["online"]:
        return BATTERY
    if bat["charging"] and bat["charge_mw"] > 0:
        return CHARGING
    if bat["discharge_mw"] >= DRAIN_MIN_MW:
        return DRAINING
    return IDLE


class PowerTracker:
    """Підтверджений стан живлення. update() повертає (старий, новий), коли зміна підтверджена."""

    def __init__(self, bat=None):
        self.state = classify_power(bat)
        self.cand = None       # стан, який «кандидує» на заміну поточного
        self.since = 0.0       # відколи кандидат тримається

    @staticmethod
    def _need(old, new):
        if new == DRAINING:
            return SETTLE_LEVEL
        if old == BATTERY and new == IDLE:
            return SETTLE_PLUG_IDLE
        if (old == BATTERY) != (new == BATTERY):
            return SETTLE_PLUG
        return SETTLE_LEVEL

    def update(self, bat, now):
        s = classify_power(bat)
        if s is None:                 # даних нема — нічого не вирішуємо
            return None
        if self.state is None:        # перше нормальне читання: запамʼятовуємо мовчки
            self.state = s
            return None
        if s == self.state:
            self.cand = None
            return None
        if s != self.cand:            # новий кандидат: починаємо відлік спочатку
            self.cand, self.since = s, now
            return None
        if now - self.since < self._need(self.state, s):
            return None
        old, self.state, self.cand = self.state, s, None
        return old, s


PLUG_SHOW = 5.0          # скільки секунд після підключення пристрою світиться зелений значок


def tray_icon(power, slow, plugged_at, now):
    """Файл значка для трея. Важливіше перекриває менш важливе: увага → підключено → заряджається → спокій.
    power — підтверджений стан живлення, slow — чи є пристрій, повільніший, ніж може бути."""
    if slow or power == DRAINING:
        return "alert.ico"
    if plugged_at is not None and 0 <= now - plugged_at < PLUG_SHOW:
        return "plug.ico"
    return "charge.ico" if power == CHARGING else "usbpeek.ico"


def watts(mw):
    return t("watts", n=f"{mw / 1000:.1f}")


def power_message(old, new, bat):
    """(заголовок, текст, чи це попередження) для сповіщення про зміну стану."""
    if new == BATTERY:
        return t("on_battery"), t("on_battery_body", w=watts(bat["discharge_mw"])), False
    if new == CHARGING:
        if old == DRAINING:
            title = t("keeps_up_again")
        elif old == IDLE:
            title = t("charging_again")
        else:
            title = t("plugged")
        return title, t("charging_body", w=watts(bat["charge_mw"])), False
    if new == DRAINING:
        return t("draining"), t("draining_body", w=watts(bat["discharge_mw"])), True
    if old == DRAINING:
        return t("load_dropped"), t("load_dropped_body"), False
    if old == CHARGING:
        # Живлення вже було. Windows каже «заряджається», а в батарею йде 0 Вт → усе забирає ноут
        # (так було на блоці 65 Вт під грою). Прапорця нема → батарея повна або тримає рівень.
        return t("charge_stopped"), t("busy_body" if bat["charging"] else "idle_body"), False
    return t("plugged"), t("idle_body"), False


def power_tip(bat):
    """Один рядок для підказки над значком у треї."""
    s = classify_power(bat)
    if s == BATTERY:
        return t("tip_battery", n=f"{bat['discharge_mw'] / 1000:.0f}")
    if s == CHARGING:
        return t("tip_charging", n=f"{bat['charge_mw'] / 1000:.0f}")
    if s == DRAINING:
        return t("tip_draining", n=f"{bat['discharge_mw'] / 1000:.0f}")
    if s == IDLE:
        return t("tip_idle")
    return ""


def error_key(tb_text):
    """Ключ помилки — її останній непорожній рядок (наприклад, 'pywintypes.error: (...)')."""
    lines = [ln.strip() for ln in tb_text.strip().splitlines() if ln.strip()]
    return lines[-1] if lines else "?"


class ErrorLimiter:
    """Однакову помилку показуємо не частіше, ніж раз на window секунд, і рахуємо пропущені."""

    def __init__(self, window=60.0, max_keys=100):
        self.window = window
        self.max_keys = max_keys
        self.last = {}                # ключ -> (коли показали, скільки пропущено після цього)

    def check(self, key, now):
        """Повертає (чи писати в журнал, скільки таких самих було пропущено перед цим)."""
        if len(self.last) > self.max_keys:
            self.last.clear()
        shown, n = self.last.get(key, (None, 0))
        if shown is not None and now - shown < self.window:
            self.last[key] = (shown, n + 1)
            return False, 0
        self.last[key] = (now, 0)
        return True, n


def cut_log_tail(data):
    """Лишає кінець журналу без обірваного першого рядка (щоб не починалось із половини рядка
    або з половини літери UTF-8)."""
    if b"\n" not in data:
        return b""
    return data.split(b"\n", 1)[1]
