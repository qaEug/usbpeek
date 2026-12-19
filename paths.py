"""
usbpeek / paths.py
Де лежать файли програми. Є два режими:
- з вихідного коду: усе в теці програми;
- готовий usbpeek.exe (PyInstaller): значки всередині .exe, який на час роботи розпаковується
  в тимчасову теку. Після виходу її видаляють, тож журнал і картинку для сповіщень
  тримаємо в постійній теці %LOCALAPPDATA%\\usbpeek.
"""

import os
import shutil
import sys

FROZEN = bool(getattr(sys, "frozen", False))
HERE = os.path.dirname(os.path.abspath(__file__))
RESOURCES = getattr(sys, "_MEIPASS", HERE) if FROZEN else HERE     # звідки читаємо значки


def data_dir():
    """Постійна тека, куди програма може писати."""
    if not FROZEN:
        return HERE
    path = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "usbpeek")
    os.makedirs(path, exist_ok=True)
    return path


def resource(name):
    return os.path.join(RESOURCES, name)


def permanent(name):
    """Шлях до файлу, який існуватиме й після виходу з програми (його читає сама Windows)."""
    if not FROZEN:
        return resource(name)
    target = os.path.join(data_dir(), name)
    try:
        shutil.copyfile(resource(name), target)
    except OSError:
        pass                       # не вдалося скопіювати: сповіщення будуть без картинки
    return target
