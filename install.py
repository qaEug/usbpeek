"""
usbpeek / install.py
Ставить (або прибирає) ярлики usbpeek:
- в Автозавантаження (Startup) — щоб usbpeek стартував разом із Windows;
- у меню Пуск — щоб можна було запустити вручну.

Ярлик запускає pythonw.exe з нашого .venv — це Python БЕЗ вікна консолі.
Нічого не потребує прав адміністратора: усе в межах твого користувача.

Встановити:  python install.py
Прибрати:    python install.py --remove
"""

import os
import sys

import win32com.client

from lang import t

BASE = os.path.dirname(os.path.abspath(__file__))
PYTHONW = os.path.join(BASE, ".venv", "Scripts", "pythonw.exe")
SCRIPT = os.path.join(BASE, "usbpeek.py")
ICON = os.path.join(BASE, "usbpeek.ico")

shell = win32com.client.Dispatch("WScript.Shell")
FOLDERS = {
    t("inst_startup"): shell.SpecialFolders("Startup"),
    t("inst_start_menu"): shell.SpecialFolders("Programs"),
}


def install():
    if not os.path.exists(PYTHONW):
        sys.exit(t("inst_no_venv", path=PYTHONW))
    for label, folder in FOLDERS.items():
        path = os.path.join(folder, "usbpeek.lnk")
        lnk = shell.CreateShortCut(path)
        lnk.TargetPath = PYTHONW
        lnk.Arguments = f'"{SCRIPT}"'
        lnk.WorkingDirectory = BASE
        lnk.IconLocation = ICON
        lnk.Description = t("inst_descr")
        lnk.Save()
        print(f"✓ {label}: {path}")


def remove():
    for label, folder in FOLDERS.items():
        path = os.path.join(folder, "usbpeek.lnk")
        if os.path.exists(path):
            os.remove(path)
            print(t("inst_removed", label=label, path=path))
        else:
            print(t("inst_nothing", label=label))


if __name__ == "__main__":
    remove() if "--remove" in sys.argv else install()
