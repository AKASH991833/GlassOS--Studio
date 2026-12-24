"""GlassOS Studio entry point."""
from __future__ import annotations
import argparse
import sys
import tkinter as tk
from tkinter import messagebox
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(description="GlassOS Studio")
    parser.add_argument("--restore", action="store_true", help="Restore original native settings without opening the dashboard")
    parser.add_argument("--files",action="store_true")
    args = parser.parse_args()
    if args.files and not args.restore:
        from glassos.files import run
        return run()
    if sys.platform != "win32":
        print("GlassOS Studio is designed for Windows 11.")
        return 1
    import msvcrt
    from glassos.windows import WindowsBackend, ExplorerOpacity, DATA_DIR, decorate_own_window
    from glassos.core import Engine
    from glassos.ui import Studio
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    root = tk.Tk()
    root.withdraw()
    lock = (DATA_DIR / "session.lock").open("a+b")
    lock.seek(0)
    if not lock.read(1):
        lock.write(b"0")
        lock.flush()
    lock.seek(0)
    try:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        messagebox.showerror("GlassOS Studio", "Another GlassOS session is running. Close it before continuing.", parent=root)
        root.destroy()
        lock.close()
        return 1
    try:
        backend = WindowsBackend()
        opacity = ExplorerOpacity(DATA_DIR / "explorer-session.json")
        if args.restore:
            opacity.restore_all()
            result = Engine(backend, DATA_DIR).restore()
            messagebox.showinfo("GlassOS Recovery", "Original settings restored." if result else "No backup found.", parent=root)
            return 0
        if sys.getwindowsversion().build < 22000:
            messagebox.showerror("Unsupported Windows", "Windows 11 build 22000 or later is required.", parent=root)
            return 1
        studio = Studio(root, backend, opacity, DATA_DIR)
        root.deiconify()
        root.update_idletasks()
        # winfo_id is Tk's child HWND; obtain the actual top-level wrapper.
        from glassos.windows import api, user32, W
        get_parent = api(user32, "GetParent", W.HWND, W.HWND)
        hwnd = get_parent(root.winfo_id()) or root.winfo_id()
        decorate_own_window(hwnd)
        root.mainloop()
        return 0
    except Exception as exc:
        messagebox.showerror("GlassOS Studio", str(exc), parent=root)
        return 1
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        lock.close()

if __name__ == "__main__":
    raise SystemExit(main())
