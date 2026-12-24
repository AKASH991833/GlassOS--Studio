"""Read-only Windows UI and wallpaper smoke check."""
import tkinter as tk,tempfile
from types import SimpleNamespace
from glassos.wallpaper import registered_paths,wallpaper_key
from glassos.ui import Studio
print('Explorer registrations detected:',len(registered_paths()),'wallpaper present:',bool(wallpaper_key()))
with tempfile.TemporaryDirectory() as tmp:
    root=tk.Tk()
    errors=[]
    root.report_callback_exception=lambda *args:errors.append(str(args[1]))
    gui=Studio(root,object(),SimpleNamespace(active=False),tmp,preview_only=True)
    root.update()
    for material in ('clear-blur','acrylic','mica','mica-alt'):
        gui.explorer_material.set(material)
        root.update()
        assert material in gui.shell_caption.cget('text')
    assert not errors,errors
    root.destroy()
print('Dashboard render passed')
