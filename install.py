"""
usbpeek / install.py
Ставить (або прибирає) ярлики usbpeek, якщо запускаєш програму з вихідного коду:
- в Автозавантаження (Startup) — щоб usbpeek стартував разом із Windows;
- у меню Пуск — щоб можна було запустити вручну.
Для готового usbpeek.exe цей файл не потрібен.

Ярлик запускає pythonw.exe з нашого .venv — це Python БЕЗ вікна консолі.
Нічого не потребує прав адміністратора: усе в межах твого користувача.

Встановити:  python install.py
Прибрати:    python install.py --remove
"""

import os
import sys

import autostart
from lang import t

FOLDERS = {t("inst_startup"): "Startup", t("inst_start_menu"): "Programs"}


def install():
    pythonw = autostart.command()[0]
    if not os.path.exists(pythonw):
        sys.exit(t("inst_no_venv", path=pythonw))
    for label, folder in FOLDERS.items():
        path = autostart.shortcut_path(folder)
        autostart.create_shortcut(path)
        print(f"✓ {label}: {path}")


def remove():
    for label, folder in FOLDERS.items():
        path = autostart.shortcut_path(folder)
        if os.path.exists(path):
            os.remove(path)
            print(t("inst_removed", label=label, path=path))
        else:
            print(t("inst_nothing", label=label))


if __name__ == "__main__":
    remove() if "--remove" in sys.argv else install()
