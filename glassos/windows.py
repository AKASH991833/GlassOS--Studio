"""Windows 11 backend. Current-user keys, no DLL injection or elevation."""
from __future__ import annotations
import ctypes as C
from ctypes import wintypes as W
import os
import sys
from pathlib import Path
from .core import REGISTRY_KEYS, atomic_write

if sys.platform != "win32":
    raise RuntimeError("Windows backend requires Windows 11.")

import winreg

DATA_DIR = Path(os.environ["LOCALAPPDATA"]) / "GlassOS Studio"
FRAGMENT = Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "Windows Terminal" / "Fragments" / "GlassOSStudio" / "profile.json"
user32 = C.WinDLL("user32", use_last_error=True)
kernel32 = C.WinDLL("kernel32", use_last_error=True)
dwmapi = C.WinDLL("dwmapi", use_last_error=True)

def api(lib, name, restype, *args):
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = restype, args
    return fn

SendMessageTimeout = api(user32, "SendMessageTimeoutW", C.c_ssize_t, W.HWND, W.UINT, W.WPARAM, W.LPARAM, W.UINT, W.UINT, C.POINTER(C.c_size_t))
IsWindow = api(user32, "IsWindow", W.BOOL, W.HWND)
IsWindowVisible = api(user32, "IsWindowVisible", W.BOOL, W.HWND)
GetClassName = api(user32, "GetClassNameW", C.c_int, W.HWND, W.LPWSTR, C.c_int)
GetWindowText = api(user32, "GetWindowTextW", C.c_int, W.HWND, W.LPWSTR, C.c_int)
GetWindowThreadProcessId = api(user32, "GetWindowThreadProcessId", W.DWORD, W.HWND, C.POINTER(W.DWORD))
SetLayeredWindowAttributes = api(user32, "SetLayeredWindowAttributes", W.BOOL, W.HWND, W.COLORREF, W.BYTE, W.DWORD)
GetLayeredWindowAttributes = api(user32, "GetLayeredWindowAttributes", W.BOOL, W.HWND, C.POINTER(W.COLORREF), C.POINTER(W.BYTE), C.POINTER(W.DWORD))
if C.sizeof(C.c_void_p) == 8:
    GetWindowLong = api(user32, "GetWindowLongPtrW", C.c_ssize_t, W.HWND, C.c_int)
    SetWindowLong = api(user32, "SetWindowLongPtrW", C.c_ssize_t, W.HWND, C.c_int, C.c_ssize_t)
else:
    GetWindowLong = api(user32, "GetWindowLongW", C.c_long, W.HWND, C.c_int)
    SetWindowLong = api(user32, "SetWindowLongW", C.c_long, W.HWND, C.c_int, C.c_long)
RedrawWindow = api(user32, "RedrawWindow", W.BOOL, W.HWND, C.c_void_p, W.HANDLE, W.UINT)
EnumProc = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
EnumWindows = api(user32, "EnumWindows", W.BOOL, EnumProc, W.LPARAM)
OpenProcess = api(kernel32, "OpenProcess", W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
CloseHandle = api(kernel32, "CloseHandle", W.BOOL, W.HANDLE)
GetProcessTimes = api(kernel32, "GetProcessTimes", W.BOOL, W.HANDLE, C.POINTER(W.FILETIME), C.POINTER(W.FILETIME), C.POINTER(W.FILETIME), C.POINTER(W.FILETIME))
QueryFullProcessImageName = api(kernel32, "QueryFullProcessImageNameW", W.BOOL, W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD))
SPI = api(user32, "SystemParametersInfoW", W.BOOL, W.UINT, W.UINT, C.c_void_p, W.UINT)
DwmSetWindowAttribute = api(dwmapi, "DwmSetWindowAttribute", C.c_long, W.HWND, W.DWORD, C.c_void_p, W.DWORD)
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x80000
LWA_ALPHA = 2

class HighContrast(C.Structure):
    _fields_ = [("cbSize", W.UINT), ("dwFlags", W.DWORD), ("lpszDefaultScheme", W.LPWSTR)]

def high_contrast():
    state = HighContrast()
    state.cbSize = C.sizeof(state)
    if not SPI(0x0042, state.cbSize, C.byref(state), 0):
        raise C.WinError(C.get_last_error())
    return bool(state.dwFlags & 1)


class WindowsBackend:
    def guard(self):
        if sys.getwindowsversion().build < 22000:
            raise RuntimeError("Windows 11 (build 22000+) is required.")
        if high_contrast():
            raise RuntimeError("Windows High Contrast is enabled. GlassOS will not override accessibility settings.")

    def get(self, key):
        path, name = REGISTRY_KEYS[key]
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as h:
                value, kind = winreg.QueryValueEx(h, name)
        except FileNotFoundError:
            return None
        if kind != winreg.REG_DWORD:
            raise RuntimeError(f"Unexpected type for {name}; no changes made.")
        return value

    def set(self, key, value):
        path, name = REGISTRY_KEYS[key]
        if value is None:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as h:
                    winreg.DeleteValue(h, name)
            except FileNotFoundError:
                pass
        else:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as h:
                winreg.SetValueEx(h, name, 0, winreg.REG_DWORD, value)

    def read_terminal(self):
        try:
            with FRAGMENT.open("rb") as f:
                content = f.read(131073)
        except FileNotFoundError:
            return None
        if len(content) > 131072:
            raise RuntimeError("Existing GlassOS Terminal fragment exceeds backup limit.")
        return content

    def write_terminal(self, content):
        if content is None:
            FRAGMENT.unlink(missing_ok=True)
        else:
            atomic_write(FRAGMENT, content)

    def refresh(self):
        message = C.create_unicode_buffer("ImmersiveColorSet")
        result = C.c_size_t()
        # A timed-out app is not a failure to write settings. Reopening/sign-out
        # can be needed; do not forcibly restart Explorer.
        SendMessageTimeout(0xFFFF, 0x001A, 0, C.addressof(message), 0x0002, 200, C.byref(result))


def identity(hwnd):
    if not IsWindow(hwnd):
        return None
    cls = C.create_unicode_buffer(256)
    GetClassName(hwnd, cls, len(cls))
    if cls.value not in ("CabinetWClass", "ExploreWClass"):
        return None
    pid = W.DWORD()
    GetWindowThreadProcessId(hwnd, C.byref(pid))
    handle = OpenProcess(0x1000, False, pid.value)
    if not handle:
        return None
    try:
        name = C.create_unicode_buffer(32768)
        length = W.DWORD(len(name))
        if not QueryFullProcessImageName(handle, 0, name, C.byref(length)):
            return None
        if os.path.normcase(name.value) != os.path.normcase(str(Path(os.environ["WINDIR"]) / "explorer.exe")):
            return None
        created, exited, kernel, user = W.FILETIME(), W.FILETIME(), W.FILETIME(), W.FILETIME()
        if not GetProcessTimes(handle, C.byref(created), C.byref(exited), C.byref(kernel), C.byref(user)):
            return None
        return {"pid": pid.value, "created": (created.dwHighDateTime << 32) | created.dwLowDateTime, "class": cls.value}
    finally:
        CloseHandle(handle)


def explorer_windows():
    found = []
    @EnumProc
    def callback(hwnd, _):
        if IsWindowVisible(hwnd) and identity(hwnd):
            buf = C.create_unicode_buffer(512)
            GetWindowText(hwnd, buf, len(buf))
            found.append((int(hwnd), buf.value or "File Explorer"))
        return True
    EnumWindows(callback, 0)
    return found


def get_style(hwnd):
    C.set_last_error(0)
    style = GetWindowLong(hwnd, GWL_EXSTYLE)
    if not style and C.get_last_error():
        raise C.WinError(C.get_last_error())
    return style


def set_style(hwnd, style):
    C.set_last_error(0)
    result = SetWindowLong(hwnd, GWL_EXSTYLE, style)
    if result == 0 and C.get_last_error():
        raise C.WinError(C.get_last_error())


def current_alpha(hwnd):
    key, alpha, flags = W.COLORREF(), W.BYTE(), W.DWORD()
    if GetLayeredWindowAttributes(hwnd, C.byref(key), C.byref(alpha), C.byref(flags)) and flags.value == LWA_ALPHA:
        return alpha.value
    return None


class ExplorerOpacity:
    """Experimental whole-window opacity, never taskbar or arbitrary process.

    Only add WS_EX_LAYERED to previously non-layered Explorer windows.
    Journal before modifying; clear only that bit, preserving unrelated styles.
    """
    def __init__(self, journal):
        from .core import read_json
        self.journal = Path(journal)
        self.active = {}
        if self.journal.exists():
            raw = read_json(self.journal)
            if type(raw) is not dict:
                raise ValueError("Invalid Explorer recovery journal.")
            for key, value in raw.items():
                if not key.isdecimal() or type(value) is not dict or set(value) != {"identity", "alpha"} or type(value["alpha"]) is not int or not 178 <= value["alpha"] <= 255:
                    raise ValueError("Invalid Explorer recovery record.")
            self.active = raw

    def _save(self):
        from .core import write_json
        if self.active:
            write_json(self.journal, self.active)
        else:
            self.journal.unlink(missing_ok=True)

    def apply(self, hwnd, percent):
        if type(percent) is not int or not 70 <= percent <= 100:
            raise ValueError("Explorer opacity must be 70–100%.")
        WindowsBackend().guard()
        ident = identity(hwnd)
        if ident is None or not IsWindowVisible(hwnd):
            raise RuntimeError("Selected Explorer window is no longer available.")
        key = str(hwnd)
        if key in self.active:
            self.restore_one(hwnd)
            if key in self.active:
                raise RuntimeError("Cannot safely restore previous effect.")
        if percent == 100:
            return
        style = get_style(hwnd)
        if style & WS_EX_LAYERED:
            raise RuntimeError("Window already uses layered rendering; skipped.")
        alpha = round(percent * 255 / 100)
        self.active[key] = {"identity": ident, "alpha": alpha}
        self._save()
        try:
            set_style(hwnd, style | WS_EX_LAYERED)
            if not SetLayeredWindowAttributes(hwnd, 0, alpha, LWA_ALPHA):
                raise C.WinError(C.get_last_error())
            if current_alpha(hwnd) != alpha:
                raise RuntimeError("Windows did not confirm requested opacity.")
        except Exception:
            # Roll back only the bit we added as long as identity still matches.
            if identity(hwnd) == ident:
                set_style(hwnd, get_style(hwnd) & ~WS_EX_LAYERED)
                RedrawWindow(hwnd, None, None, 0x0185)
            self.active.pop(key, None)
            self._save()
            raise

    def restore_one(self, hwnd):
        key = str(hwnd)
        record = self.active.get(key)
        if record is None:
            return
        if identity(hwnd) == record["identity"]:
            style = get_style(hwnd)
            if style & WS_EX_LAYERED:
                # An unrelated tool's changed opacity is not ours to alter.
                alpha = current_alpha(hwnd)
                if alpha not in (None, record["alpha"]):
                    raise RuntimeError("Explorer opacity changed externally. Close the window to reset it.")
                set_style(hwnd, style & ~WS_EX_LAYERED)
                RedrawWindow(hwnd, None, None, 0x0185)
        self.active.pop(key, None)
        self._save()

    def restore_all(self):
        errors = []
        for key in list(self.active):
            try:
                self.restore_one(int(key))
            except Exception as e:
                errors.append(str(e))
        if errors:
            raise RuntimeError("; ".join(errors))


def decorate_own_window(hwnd):
    # These attributes affect only this application; unsupported builds ignore them.
    dark = C.c_int(1)
    rounded = C.c_int(2)
    DwmSetWindowAttribute(hwnd, 20, C.byref(dark), C.sizeof(dark))
    DwmSetWindowAttribute(hwnd, 33, C.byref(rounded), C.sizeof(rounded))
