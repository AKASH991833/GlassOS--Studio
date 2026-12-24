"""Windows-only supervision for the optional portable taskbar helper."""
from __future__ import annotations
import csv
import ctypes as C
from ctypes import wintypes as W
import io
import os
import platform
import subprocess
import time
import winreg
from pathlib import Path
from .core import write_json
from .shellglass import TASKBAR, prepare_provider, taskbar_config, compatibility
from .windows import user32, api, EnumProc, EnumWindows, GetWindowThreadProcessId, WindowsBackend

PostMessage = api(user32, "PostMessageW", W.BOOL, W.HWND, W.UINT, W.WPARAM, W.LPARAM)

def windows_build():
    import sys
    build=sys.getwindowsversion().build
    ubr=None
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as h:
            ubr=winreg.QueryValueEx(h,"UBR")[0]
    except OSError:
        pass
    return build, ubr, platform.machine()

def guard_provider():
    WindowsBackend().guard()
    state, message=compatibility(*windows_build())
    if state=="blocked":
        raise RuntimeError(message)
    if WindowsBackend().get("transparency") == 0:
        raise RuntimeError("Enable native Transparency effects in Theme Studio before using glass.")
    return message

def external_taskbar_running():
    tasklist=Path(os.environ["WINDIR"])/"System32"/"tasklist.exe"
    result=subprocess.run([str(tasklist),"/FI","IMAGENAME eq TranslucentTB.exe","/FO","CSV","/NH"],
                          capture_output=True,text=True,errors="replace",timeout=10,check=True,
                          creationflags=subprocess.CREATE_NO_WINDOW)
    return any(row and row[0].casefold()=="translucenttb.exe" for row in csv.reader(io.StringIO(result.stdout)))

class TaskbarSession:
    def __init__(self, storage):
        self.storage=Path(storage)
        self.process=None

    @property
    def running(self):
        return self.process is not None and self.process.poll() is None

    def start(self, material, tint, color, blur):
        guard_provider()
        if self.running:
            self.stop()
        if external_taskbar_running():
            raise RuntimeError("TranslucentTB is already running. Exit it from its tray menu before enabling the managed helper.")
        exe=prepare_provider(TASKBAR,self.storage)
        write_json(exe.parent/"settings.json",taskbar_config(material,tint,color,blur))
        self.process=subprocess.Popen([str(exe)],cwd=str(exe.parent))
        time.sleep(1.5)
        if self.process.poll() is not None:
            raise RuntimeError("The portable taskbar helper exited during startup. Check the official release requirements.")
        return "Taskbar provider started. Verify the actual taskbar; exit the helper via Restore."

    def stop(self):
        if not self.running:
            return False
        pid=self.process.pid
        @EnumProc
        def callback(hwnd,_):
            value=W.DWORD()
            GetWindowThreadProcessId(hwnd,C.byref(value))
            if value.value==pid:
                PostMessage(hwnd,0x0010,0,0)
            return True
        EnumWindows(callback,0)  # includes hidden tray-owned top-level windows
        try:
            self.process.wait(timeout=8)
        except subprocess.TimeoutExpired as e:
            raise RuntimeError("Helper did not confirm graceful exit. Use its tray menu → Exit; do not forcibly stop Explorer.") from e
        return True
