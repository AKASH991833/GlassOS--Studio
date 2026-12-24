"""Original, single-window desktop control center with a live theme preview."""
from __future__ import annotations
import dataclasses
import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, colorchooser
from pathlib import Path

from .core import Theme, PRESETS, Engine, import_theme, export_theme
from . import __version__

BG = "#10131D"
PANEL = "#171C29"
CARD = "#1D2434"
LINE = "#303C54"
TEXT = "#EAF0FC"
MUTED = "#A8B5CC"
BLUE = "#86ABFF"
GREEN = "#8CE4C3"

def blend(a, b, t):
    return "#" + "".join(f"{round(int(a[i:i+2], 16)*(1-t)+int(b[i:i+2],16)*t):02x}" for i in (1,3,5))

class Studio:
    def __init__(self, root, backend, opacity, data_dir, *, preview_only=False):
        self.root = root
        self.engine = Engine(backend, data_dir)
        self.opacity = opacity
        self.preview_only = preview_only
        self.data_dir = Path(data_dir)
        self.root.title("GlassOS Studio")
        width = min(1130, max(890, root.winfo_screenwidth() - 80))
        height = min(850, max(680, root.winfo_screenheight() - 95))
        self.root.geometry(f"{width}x{height}")
        self.root.minsize(890, 660)
        self.root.configure(background=BG)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.windows = []
        self.status = tk.StringVar(value="Ready • no changes made.")
        self.current_page = tk.StringVar(value="Theme studio")
        self.name = tk.StringVar()
        self.vars = {}
        for f in dataclasses.fields(Theme):
            default = getattr(PRESETS[0], f.name)
            self.vars[f.name] = (tk.BooleanVar(value=default) if isinstance(default, bool) else
                                 tk.IntVar(value=default) if isinstance(default, int) else
                                 tk.StringVar(value=default))
            self.vars[f.name].trace_add("write", lambda *_: self.draw_preview())
        self.configure_style()
        self.build()
        if self.engine.pending.exists() or self.opacity.active:
            self.set_status("Recovery available • interrupted session detected.", error=True)
        else:
            try:
                if self.engine.last_theme.exists():
                    self.load_theme(import_theme(self.engine.last_theme))
            except Exception as e:
                self.set_status(str(e), error=True)
        self.update_badge()
        self.draw_preview()

    def configure_style(self):
        s = ttk.Style()
        s.theme_use("clam")
        s.configure("Glass.TCheckbutton", background=PANEL, foreground=TEXT, font=("Segoe UI", 10), padding=4)
        s.map("Glass.TCheckbutton", background=[("active", PANEL)], foreground=[("active", BLUE)])
        s.configure("Glass.Horizontal.TScale", background=PANEL, troughcolor=LINE, bordercolor=PANEL, lightcolor=BLUE, darkcolor=BLUE)
        s.configure("Glass.TCombobox", fieldbackground=CARD, background=LINE, foreground=TEXT, arrowcolor=TEXT, padding=8)
        s.map("Glass.TCombobox", fieldbackground=[("readonly", CARD)], foreground=[("readonly", TEXT)])
        self.root.option_add("*TCombobox*Listbox.background", CARD)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", "#33476F")

    def label(self, parent, text, *, color=TEXT, size=10, bold=False, bg=None, **kw):
        return tk.Label(parent, text=text, fg=color, bg=bg or parent.cget("bg"), font=("Segoe UI", size, "bold" if bold else "normal"), **kw)

    def button(self, parent, text, cmd, primary=False):
        b = tk.Button(parent, text=text, command=cmd, relief="flat", borderwidth=0,
                      background=BLUE if primary else CARD, foreground=BG if primary else TEXT,
                      activebackground="#B0C8FF" if primary else "#34435B",
                      activeforeground=BG if primary else TEXT, padx=15, pady=9,
                      font=("Segoe UI", 10, "bold"), cursor="hand2", highlightthickness=0)
        return b

    def section(self, parent, title, description=None):
        f = tk.Frame(parent, bg=PANEL, highlightbackground=LINE, highlightthickness=1, padx=17, pady=15)
        self.label(f, title, bold=True, size=13).pack(anchor="w")
        if description:
            self.label(f, description, size=9, color=MUTED, wraplength=360, justify="left").pack(anchor="w", pady=(4, 8))
        return f

    def build(self):
        sidebar = tk.Frame(self.root, bg="#131824", width=212, padx=16, pady=22)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        logo = tk.Canvas(sidebar, width=42, height=42, highlightthickness=0, bg="#131824")
        logo.pack(anchor="w")
        logo.create_polygon(3,23,21,5,39,23,21,39, fill="#364D85", outline=BLUE, width=2)
        logo.create_polygon(10,19,21,8,32,19,21,30, fill="#8FAEFF", outline="#C3D6FF")
        self.label(sidebar, "GlassOS Studio", size=16, bold=True).pack(anchor="w", pady=(10, 0))
        self.label(sidebar, "WINDOWS PERSONALIZATION", size=8, color=MUTED).pack(anchor="w", pady=(3, 25))
        self.nav = {}
        for name in ("Theme studio", "Explorer effects", "Recovery & tools"):
            btn = self.button(sidebar, name, lambda n=name: self.show(n))
            btn.pack(fill="x", pady=4)
            self.nav[name] = btn
        self.label(sidebar, "Native • Offline • User-level", size=9, color=GREEN).pack(side="bottom", anchor="w")
        self.label(sidebar, f"Version {__version__}", size=9, color=MUTED).pack(side="bottom", anchor="w", pady=(0, 6))
        self.main = tk.Frame(self.root, bg=BG, padx=23, pady=20)
        self.main.pack(side="left", fill="both", expand=True)
        header = tk.Frame(self.main, bg=BG)
        header.pack(fill="x")
        self.heading = self.label(header, "Theme studio", size=24, bold=True)
        self.heading.pack(side="left")
        self.badge = self.label(header, "", color=GREEN, size=10)
        self.badge.pack(side="right")
        self.subtitle = self.label(self.main, "Control Windows appearance from one place.", size=10, color=MUTED)
        self.subtitle.pack(anchor="w", pady=(4, 14))
        footer = tk.Frame(self.main, bg=PANEL, highlightbackground=LINE, highlightthickness=1, padx=12, pady=9)
        footer.pack(side="bottom", fill="x", pady=(12,0))
        self.status_label = tk.Label(footer, textvariable=self.status, background=PANEL, foreground=GREEN,
                                     font=("Segoe UI", 9), anchor="w", justify="left", wraplength=650)
        self.status_label.pack(side="left", fill="x", expand=True)
        self.body = tk.Frame(self.main, bg=BG)
        self.body.pack(fill="both", expand=True)
        self.pages = {}
        self.build_theme()
        self.build_explorer()
        self.build_recovery()
        self.show("Theme studio")

    def build_theme(self):
        page = tk.Frame(self.body, bg=BG)
        self.pages["Theme studio"] = page
        page.columnconfigure(0, weight=1, uniform="col")
        page.columnconfigure(1, weight=1, uniform="col")
        page.rowconfigure(1, weight=1)
        top = self.section(page, "Theme collection")
        top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0,12))
        presets = tk.Frame(top, bg=PANEL)
        presets.pack(fill="x", pady=(9,0))
        for i, p in enumerate(PRESETS):
            b = self.button(presets, p.name, lambda theme=p:self.load_theme(theme))
            b.configure(font=("Segoe UI", 9, "bold"), padx=8, pady=8)
            b.grid(row=i//3, column=i%3, sticky="ew", padx=(0,6), pady=3)
            presets.columnconfigure(i%3, weight=1)
        control_shell = tk.Frame(page, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        control_shell.grid(row=1, column=0, sticky="nsew", padx=(0,6))
        scroll_canvas = tk.Canvas(control_shell, bg=PANEL, highlightthickness=0)
        scrollbar = ttk.Scrollbar(control_shell, orient="vertical", command=scroll_canvas.yview)
        scroll_canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        scroll_canvas.pack(side="left", fill="both", expand=True)
        controls = self.section(scroll_canvas, "Windows appearance", "Native transparency respects Windows composition and accessibility.")
        controls.configure(highlightthickness=0)
        controls_id = scroll_canvas.create_window((0, 0), window=controls, anchor="nw")
        controls.bind("<Configure>", lambda _: scroll_canvas.configure(scrollregion=scroll_canvas.bbox("all")))
        scroll_canvas.bind("<Configure>", lambda e: scroll_canvas.itemconfigure(controls_id, width=e.width))
        def wheel(event):
            scroll_canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
        def bind_wheel(_):
            scroll_canvas.bind_all("<MouseWheel>", wheel)
        def unbind_wheel(_):
            scroll_canvas.unbind_all("<MouseWheel>")
        scroll_canvas.bind("<Enter>", bind_wheel)
        scroll_canvas.bind("<Leave>", unbind_wheel)
        field = tk.Frame(controls, bg=PANEL)
        field.pack(fill="x", pady=(0,4))
        self.label(field, "Theme name", color=MUTED, size=9).pack(anchor="w")
        tk.Entry(field, textvariable=self.vars["name"], bg=CARD, fg=TEXT, insertbackground=TEXT, relief="flat",
                 font=("Segoe UI", 11), highlightthickness=1, highlightbackground=LINE).pack(fill="x", ipady=5)
        for key, title in (("dark_apps","Dark apps & File Explorer"), ("dark_system","Dark Start & taskbar"),
                           ("transparency","Native transparency effects"), ("color_titlebar","Tint supported window title bars")):
            ttk.Checkbutton(controls, variable=self.vars[key], text=title, style="Glass.TCheckbutton").pack(anchor="w")
        accent = tk.Frame(controls, bg=PANEL)
        accent.pack(fill="x", pady=4)
        self.label(accent, "Title-bar accent").pack(side="left")
        self.swatch = self.button(accent, "#76A9FF", self.pick_color)
        self.swatch.pack(side="right")
        self.label(controls, "Windows Terminal", bold=True, size=12).pack(anchor="w", pady=(8,2))
        ttk.Checkbutton(controls, variable=self.vars["terminal_profile"], text="Add separate GlassOS PowerShell profile", style="Glass.TCheckbutton").pack(anchor="w")
        ttk.Checkbutton(controls, variable=self.vars["terminal_acrylic"], text="Terminal acrylic material", style="Glass.TCheckbutton").pack(anchor="w")
        self.scale(controls, "Terminal opacity", "terminal_opacity", 50)
        self.button(controls, "Apply theme to Windows", self.apply_theme, True).pack(fill="x", pady=(8,0))
        preview = self.section(page, "Appearance preview", "Illustration only — not a live capture of your desktop.")
        preview.grid(row=1, column=1, sticky="nsew", padx=(6,0))
        self.canvas = tk.Canvas(preview, bg=BG, highlightthickness=0, height=250)
        self.canvas.pack(fill="both", expand=True, pady=(6,8))
        self.canvas.bind("<Configure>", lambda _: self.draw_preview())
        self.preview_text = self.label(preview, "", color=MUTED, wraplength=390, justify="left")
        self.preview_text.pack(anchor="w")
        tools = tk.Frame(preview, bg=PANEL)
        tools.pack(fill="x", pady=(9,0))
        self.button(tools, "Import JSON", self.import_file).pack(side="left", fill="x", expand=True, padx=(0,4))
        self.button(tools, "Export JSON", self.export_file).pack(side="left", fill="x", expand=True, padx=(4,0))

    def scale(self, parent, title, key, minval):
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill="x", pady=(5,0))
        self.label(row, title, color=MUTED).pack(side="left")
        value = self.label(row, "", color=BLUE, bold=True)
        value.pack(side="right")
        var = self.vars[key]
        def update(*_):
            value.configure(text=f"{var.get()}%")
        var.trace_add("write", update)
        update()
        ttk.Scale(parent, from_=minval, to=100, variable=var, style="Glass.Horizontal.TScale", orient="horizontal",
                  command=lambda v: var.set(round(float(v)))).pack(fill="x", pady=(1,2))

    def build_explorer(self):
        page = tk.Frame(self.body, bg=BG)
        self.pages["Explorer effects"] = page
        card = self.section(page, "Experimental Explorer opacity",
            "Uses the Windows layered-window API on a selected File Explorer window. This dims the entire window, including text; it is not background-only blur.")
        card.pack(fill="x", pady=(0,12))
        self.label(card, "Choose an open File Explorer window", color=MUTED).pack(anchor="w")
        row = tk.Frame(card,bg=PANEL); row.pack(fill="x", pady=6)
        self.explorer_box = ttk.Combobox(row, state="readonly", style="Glass.TCombobox")
        self.explorer_box.pack(side="left", fill="x", expand=True, padx=(0,8))
        self.button(row, "Refresh", self.refresh_windows).pack(side="left")
        self.scale(card,"Explorer opacity","explorer_opacity",70)
        self.label(card, "Use 85–95% for readable text. Existing layered windows are skipped.", color=MUTED, size=9).pack(anchor="w", pady=(3,10))
        row = tk.Frame(card,bg=PANEL); row.pack(fill="x")
        self.button(row,"Apply to selected window", self.apply_explorer, True).pack(side="left", padx=(0,8))
        self.button(row,"Restore all Explorer windows",self.restore_explorer).pack(side="left")
        info = self.section(page,"What this does and does not do")
        info.pack(fill="both",expand=True)
        for line in ("• Applies only to ordinary explorer.exe file windows, not the taskbar or Start menu.",
                     "• Restores managed windows when GlassOS closes; close an affected window to clear the effect.",
                     "• Recovery journal helps after an interrupted session. No Explorer restart or code injection.",
                     "• Windows builds and graphics drivers can reject or render layering differently.",
                     "• For genuine background acrylic, use the native transparency and Terminal controls."):
            self.label(info,line, color=MUTED, wraplength=650, justify="left", anchor="w").pack(fill="x", pady=5)

    def build_recovery(self):
        page = tk.Frame(self.body, bg=BG)
        self.pages["Recovery & tools"] = page
        card = self.section(page,"Restore original appearance",
            "The first apply saves the exact prior registry DWORD values and the existing GlassOS Terminal fragment. Failed transactions are rolled back.")
        card.pack(fill="x",pady=(0,12))
        self.backup_status = self.label(card, "", color=GREEN, justify="left", wraplength=650)
        self.backup_status.pack(anchor="w", pady=6)
        self.button(card,"Restore original settings",self.restore_theme,True).pack(anchor="w", pady=3)
        self.button(card,"Recover interrupted transaction",self.recover).pack(anchor="w", pady=3)
        row = tk.Frame(card,bg=PANEL); row.pack(fill="x", pady=(9,0))
        self.button(row,"Open recovery folder",self.open_data).pack(side="left",padx=(0,8))
        self.button(row,"Windows color settings",lambda:self.open_settings("ms-settings:colors")).pack(side="left")
        caps = self.section(page,"Compatibility")
        caps.pack(fill="both",expand=True)
        build = sys.getwindowsversion().build if sys.platform == "win32" else "Preview only"
        for line in (f"Windows build: {build}", "Required: Windows 11 build 22000 or later.",
                     "No administrator access, shell injection, registry policy changes or network.",
                     "Start, taskbar and notification surfaces use Windows' native material only.",
                     "Terminal profile is separate; reopen Terminal to see it.",
                     "The Windows Settings app remains available for wallpaper and lock screen."):
            self.label(caps,line,color=MUTED,wraplength=650,justify="left",anchor="w").pack(fill="x",pady=4)
        self.button(caps,"Wallpaper settings",lambda:self.open_settings("ms-settings:personalization-background")).pack(anchor="w",pady=(8,0))
        self.button(caps,"Lock screen settings",lambda:self.open_settings("ms-settings:lockscreen")).pack(anchor="w",pady=4)

    def show(self,name):
        for page in self.pages.values():
            page.pack_forget()
        self.pages[name].pack(fill="both",expand=True)
        self.heading.configure(text=name)
        for key,b in self.nav.items():
            b.configure(bg="#304575" if key==name else CARD)
        self.subtitle.configure(text={
            "Theme studio":"Control Windows appearance from one place.",
            "Explorer effects":"Temporary and reversible window-level transparency.",
            "Recovery & tools":"Backup protection and compatibility information.",
        }[name])
        if name=="Explorer effects":
            self.refresh_windows()
        self.update_badge()

    def set_status(self, msg, error=False):
        self.status.set(msg)
        if hasattr(self,"status_label"):
            self.status_label.configure(fg="#FFB2AB" if error else GREEN)

    def update_badge(self):
        pending = self.engine.pending.exists()
        backup = self.engine.baseline.exists()
        self.badge.configure(text=("PREVIEW MODE" if self.preview_only else "RECOVERY NEEDED" if pending or self.opacity.active else
                                   "BACKUP PROTECTED" if backup else "READY"), fg="#FFB2AB" if pending else GREEN)
        self.backup_status.configure(text=("Interrupted transaction found. Recover before applying a new theme." if pending else
                                          "Original-settings backup exists." if backup else "No original-settings backup yet."))

    def selected_theme(self):
        return Theme.parse({k: v.get() for k,v in self.vars.items()})

    def load_theme(self, theme):
        for k,v in dataclasses.asdict(theme).items():
            self.vars[k].set(v)
        self.set_status(f"{theme.name} selected • apply to save Windows changes.")
        self.draw_preview()

    def pick_color(self):
        _, hexcolor = colorchooser.askcolor(color=self.vars["accent"].get(), parent=self.root)
        if hexcolor:
            self.vars["accent"].set(hexcolor.upper())

    def draw_preview(self):
        if not hasattr(self,"canvas"):
            return
        try:
            t = self.selected_theme()
        except (ValueError, tk.TclError, TypeError):
            return
        self.swatch.configure(text=t.accent, fg=TEXT, bg=blend(CARD,t.accent,.30))
        c=self.canvas; c.delete("all")
        w,h=max(c.winfo_width(),210),max(c.winfo_height(),210)
        # Programmatic diagram of the theme, not a replica of Windows Explorer.
        base="#10182E" if t.dark_system else "#D4E1FC"
        accent=t.accent
        for y in range(0,h,3):
            c.create_rectangle(0,y,w,y+3,fill=blend(base,accent,.10+.40*y/h),outline="")
        c.create_oval(-w*.2,-h*.25,w*.95,h*.7,fill=blend(base,accent,.35),outline="")
        c.create_oval(w*.45,h*.4,w*1.3,h*1.25,fill=blend(base,accent,.65),outline="")
        x,y,x2,y2=15,18,w-15,h-46
        surface="#171D2A" if t.dark_apps else "#EDF2FC"
        fg="#F1F5FF" if t.dark_apps else "#24334B"
        material=blend(surface,accent,.16 if t.transparency else .02)
        c.create_rectangle(x,y,x2,y2,fill=material,outline=blend(surface,accent,.55),width=1)
        c.create_rectangle(x,y,x2,y+25,fill=blend(surface,accent,.4 if t.color_titlebar else .08),outline="")
        c.create_text(x+9,y+13,text="Workspace",fill=fg,anchor="w",font=("Segoe UI",10,"bold"))
        c.create_text(x2-8,y+13,text="–   □   ×",fill=fg,anchor="e",font=("Segoe UI",9))
        c.create_rectangle(x+8,y+35,x+max(65,(x2-x)*.27),y2-8,fill=blend(surface,accent,.12),outline="")
        for i, word in enumerate(("Browse","Projects","Documents")):
            c.create_text(x+14,y+48+i*21,text=word,fill=fg,anchor="w",font=("Segoe UI",8))
        sx=x+max(76,(x2-x)*.30); cell=(x2-sx-8)/2
        for i, word in enumerate(("Files","Media","Notes","Archive")):
            cx=sx+(i%2)*cell+cell/2; cy=y+52+(i//2)*47
            if cy+19<y2:
                c.create_rectangle(cx-13,cy-8,cx+13,cy+7,fill=accent,outline="")
                c.create_rectangle(cx-13,cy-11,cx-3,cy-7,fill=accent,outline="")
                c.create_text(cx,cy+17,text=word,fill=fg,font=("Segoe UI",8))
        bar=blend(base,accent,.27 if t.transparency else .06)
        c.create_rectangle(18,h-33,w-18,h-10,fill=bar,outline=blend(bar,accent,.5))
        for i in range(5):
            p=w/2-32+i*16
            c.create_rectangle(p,h-26,p+9,h-17,fill=accent if i==0 else fg,outline="")
        self.preview_text.configure(text=f"{t.name}   •   {'Acrylic' if t.transparency else 'Opaque'} system effect   •   Terminal {t.terminal_opacity}%")

    def apply_theme(self):
        if self.preview_only:
            return self.set_status("Preview mode: no Windows settings were changed.",True)
        try:
            self.set_status(self.engine.apply(self.selected_theme()))
        except Exception as e:
            self.set_status(str(e), True)
            messagebox.showerror("Theme not applied",str(e),parent=self.root)
        self.update_badge()

    def import_file(self):
        file = filedialog.askopenfilename(parent=self.root,filetypes=[("GlassOS theme","*.json")])
        if file:
            try:
                self.load_theme(import_theme(file))
            except Exception as e:
                messagebox.showerror("Import failed",str(e),parent=self.root)

    def export_file(self):
        file=filedialog.asksaveasfilename(parent=self.root,defaultextension=".json",filetypes=[("GlassOS theme","*.json")])
        if file:
            try:
                export_theme(file,self.selected_theme())
                self.set_status("Theme exported.")
            except Exception as e:
                messagebox.showerror("Export failed",str(e),parent=self.root)

    def refresh_windows(self):
        if self.preview_only:
            self.windows=[]
        else:
            from .windows import explorer_windows
            self.windows=explorer_windows()
        self.explorer_box.configure(values=[f"{title}  [{hwnd:X}]" for hwnd,title in self.windows])
        self.explorer_box.set("")
        if self.windows:
            self.explorer_box.current(0)
        else:
            self.set_status("No open Explorer windows. Open File Explorer and refresh.")

    def apply_explorer(self):
        index=self.explorer_box.current()
        if index<0 or index>=len(self.windows):
            return self.set_status("Select an available Explorer window first.",True)
        try:
            self.opacity.apply(self.windows[index][0],int(self.vars["explorer_opacity"].get()))
            self.set_status("Explorer opacity applied. Restore here or close GlassOS.")
        except Exception as e:
            self.set_status(str(e),True)
            messagebox.showerror("Explorer effect unavailable",str(e),parent=self.root)
        self.update_badge()

    def restore_explorer(self):
        try:
            self.opacity.restore_all()
            self.set_status("Managed Explorer windows restored.")
        except Exception as e:
            self.set_status(str(e),True)
        self.update_badge()

    def restore_theme(self):
        if not messagebox.askyesno("Restore original settings","Restore the Windows values and Terminal fragment recorded before the first apply?",parent=self.root):
            return
        try:
            self.opacity.restore_all()
            changed=self.engine.restore()
            self.set_status("Original settings restored." if changed else "No saved original settings.")
        except Exception as e:
            self.set_status(str(e),True)
            messagebox.showerror("Restore incomplete",str(e),parent=self.root)
        self.update_badge()

    def recover(self):
        try:
            self.opacity.restore_all()
            changed=self.engine.recover_interrupted()
            self.set_status("Recovery completed." if changed else "No interrupted theme transaction; Explorer effects cleared.")
        except Exception as e:
            self.set_status(str(e),True)
            messagebox.showerror("Recovery incomplete",str(e),parent=self.root)
        self.update_badge()

    def open_data(self):
        if self.preview_only:
            return
        self.data_dir.mkdir(parents=True,exist_ok=True)
        os.startfile(str(self.data_dir))

    def open_settings(self,uri):
        if not self.preview_only:
            os.startfile(uri)

    def close(self):
        try:
            self.opacity.restore_all()
        except Exception as e:
            if not messagebox.askyesno("Recovery pending", f"{e}\nClose affected Explorer windows to clear the effect. Exit anyway?",parent=self.root):
                return
        self.root.destroy()
