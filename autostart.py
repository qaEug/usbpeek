"""
usbpeek / autostart.py
Запуск разом із Windows: ярлик usbpeek.lnk у теці «Автозавантаження» цього користувача.
Прав адміністратора не потребує. Вмикається пунктом меню в треї або через install.py.
"""

import os
import sys

import win32com.client

from lang import t
from paths import FROZEN, HERE, resource


def command():
    """Що саме запускати: (програма, аргументи, робоча тека, значок)."""
    if FROZEN:
        return sys.executable, "", os.path.dirname(sys.executable), sys.executable
    pythonw = os.path.join(HERE, ".venv", "Scripts", "pythonw.exe")
    return pythonw, f'"{os.path.join(HERE, "usbpeek.py")}"', HERE, resource("usbpeek.ico")


def _shell():
    return win32com.client.Dispatch("WScript.Shell")


def shortcut_path(folder="Startup"):
    """folder: "Startup" — автозавантаження, "Programs" — меню Пуск."""
    return os.path.join(_shell().SpecialFolders(folder), "usbpeek.lnk")


def create_shortcut(path):
    target, args, workdir, icon = command()
    lnk = _shell().CreateShortCut(path)
    lnk.TargetPath = target
    lnk.Arguments = args
    lnk.WorkingDirectory = workdir
    lnk.IconLocation = icon
    lnk.Description = t("inst_descr")
    lnk.Save()


def is_enabled():
    """Так, лише якщо ярлик запускає саме цю копію програми (її могли перенести)."""
    path = shortcut_path()
    if not os.path.exists(path):
        return False
    target, args, _, _ = command()
    lnk = _shell().CreateShortCut(path)
    return (os.path.normcase(lnk.TargetPath) == os.path.normcase(target)
            and os.path.normcase(lnk.Arguments) == os.path.normcase(args))


def toggle():
    """Перемикає автозапуск. Повертає новий стан."""
    path = shortcut_path()
    if is_enabled():
        os.remove(path)
        return False
    create_shortcut(path)
    return True
