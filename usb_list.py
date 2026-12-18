"""
usbpeek / usb_list.py
Крок 2: швидкість лінку USB на Windows.

Що робить:
- знаходить усі USB-хаби (у т.ч. кореневі, root hub) через WMI;
- для кожного порту кожного хаба питає драйвер (IOCTL), чи є там пристрій;
- друкує: порт, чи це Type-C, VID:PID, назву, швидкість лінку;
- попереджає, якщо пристрій уміє швидше, ніж зараз працює
  (тобто щось обмежує: кабель, порт або хаб) — головна фішка cablepeek.

Тільки читає інформацію, нічого не змінює.
Запуск (у .venv):  python usb_list.py
"""

import ctypes
import struct
import uuid

import pywintypes
import win32file
import wmi

from lang import t

# GUID інтерфейсу USB-хаба (GUID_DEVINTERFACE_USB_HUB)
HUB_GUID = "{f18a0e88-c30c-11d0-8815-00a0c906bed8}"

# Коди запитів до драйвера хаба: CTL_CODE(FILE_DEVICE_USB=0x22, функція, METHOD_BUFFERED, FILE_ANY_ACCESS)
def ctl_code(function):
    return (0x22 << 16) | (function << 2)

IOCTL_USB_GET_DESCRIPTOR_FROM_NODE_CONNECTION = ctl_code(260)
IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX = ctl_code(274)
IOCTL_USB_GET_HUB_INFORMATION_EX = ctl_code(277)
IOCTL_USB_GET_PORT_CONNECTOR_PROPERTIES = ctl_code(278)
IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2 = ctl_code(279)

SPEED_NAMES = {      # код швидкості → (назва, ключ тексту в lang.py)
    0: ("USB 1.x Low Speed", "rate_1.5m"),
    1: ("USB 1.x Full Speed", "rate_12m"),
    2: ("USB 2.0 High Speed", "rate_480m"),
    3: ("USB 3.2 Gen 1 (SuperSpeed)", "rate_5g"),
}


def open_hub(device_id):
    """Перетворює DeviceID хаба на шлях пристрою і відкриває його."""
    path = "\\\\?\\" + device_id.replace("\\", "#") + "#" + HUB_GUID
    return win32file.CreateFile(
        path,
        win32file.GENERIC_WRITE,
        win32file.FILE_SHARE_WRITE,
        None,
        win32file.OPEN_EXISTING,
        0,
        None,
    )


def hub_port_count(h):
    out = win32file.DeviceIoControl(h, IOCTL_USB_GET_HUB_INFORMATION_EX, None, 256)
    # USB_HUB_INFORMATION_EX: HubType (4 байти), HighestPortNumber (2 байти)
    return struct.unpack_from("<H", out, 4)[0]


def connection_info(h, port):
    inbuf = struct.pack("<L", port) + bytes(508)
    out = win32file.DeviceIoControl(h, IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX, inbuf, 512)
    # Структура запакована по 1 байту (pack 1):
    # 0 ConnectionIndex(4) | 4 DeviceDescriptor(18) | 22 CurrentConfig(1) | 23 Speed(1)
    # 24 DeviceIsHub(1) | 25 DeviceAddress(2) | 27 NumberOfOpenPipes(4) | 31 ConnectionStatus(4)
    status = struct.unpack_from("<L", out, 31)[0]
    if status != 1:  # 1 = DeviceConnected
        return None
    bcd_usb, = struct.unpack_from("<H", out, 4 + 2)
    vid, pid = struct.unpack_from("<HH", out, 4 + 8)
    return {
        "bcd_usb": bcd_usb,      # версія USB, яку заявляє пристрій (0x0320 = USB 3.2)
        "vid": vid,
        "pid": pid,
        "speed": out[23],
        "is_hub": bool(out[24]),
    }


def is_type_c(h, port):
    try:
        inbuf = struct.pack("<LL", port, 0) + bytes(248)
        out = win32file.DeviceIoControl(h, IOCTL_USB_GET_PORT_CONNECTOR_PROPERTIES, inbuf, 256)
        props, = struct.unpack_from("<L", out, 8)
        return bool(props & 0b1000)  # біт 3: PortConnectorIsTypeC
    except pywintypes.error:
        return None


def superspeed_flags(h, port):
    """Повертає прапорці SuperSpeed / SuperSpeedPlus або None, якщо хаб не підтримує запит."""
    try:
        # ConnectionIndex, Length=16, SupportedUsbProtocols = Usb110|Usb200|Usb300, Flags=0
        inbuf = struct.pack("<LLLL", port, 16, 0b111, 0)
        out = win32file.DeviceIoControl(h, IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2, inbuf, 16)
        flags, = struct.unpack_from("<L", out, 12)
        return {
            "ss_now": bool(flags & 0b0001),
            "ss_capable": bool(flags & 0b0010),
            "ssp_now": bool(flags & 0b0100),
            "ssp_capable": bool(flags & 0b1000),
        }
    except pywintypes.error:
        return None


def get_descriptor(h, port, desc_type, length):
    """Запитує в пристрою дескриптор («паспорт») через хаб. Повертає байти або None."""
    # USB_DESCRIPTOR_REQUEST (pack 1): ConnectionIndex(4) + SetupPacket(8) + Data
    # SetupPacket: bmRequest=0x80 (від пристрою), bRequest=6 (GET_DESCRIPTOR),
    #              wValue=(тип << 8), wIndex=0, wLength=length
    setup = struct.pack("<BBHHH", 0x80, 6, desc_type << 8, 0, length)
    inbuf = struct.pack("<L", port) + setup + bytes(length)
    try:
        out = win32file.DeviceIoControl(
            h, IOCTL_USB_GET_DESCRIPTOR_FROM_NODE_CONNECTION, inbuf, len(inbuf)
        )
    except pywintypes.error:
        return None
    return out[12:]


def bos_capabilities(h, port, bcd_usb):
    """
    Читає BOS-дескриптор (Binary Object Store): список того, що пристрій ВМІЄ,
    незалежно від того, як зараз підключений. Є лише в пристроїв USB 2.01+.
    """
    if bcd_usb < 0x0201:
        return None
    head = get_descriptor(h, port, 0x0F, 5)
    if not head or len(head) < 5 or head[1] != 0x0F:
        return None
    total, = struct.unpack_from("<H", head, 2)
    data = get_descriptor(h, port, 0x0F, total)
    if not data:
        return None
    caps = {"ss": False, "ssp": False}
    i = head[0]  # пропускаємо заголовок BOS (5 байт)
    while i + 3 <= len(data):
        blen, btype, cap_type = data[i], data[i + 1], data[i + 2]
        if blen == 0:
            break
        if btype == 0x10:          # DEVICE CAPABILITY
            if cap_type == 0x03:   # SuperSpeed USB (5 Гбіт/с)
                caps["ss"] = True
            elif cap_type == 0x0A: # SuperSpeedPlus (10+ Гбіт/с)
                caps["ssp"] = True
        i += blen
    return caps


def describe_speed(info, flags, bos):
    """Текст швидкості + попередження, якщо пристрій вміє більше."""
    best = None            # найкраща швидкість пристрою, якщо вона вища за поточну
    can_ss = bool(bos and bos["ss"]) or bool(flags and flags["ss_capable"])
    can_ssp = bool(bos and bos["ssp"]) or bool(flags and flags["ssp_capable"])

    # ВАЖЛИВО: поле Speed з запиту _EX для USB 3-пристроїв часто каже HighSpeed (2).
    # Справжню швидкість SuperSpeed показують лише прапорці з запиту _EX_V2
    # (так робить і USBView від Microsoft). Тому спершу дивимось на прапорці.
    speed = info["speed"]
    if flags and flags["ss_now"]:
        speed = 3

    if flags and flags["ssp_now"]:
        text = f"USB 3.2 Gen 2 (SuperSpeed+) · {t('rate_10g')}"
    else:
        if speed in SPEED_NAMES:
            name, rate = SPEED_NAMES[speed]
            text = f"{name} · {t(rate)}"
        else:
            text = f"{t('usb_unknown')} · ?"
        if speed <= 2 and (can_ss or can_ssp):
            best = "rate_10g" if can_ssp else "rate_5g"
        elif speed == 3 and can_ssp:
            best = "rate_10g"
    # Коротко: поточна швидкість уже є в text, а Windows показує лише ~4 рядки сповіщення
    warn = t("usb_warn", best=t(best)) if best else None
    return text, warn


# ---------- Справжня назва пристрою ----------
# Windows зберігає назву, яку пристрій сам повідомив при підключенні
# (BusReportedDeviceDesc). Читаємо її з кешу Windows через cfgmgr32,
# тож пристрій не смикаємо (запит до самої флешки міг би тривати секунди).

class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]


class _DEVPROPKEY(ctypes.Structure):
    _fields_ = [("fmtid", _GUID), ("pid", ctypes.c_ulong)]


def _propkey(guid_str, pid):
    u = uuid.UUID(guid_str)
    g = _GUID(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))
    return _DEVPROPKEY(g, pid)


DEVPKEY_BUS_REPORTED_DESC = _propkey("540b947e-8b40-45bc-a8a2-6a0b894cbda2", 4)
_cfg = ctypes.WinDLL("cfgmgr32")

GENERIC_NAMES = ("mass storage", "composite", "запам", "складений", "(без назви)")


def bus_reported_name(instance_id):
    devinst = ctypes.c_ulong()
    if _cfg.CM_Locate_DevNodeW(ctypes.byref(devinst), ctypes.c_wchar_p(instance_id), 0) != 0:
        return None
    prop_type = ctypes.c_ulong()
    buf = ctypes.create_unicode_buffer(512)
    size = ctypes.c_ulong(ctypes.sizeof(buf))
    rc = _cfg.CM_Get_DevNode_PropertyW(devinst, ctypes.byref(DEVPKEY_BUS_REPORTED_DESC),
                                       ctypes.byref(prop_type), buf, ctypes.byref(size), 0)
    if rc != 0:
        return None
    return buf.value.strip() or None


def is_generic(name):
    return not name or any(g in name.lower() for g in GENERIC_NAMES)


def build_name_map(c):
    """
    VID:PID → найкраща назва. Порядок:
    1) назва від самого пристрою (BusReportedDeviceDesc);
    2) для флешок/дисків — модель диска (зв'язуємо за серійним номером);
    3) назва з Диспетчера пристроїв.
    """
    disks = [(d.PNPDeviceID or "").upper() + "|" + (d.Model or "")
             for d in c.query("SELECT PNPDeviceID, Model FROM Win32_DiskDrive")]
    names = {}
    for d in c.query("SELECT DeviceID, Name FROM Win32_PnPEntity"):
        dev_id = d.DeviceID or ""
        up = dev_id.upper()
        if not up.startswith("USB\\VID_") or "&MI_" in up:
            continue
        key = up[4:21]  # "VID_XXXX&PID_YYYY"
        if key in names and not is_generic(names[key]):
            continue
        name = d.Name
        bus = bus_reported_name(dev_id)
        if bus and not is_generic(bus):
            name = bus
        if is_generic(name):
            serial = up.rsplit("\\", 1)[-1]
            if serial and "&" not in serial:          # справжній серійник, а не згенерований Windows
                for disk in disks:
                    pnp, model = disk.split("|", 1)
                    if serial in pnp and model:
                        name = model
                        break
        names[key] = name
    return names


def main():
    c = wmi.WMI()
    names = build_name_map(c)
    hubs = c.query(
        "SELECT DeviceID, Name, Service FROM Win32_PnPEntity "
        "WHERE Service = 'USBHUB3' OR Service = 'usbhub'"
    )

    devices = [describe(d, names) for d in quick_scan([(h.DeviceID, h.Name) for h in hubs]).values()]
    for d in devices:
        kind = t("con_is_hub") if d["is_hub"] else ""
        print(t("con_hub", no=d["hub_no"], name=d["hub_name"], port=d["port"]) + (" · Type-C" if d["type_c"] else ""))
        print(f"   {d['vid']:04X}:{d['pid']:04X}  {d['name']}{kind}")
        print(f"   ⇄ {d['speed_text']}")
        if d["warn"]:
            print(f"   ⚠ {d['warn']}")
        print()

    if not devices:
        print(t("con_no_devices"))


# ---------- Функції для usbpeek.py (стеження в реальному часі) ----------

def list_hubs(c):
    """Список хабів: [(DeviceID, Name), ...]."""
    return [
        (h.DeviceID, h.Name)
        for h in c.query(
            "SELECT DeviceID, Name, Service FROM Win32_PnPEntity "
            "WHERE Service = 'USBHUB3' OR Service = 'usbhub'"
        )
    ]


def quick_scan(hubs):
    """
    Швидке опитування: лише «хто в якому порту».
    Нічого не питає в самих пристроїв, тож його можна запускати щосекунди.
    Повертає словник {ключ: дані}, де ключ = (хаб, порт, VID, PID).
    """
    found = {}
    for hub_no, (hub_id, hub_name) in enumerate(hubs, start=1):
        try:
            h = open_hub(hub_id)
        except pywintypes.error:
            continue
        try:
            ports = hub_port_count(h)
            for port in range(1, ports + 1):
                try:
                    info = connection_info(h, port)
                except pywintypes.error:
                    continue
                if info is None:
                    continue
                key = (hub_id, port, info["vid"], info["pid"])
                found[key] = {"hub_no": hub_no, "hub_id": hub_id, "hub_name": hub_name,
                              "port": port, **info}
        except pywintypes.error:
            pass
        finally:
            h.Close()
    return found


def describe(dev, names):
    """Повний опис одного пристрою: Type-C, швидкість, BOS, попередження."""
    tc, flags, bos = None, None, None
    try:
        h = open_hub(dev["hub_id"])
        try:
            tc = is_type_c(h, dev["port"])
            flags = superspeed_flags(h, dev["port"])
            bos = bos_capabilities(h, dev["port"], dev["bcd_usb"])
        finally:
            h.Close()
    except pywintypes.error:
        pass
    speed_text, warn = describe_speed(dev, flags, bos)
    key = f"VID_{dev['vid']:04X}&PID_{dev['pid']:04X}"
    return {**dev, "name": names.get(key) or t("no_name"), "type_c": tc,
            "speed_text": speed_text, "warn": warn}


if __name__ == "__main__":
    main()
