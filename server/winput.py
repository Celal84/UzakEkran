"""Windows fare ve klavye kontrolü (ctypes SendInput). Ek paket gerektirmez."""
import ctypes
import subprocess
import sys
import time

IS_WIN = sys.platform == "win32"

if IS_WIN:
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    ULONG_PTR = ctypes.c_size_t

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

    user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
    user32.VkKeyScanW.argtypes = (wintypes.WCHAR,)
    user32.VkKeyScanW.restype = ctypes.c_short

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x1, 0x2, 0x4
MOUSE_FLAGS = {
    ("left", True): 0x0002, ("left", False): 0x0004,
    ("right", True): 0x0008, ("right", False): 0x0010,
    ("middle", True): 0x0020, ("middle", False): 0x0040,
}
MOUSEEVENTF_WHEEL, MOUSEEVENTF_HWHEEL = 0x0800, 0x01000

VK = {
    "backspace": 0x08, "tab": 0x09, "enter": 0x0D, "shift": 0x10, "ctrl": 0x11, "alt": 0x12,
    "pause": 0x13, "capslock": 0x14, "esc": 0x1B, "space": 0x20, "pageup": 0x21, "pagedown": 0x22,
    "end": 0x23, "home": 0x24, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "printscreen": 0x2C, "insert": 0x2D, "delete": 0x2E, "win": 0x5B, "apps": 0x5D,
    "volumemute": 0xAD, "volumedown": 0xAE, "volumeup": 0xAF, "nexttrack": 0xB0,
    "prevtrack": 0xB1, "stop": 0xB2, "playpause": 0xB3,
}
for i in range(1, 13):
    VK[f"f{i}"] = 0x6F + i
EXTENDED = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5B, 0x5D,
            0xAD, 0xAE, 0xAF, 0xB0, 0xB1, 0xB2, 0xB3}


def _send(*inputs):
    if not IS_WIN or not inputs:
        return
    arr = (INPUT * len(inputs))(*inputs)
    user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def _mouse(flags, data=0):
    inp = INPUT(type=INPUT_MOUSE)
    inp.mi = MOUSEINPUT(0, 0, data & 0xFFFFFFFF, flags, 0, 0)
    return inp


def _key(vk=0, scan=0, flags=0):
    if vk in EXTENDED:
        flags |= KEYEVENTF_EXTENDEDKEY
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    return inp


# ---------- Fare ----------
def cursor_pos():
    if not IS_WIN:
        return 0, 0
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def move_to(x, y):
    if IS_WIN:
        user32.SetCursorPos(int(x), int(y))


def move_by(dx, dy, bounds):
    x, y = cursor_pos()
    left, top, w, h = bounds
    nx = min(max(x + dx, left), left + w - 1)
    ny = min(max(y + dy, top), top + h - 1)
    move_to(nx, ny)


def button(btn="left", down=True):
    flag = MOUSE_FLAGS.get((btn, bool(down)))
    if flag:
        _send(_mouse(flag))


def click(btn="left", count=1):
    for _ in range(max(1, min(int(count), 3))):
        _send(_mouse(MOUSE_FLAGS[(btn, True)]), _mouse(MOUSE_FLAGS[(btn, False)]))
        time.sleep(0.02)


def scroll(dy=0, dx=0):
    if dy:
        _send(_mouse(MOUSEEVENTF_WHEEL, int(dy)))
    if dx:
        _send(_mouse(MOUSEEVENTF_HWHEEL, int(dx)))


# ---------- Klavye ----------
def _vk_of(name):
    name = str(name).lower()
    if name in VK:
        return VK[name]
    if len(name) == 1 and IS_WIN:
        r = user32.VkKeyScanW(name)
        if r != -1:
            return r & 0xFF
    return None


def key(name, down=None):
    """down=None: bas-bırak; True/False: yalnızca bas ya da bırak."""
    vk = _vk_of(name)
    if vk is None:
        return
    if down is None:
        _send(_key(vk), _key(vk, flags=KEYEVENTF_KEYUP))
    elif down:
        _send(_key(vk))
    else:
        _send(_key(vk, flags=KEYEVENTF_KEYUP))


def hotkey(names):
    vks = [v for v in (_vk_of(n) for n in names) if v is not None]
    if not vks:
        return
    _send(*[_key(v) for v in vks])
    time.sleep(0.03)
    _send(*[_key(v, flags=KEYEVENTF_KEYUP) for v in reversed(vks)])


def type_text(text):
    """Türkçe dahil her karakteri Unicode olarak yazar."""
    for ch in str(text)[:5000]:
        if ch == "\n":
            key("enter")
            continue
        if ch == "\t":
            key("tab")
            continue
        code = ord(ch)
        units = [code] if code <= 0xFFFF else [
            0xD800 + ((code - 0x10000) >> 10), 0xDC00 + ((code - 0x10000) & 0x3FF)]
        seq = []
        for u in units:
            seq.append(_key(0, u, KEYEVENTF_UNICODE))
            seq.append(_key(0, u, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
        _send(*seq)


# ---------- Sistem işlemleri ----------
NO_WINDOW = 0x08000000


def system_action(name):
    if not IS_WIN:
        return False
    if name == "lock":
        user32.LockWorkStation()
    elif name == "sleep":
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], creationflags=NO_WINDOW)
    elif name == "shutdown":
        subprocess.Popen(["shutdown", "/s", "/t", "5"], creationflags=NO_WINDOW)
    elif name == "restart":
        subprocess.Popen(["shutdown", "/r", "/t", "5"], creationflags=NO_WINDOW)
    elif name == "cancel_shutdown":
        subprocess.Popen(["shutdown", "/a"], creationflags=NO_WINDOW)
    else:
        return False
    return True
