<h1><img src="docs/header-en.png" alt="usbpeek"></h1>

**English** · [Українська](README.uk.md)

A small Windows tray app. Plug in a USB device and see right away how fast it is really running. If the device can go faster, usbpeek warns you that something is holding it back: the cable, the port or the hub.

![usbpeek notification: a phone runs at 480 Mbit/s although it can do 5 Gbit/s](docs/toast-usb-en.png)

> Early version, tested on a single Windows 11 laptop so far.

## What it does

- **USB.** A notification when you plug something in: device name, speed, Type-C or regular USB port, hub and port number.
- **Slow link warning.** Appears when the device supports a higher speed than the one it is running at.
- **Laptop power.** How many watts go into or out of the battery when you connect or disconnect the charger.
- **"Charger can't keep up".** The charger is connected, but the battery still drains because the laptop uses more power than the charger provides.
- **Tray tooltip.** Hover over the tray icon to see connected devices and the power state.
- **The icon shows the state.** <img src="docs/tray-calm.png" width="20" alt="White field"> nothing special, <img src="docs/tray-plug.png" width="20" alt="Green field"> a device was just plugged in, <img src="docs/tray-charge.png" width="20" alt="Light blue field"> the battery is charging, <img src="docs/tray-alert.png" width="20" alt="Orange field"> a slow link, or the charger can't keep up.
- **Two languages.** Ukrainian if your Windows is in Ukrainian, English otherwise. To choose yourself, set the `USBPEEK_LANG` environment variable to `en` or `uk`.

## Install

1. Download `usbpeek.exe` from the [latest release](https://github.com/qaEug/usbpeek/releases/latest). Python is not needed.
2. Put it in a folder where it can stay, and run it. An icon appears in the tray.
3. To start it together with Windows, right-click the icon and choose **Start with Windows**.

**"Windows protected your PC"?** The file is not signed yet, so SmartScreen doesn't recognize it. First check that your download is the original file. In PowerShell, run:

```powershell
Get-FileHash "$env:USERPROFILE\Downloads\usbpeek.exe"
```

The result must match the SHA-256 on the release page. If it does, choose **More info** → **Run anyway**. If it doesn't, delete the file. Don't turn off your antivirus for usbpeek: if you have doubts, use the source code below.

### From source

You need Windows 11, [Python 3](https://www.python.org/downloads/) (tested with 3.15) and [Git](https://git-scm.com/). Administrator rights are not required.

Open PowerShell and run:

```powershell
git clone https://github.com/qaEug/usbpeek.git
cd usbpeek
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python install.py
```

The last line creates shortcuts in the Start menu and the Startup folder, so usbpeek starts together with Windows. To start it right away, press **Win**, type `usbpeek` and press **Enter**.

If you move the folder, run `install.py` again.

## Uninstall

**usbpeek.exe:** right-click the tray icon, untick **Start with Windows**, choose **Exit**, then delete the file and the `%LOCALAPPDATA%\usbpeek` folder.

**From source:**

1. Right-click the tray icon and choose **Exit**.
2. In the program folder, run:
   ```powershell
   .venv\Scripts\python install.py --remove
   ```
3. Delete the folder.

A small registry entry with the app name and icon stays behind: `HKCU\Software\Classes\AppUserModelId\Eugene.usbpeek`. It is harmless and can be deleted by hand.

## Limitations

- It can't tell which part is slow. To find out, swap the cable, the port and the hub one at a time.
- It doesn't distinguish between 10, 20 and 40 Gbit/s: all of them are shown as "10+ Gbit/s".
- It doesn't show the voltage and current agreed between the charger and the laptop, only the power going into or out of the battery.
- The "charger can't keep up" warning has only been checked in tests so far, not with a real weak charger.
- Windows 10 and desktop PCs have not been tested.

## Privacy

usbpeek sends nothing over the internet and doesn't change any USB or power settings; it only reads them. Events are written to `usbpeek.log` in the program folder, or in `%LOCALAPPDATA%\usbpeek` if you use the .exe. The log contains the names of your connected devices, so check it before sharing.

## Oops or йой

<img src="docs/icon-oops.png" width="96" alt="Warning icon that says oops"> <img src="docs/icon-yoy.png" width="96" alt="Warning icon that says йой and looks like a face">

Warnings come with their own icon, and it depends on the language. In English it says **"oops"**: both "o"s and the "p" are Type-C connectors standing on end. In Ukrainian it says **"йой"** (*yoy*), which is what Ukrainians say when something goes wrong. That one is also a face: the two "й" are the eyes, and the Type-C connector is the mouth.

## Development

The logic that doesn't depend on Windows is in `core.py`, and all the texts are in `lang.py`. To run the tests:

```powershell
.venv\Scripts\python -m pip install pytest
.venv\Scripts\python -m pytest
```

To build `dist\usbpeek.exe`:

```powershell
.venv\Scripts\python -m pip install pyinstaller
.venv\Scripts\python tools\build_exe.py
```

## Credits

Inspired by [CablePeek](https://github.com/diegobruegger-prog/cablepeek) for Mac by Diego Brügger. usbpeek is written separately and shares no code with it.

Header fonts: [Kyiv Region Type](https://rentafont.com/fonts/kyiv-region-type) by Dmytro Rastvortsev and White Studio Design, [Fixel](https://github.com/MacPaw/Fixel) by MacPaw and AlfaBravo.

## License

[MIT](LICENSE) © 2026 Eugene (qaEug)
