"""
Збирає dist\\usbpeek.exe: один файл, у якому вже є Python і всі бібліотеки.

    .venv\\Scripts\\python -m pip install -r requirements.txt pyinstaller
    .venv\\Scripts\\python tools\\build_exe.py
"""
import os

import PyInstaller.__main__

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

args = ["usbpeek.py", "--name=usbpeek", "--onefile", "--windowed", "--noupx", "--clean", "--noconfirm",
        "--icon=usbpeek.ico", "--specpath=build"]
for name in ("usbpeek.ico", "plug.ico", "charge.ico", "alert.ico", "yoy.ico", "oops.ico", "usbpeek.png"):
    args.append(f"--add-data={os.path.join(ROOT, name)}{os.pathsep}.")
args[args.index("--icon=usbpeek.ico")] = "--icon=" + os.path.join(ROOT, "usbpeek.ico")

PyInstaller.__main__.run(args)
