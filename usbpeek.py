"""
usbpeek / usbpeek.py
Крок 3–4: «живий» спостерігач з іконкою в треї і toast-сповіщеннями.

Що робить:
- додає іконку в трей (біля годинника);
- щосекунди перевіряє USB-порти і живлення;
- підключив USB-пристрій → сповіщення зі швидкістю лінку (і ⚠, якщо щось гальмує);
- підключив/відʼєднав зарядку → сповіщення з потужністю;
- живлення є, а батарея віддає енергію → ⚠ «зарядка не встигає»;
- колір значка в треї показує стан: спокій, підключено, заряджається, увага;
- навів мишу на іконку → підказка зі списком підключеного;
- права кнопка на іконці → «Вийти».

Сповіщення робимо через Shell_NotifyIcon (вбудовано у Windows, бібліотека pywin32
у нас уже є), тож нових залежностей не потрібно.

Повільне (запити до WMI, опитування самого пристрою) робить окремий фоновий потік,
щоб значок у треї не підвисав.

Запуск з терміналом (у .venv):  python usbpeek.py
Запуск без вікна:  .venv/Scripts/pythonw.exe usbpeek.py   (або ярлик від install.py)
Зупинка: права кнопка на іконці в треї → «Вийти» (або Ctrl+C у терміналі).
Журнал подій: usbpeek.log у цій же папці (для usbpeek.exe — у %LOCALAPPDATA%/usbpeek).
"""

import ctypes
import os
import queue
import sys
import threading
import time
import traceback
import winreg

import pythoncom
import win32api
import win32con
import win32event
import win32gui
import winerror
import wmi

import autostart
import usb_list
from core import (ErrorLimiter, PowerTracker, cut_log_tail, error_key, power_message,
                  power_tip, tray_icon)
from lang import t
from paths import data_dir, permanent, resource
from power_watch import read_battery

WM_TRAY = win32con.WM_USER + 20   # наше повідомлення від іконки в треї
TIMER_ID = 1
ID_EXIT = 1001
ID_AUTOSTART = 1002

NIF_INFO = 0x10        # прапорець «показати сповіщення»
NIIF_INFO = 0x01       # стандартний значок «інформація» (запасний варіант)
NIIF_USER = 0x04       # свій значок у сповіщенні (поле hBalloonIcon)
NIIF_LARGE_ICON = 0x20 # великий значок


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]


class NOTIFYICONDATAW(ctypes.Structure):
    """Повна структура NOTIFYICONDATA. pywin32 не дає задати hBalloonIcon,
    тому для сповіщень зі своїм значком звертаємося до Windows напряму через ctypes."""
    _fields_ = [
        ("cbSize", ctypes.c_ulong), ("hWnd", ctypes.c_void_p), ("uID", ctypes.c_uint),
        ("uFlags", ctypes.c_uint), ("uCallbackMessage", ctypes.c_uint), ("hIcon", ctypes.c_void_p),
        ("szTip", ctypes.c_wchar * 128), ("dwState", ctypes.c_ulong), ("dwStateMask", ctypes.c_ulong),
        ("szInfo", ctypes.c_wchar * 256), ("uTimeout", ctypes.c_uint),
        ("szInfoTitle", ctypes.c_wchar * 64), ("dwInfoFlags", ctypes.c_ulong),
        ("guidItem", _GUID), ("hBalloonIcon", ctypes.c_void_p),
    ]

_user32 = ctypes.windll.user32
_user32.SetTimer.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint, ctypes.c_void_p]
_user32.SetTimer.restype = ctypes.c_size_t
_user32.KillTimer.argtypes = [ctypes.c_void_p, ctypes.c_size_t]

USB_SETTLE = 1.5     # с: чекаємо, поки пристрій «устаканиться» після підключення
HUBS_EVERY = 10      # раз на стільки секунд оновлюємо список хабів
TRIM_EVERY = 3600    # раз на стільки секунд перевіряємо розмір журналу


ICON_PATH = resource("usbpeek.ico")
WARN_ICON_PATH = resource(t("warn_icon"))   # для сповіщень із ⚠: «йой» або «oops»
LOG_PATH = os.path.join(data_dir(), "usbpeek.log")

# AppUserModelID — «паспорт» програми для Windows. Завдяки йому в сповіщеннях
# буде «usbpeek» з нашою іконкою, а не «Python».
APP_ID = "Eugene.usbpeek"


def log(msg):
    """Пишемо і в консоль (якщо вона є), і в файл usbpeek.log.
    При запуску через pythonw консолі немає, тож файл — єдиний спосіб побачити, що сталося.
    Лог пише лише потік вікна (фоновий потік передає помилки через чергу)."""
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line)  # під pythonw sys.stdout = None, і print просто нічого не робить
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


_limiter = ErrorLimiter(window=60)


def log_error(tb_text, prefix=None):
    """Однакову помилку пишемо не частіше за раз на хвилину і рахуємо пропущені."""
    ok, skipped = _limiter.check(error_key(tb_text), time.time())
    if ok:
        extra = "\n" + t("err_same", n=skipped) if skipped else ""
        log(f"{prefix or t('err')}:\n{tb_text.rstrip()}{extra}")


def trim_log(max_bytes=1_000_000):
    """Щоб журнал не ріс вічно: якщо більше ~1 МБ — лишаємо останню половину (по цілих рядках)."""
    try:
        if os.path.getsize(LOG_PATH) > max_bytes:
            with open(LOG_PATH, "rb") as f:
                f.seek(-(max_bytes // 2), os.SEEK_END)
                tail = cut_log_tail(f.read())
            with open(LOG_PATH, "wb") as f:
                f.write(tail)
    except OSError:
        pass


def register_app_id():
    """Реєструємо назву та іконку програми для сповіщень (лише для твого користувача, HKCU)."""
    try:
        key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{APP_ID}")
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, "usbpeek")
        png = permanent("usbpeek.png")
        if os.path.exists(png):
            winreg.SetValueEx(key, "IconUri", 0, winreg.REG_SZ, png)
        winreg.CloseKey(key)
    except OSError as e:
        log(t("log_app_id", e=e))
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)


def single_instance():
    """Не даємо запустити дві копії (наприклад, автозапуск + вручну)."""
    mutex = win32event.CreateMutex(None, False, "Local\\usbpeek_single_instance")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        log(t("log_second_copy"))
        sys.exit(0)
    return mutex


def load_tray_icon(name):
    """Значок для трея саме того розміру, який показує Windows (SM_CXSMICON): так він чіткий."""
    size = win32api.GetSystemMetrics(win32con.SM_CXSMICON)
    try:
        return win32gui.LoadImage(0, resource(name), win32con.IMAGE_ICON, size, size, win32con.LR_LOADFROMFILE)
    except Exception:
        return win32gui.LoadIcon(0, win32con.IDI_APPLICATION)   # файлу нема — стандартний значок


def load_big_icon(path):
    """Великий значок для сповіщення (розмір як у системних значків, SM_CXICON)."""
    if not os.path.exists(path):
        return None
    size = win32api.GetSystemMetrics(win32con.SM_CXICON)
    try:
        return win32gui.LoadImage(0, path, win32con.IMAGE_ICON, size, size, win32con.LR_LOADFROMFILE)
    except Exception:
        return None


def short_speed(text):
    """'USB 3.2 Gen 1 (SuperSpeed) · 5 Гбіт/с' → '5 Гбіт/с'."""
    return text.split("·")[-1].strip()


class Worker(threading.Thread):
    """Робить повільне поза потоком вікна: список хабів і повний опис нового пристрою
    (запити до WMI та до самого пристрою можуть тривати секунди).
    Має власний COM і власне підключення до WMI. Результати віддає в чергу."""

    def __init__(self, results):
        super().__init__(daemon=True, name="usbpeek-worker")
        self.jobs = queue.Queue()
        self.results = results

    def run(self):
        pythoncom.CoInitialize()
        try:
            c = None
            while True:
                job = self.jobs.get()
                if job is None:
                    break
                kind = job[0]
                try:
                    if c is None:
                        c = wmi.WMI()
                    if kind == "hubs":
                        self.results.put(("hubs", usb_list.list_hubs(c)))
                    elif kind == "describe":
                        _, key, dev = job
                        names = usb_list.build_name_map(c)
                        self.results.put(("device", key, usb_list.describe(dev, names)))
                except Exception:
                    c = None   # наступного разу підключимось до WMI заново
                    self.results.put(("error", kind, traceback.format_exc()))
                    if kind == "describe":   # хоч щось покажемо: без «гарної» назви
                        try:
                            self.results.put(("device", job[1], usb_list.describe(job[2], {})))
                        except Exception:
                            pass
        finally:
            pythoncom.CoUninitialize()


class App:
    def __init__(self):
        c = wmi.WMI()
        self.cw = wmi.WMI(namespace="root\\wmi")
        self.bat_fail = 0

        self.results = queue.Queue()
        self.worker = Worker(self.results)
        self.worker.start()
        self.hubs_pending = False

        # Що вже підключено на старті — без сповіщень, лише запамʼятовуємо
        self.hubs = usb_list.list_hubs(c)
        self.known = usb_list.quick_scan(self.hubs)
        self.devices = {}        # ключ → повний опис (для підказки)
        self.waiting = {}        # нові пристрої, які чекають USB_SETTLE: {ключ: час}
        self.quiet = set()       # пристрої, що були до старту: описуємо без сповіщення
        for key, dev in self.known.items():
            self.quiet.add(key)
            self.worker.jobs.put(("describe", key, dev))

        self.bat = self.read_bat()
        self.tracker = PowerTracker(self.bat)
        self.tick = 0
        self.tip = None          # поточний текст підказки (оновлюємо лише при зміні)

        # Невидиме вікно — Windows надсилає йому події від іконки і таймера
        self.msg_taskbar = win32gui.RegisterWindowMessage("TaskbarCreated")
        wc = win32gui.WNDCLASS()
        wc.hInstance = win32api.GetModuleHandle(None)
        wc.lpszClassName = "usbpeek"
        wc.lpfnWndProc = {
            WM_TRAY: self.on_tray,
            win32con.WM_TIMER: self.on_timer,
            win32con.WM_COMMAND: self.on_command,
            win32con.WM_CLOSE: self.on_close,
            win32con.WM_DESTROY: self.on_destroy,
            self.msg_taskbar: self.on_taskbar_created,   # Провідник перезапустився: іконка зникла
        }
        win32gui.RegisterClass(wc)
        self.hwnd = win32gui.CreateWindow("usbpeek", "usbpeek", 0, 0, 0, 0, 0, 0, 0, wc.hInstance, None)

        self.icons = {}          # файл → завантажений значок трея
        self.plugged_at = None   # коли востаннє підключили пристрій
        self.icon_name = None
        self.pick_icon()
        self.big_icon = load_big_icon(ICON_PATH)   # для звичайних сповіщень
        self.warn_icon = load_big_icon(WARN_ICON_PATH)   # для сповіщень із ⚠
        self.add_icon()
        self.update_tip()
        _user32.SetTimer(self.hwnd, TIMER_ID, 1000, None)

        # Ctrl+C у терміналі: замість аварійного KeyboardInterrupt — акуратне закриття.
        # Обробник викликається в окремому потоці, тому лише «просимо» вікно закритися.
        def on_console_ctrl(event):
            win32gui.PostMessage(self.hwnd, win32con.WM_CLOSE, 0, 0)
            return True
        try:
            win32api.SetConsoleCtrlHandler(on_console_ctrl, True)
        except Exception:
            pass  # під pythonw консолі немає — і не треба
        log(t("log_started"))

    # ---------- іконка, сповіщення, підказка ----------

    def add_icon(self):
        win32gui.Shell_NotifyIcon(
            win32gui.NIM_ADD,
            (self.hwnd, 0, win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP,
             WM_TRAY, self.hicon, "usbpeek"),
        )

    def pick_icon(self):
        """Вибирає значок за станом. Повертає True, якщо він змінився."""
        slow = any(d["warn"] for d in self.devices.values())
        name = tray_icon(self.tracker.state, slow, self.plugged_at, time.time())
        if name == self.icon_name:
            return False
        if name not in self.icons:
            self.icons[name] = load_tray_icon(name)
        self.icon_name, self.hicon = name, self.icons[name]
        return True

    def update_icon(self):
        if self.pick_icon():
            win32gui.Shell_NotifyIcon(
                win32gui.NIM_MODIFY,
                (self.hwnd, 0, win32gui.NIF_ICON, WM_TRAY, self.hicon),
            )

    def toast(self, title, msg, warn=False):
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 0
        nid.uFlags = NIF_INFO
        nid.szInfo = msg[:255]
        nid.szInfoTitle = title[:63]
        nid.uTimeout = 5000
        icon = self.warn_icon if warn else self.big_icon
        if icon:
            nid.dwInfoFlags = NIIF_USER | NIIF_LARGE_ICON
            nid.hBalloonIcon = int(icon)
        else:
            nid.dwInfoFlags = NIIF_INFO
        ctypes.windll.shell32.Shell_NotifyIconW(win32gui.NIM_MODIFY, ctypes.byref(nid))
        log(f"[toast] {title} | {msg}")

    def update_tip(self):
        """Текст, що зʼявляється при наведенні миші (максимум 127 символів).
        Змінюємо лише тоді, коли текст справді інший: так підказка не мерехтить."""
        lines = []
        if self.bat:
            lines.append(power_tip(self.bat))
        for d in self.devices.values():
            mark = "⚠" if d["warn"] else "⇄"
            lines.append(f"{mark} {short_speed(d['speed_text'])} {d['name'][:22]}")
        tip = ("\n".join(ln for ln in lines if ln) or "usbpeek")[:127]
        if tip == self.tip:
            return
        self.tip = tip
        win32gui.Shell_NotifyIcon(
            win32gui.NIM_MODIFY,
            (self.hwnd, 0, win32gui.NIF_TIP, WM_TRAY, self.hicon, tip),
        )

    # ---------- головний цикл (раз на секунду) ----------

    def on_timer(self, hwnd, msg, wparam, lparam):
        try:
            self.poll()
        except Exception:
            log_error(traceback.format_exc())
        return 0

    def read_bat(self):
        """Читає батарею. Якщо WMI кілька разів поспіль підводить (наприклад, після сну) —
        підключається до нього заново. Повертає останнє відоме значення, якщо цього разу не вийшло."""
        try:
            bat = read_battery(self.cw)
            self.bat_fail = 0
            return bat
        except Exception:
            self.bat_fail += 1
            log_error(traceback.format_exc(), t("err_battery"))
            if self.bat_fail >= 3:
                self.bat_fail = 0
                try:
                    self.cw = wmi.WMI(namespace="root\\wmi")
                    log(t("log_wmi_back"))
                except Exception:
                    log_error(traceback.format_exc(), t("err_wmi"))
            return getattr(self, "bat", None)

    def poll(self):
        now = time.time()
        self.tick += 1
        self.drain_results()
        if self.tick % HUBS_EVERY == 0 and not self.hubs_pending:
            self.hubs_pending = True
            self.worker.jobs.put(("hubs",))
        if self.tick % TRIM_EVERY == 0:
            trim_log()

        # --- USB ---
        cur = usb_list.quick_scan(self.hubs)
        for key in cur.keys() - self.known.keys():
            self.waiting[key] = now + USB_SETTLE
        for key in self.known.keys() - cur.keys():
            gone = self.devices.pop(key, None)
            self.waiting.pop(key, None)
            self.quiet.discard(key)
            if gone:
                log(t("log_unplugged", name=gone["name"]))
        self.known = cur

        for key in [k for k, due in self.waiting.items() if now >= due]:
            del self.waiting[key]
            if key in self.known:                       # повний опис збере фоновий потік
                self.worker.jobs.put(("describe", key, self.known[key]))

        # --- Живлення ---
        bat = self.read_bat()
        if bat:
            self.bat = bat
            event = self.tracker.update(bat, now)
            if event:
                old, new = event
                log(f"[power] {old} → {new} | online={bat['online']} charging={bat['charging']} "
                    f"discharging={bat['discharging']} charge={bat['charge_mw']} mW "
                    f"discharge={bat['discharge_mw']} mW")
                self.toast(*power_message(old, new, bat))

        self.update_tip()
        self.update_icon()

    def drain_results(self):
        """Забираємо готове від фонового потоку (вони приходять із черги, не з іншого потоку напряму)."""
        while True:
            try:
                item = self.results.get_nowait()
            except queue.Empty:
                return
            kind = item[0]
            if kind == "hubs":
                self.hubs_pending = False
                if item[1]:                              # порожній список — це збій, а не «хабів нема»
                    self.hubs = item[1]
            elif kind == "device":
                self.on_device(item[1], item[2])
            elif kind == "error":
                if item[1] == "hubs":
                    self.hubs_pending = False
                log_error(item[2], t("err_worker", job=item[1]))

    def on_device(self, key, d):
        if key not in self.known:                        # поки опитували, пристрій уже відʼєднали
            return
        self.devices[key] = d
        if key in self.quiet:                            # був до старту: без сповіщення
            self.quiet.discard(key)
            log(t("log_at_start", name=d["name"], speed=short_speed(d["speed_text"])))
            return
        self.plugged_at = time.time()
        where = "Type-C" if d["type_c"] else t("usb_port")
        lines = [d["speed_text"]]
        if d["warn"]:                                    # важливе — вище: Windows обрізає текст знизу
            lines.append(f"⚠ {d['warn']}")
        lines.append(t("usb_where", where=where, hub=d["hub_no"], port=d["port"]))
        msg = "\n".join(lines)
        self.toast(f"🔌 {d['name']}", msg, warn=bool(d["warn"]))

    # ---------- іконка і меню ----------

    def on_tray(self, hwnd, msg, wparam, lparam):
        if lparam == win32con.WM_RBUTTONUP:
            menu = win32gui.CreatePopupMenu()
            try:
                checked = win32con.MF_CHECKED if autostart.is_enabled() else win32con.MF_UNCHECKED
                win32gui.AppendMenu(menu, win32con.MF_STRING | checked, ID_AUTOSTART, t("menu_autostart"))
                win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, "")
            except Exception:                            # без автозапуску меню все одно має працювати
                log_error(traceback.format_exc(), t("err_autostart"))
            win32gui.AppendMenu(menu, win32con.MF_STRING, ID_EXIT, t("menu_exit"))
            x, y = win32gui.GetCursorPos()
            win32gui.SetForegroundWindow(self.hwnd)
            win32gui.TrackPopupMenu(menu, win32con.TPM_LEFTALIGN, x, y, 0, self.hwnd, None)
            win32gui.PostMessage(self.hwnd, win32con.WM_NULL, 0, 0)
        return 0

    def on_taskbar_created(self, hwnd, msg, wparam, lparam):
        """Провідник перезапустився (збій, оновлення): панель задач нова, наша іконка зникла."""
        log(t("log_explorer"))
        self.add_icon()
        self.tip = None
        self.update_tip()
        return 0

    def on_command(self, hwnd, msg, wparam, lparam):
        item = win32api.LOWORD(wparam)
        if item == ID_EXIT:
            win32gui.DestroyWindow(self.hwnd)
        elif item == ID_AUTOSTART:
            try:
                log(t("log_autostart_on") if autostart.toggle() else t("log_autostart_off"))
            except Exception:
                log_error(traceback.format_exc(), t("err_autostart"))
        return 0

    def on_close(self, hwnd, msg, wparam, lparam):
        win32gui.DestroyWindow(self.hwnd)
        return 0

    def on_destroy(self, hwnd, msg, wparam, lparam):
        _user32.KillTimer(self.hwnd, TIMER_ID)
        self.worker.jobs.put(None)                       # просимо фоновий потік завершитись
        win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE, (self.hwnd, 0))
        win32gui.PostQuitMessage(0)
        log(t("log_stopped"))
        return 0


if __name__ == "__main__":
    _mutex = single_instance()   # тримаємо посилання, поки програма працює
    trim_log()                   # після перевірки копії: друга копія журнал не чіпає
    register_app_id()            # до створення іконки і сповіщень
    try:
        App()
    except Exception:
        log(t("err_start") + ":\n" + traceback.format_exc())
        raise
    win32gui.PumpMessages()
