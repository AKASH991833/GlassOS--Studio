"""Original, single-window desktop control center with a live theme preview."""
from __future__ import annotations
import dataclasses
import os
import sys
import queue
import threading
import webbrowser
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, colorchooser
from pathlib import Path

from .core import Theme, PRESETS, Engine, import_theme, export_theme
from . import __version__
from .shellglass import (EXPLORER, TASKBAR, compatibility, prepare_provider, verify_provider,
                         explorer_config, prepare_explorer_configuration, restore_explorer_configuration, sha256_file)

BG = "#080E1B"
PANEL = "#101D31"
CARD = "#182B46"
LINE = "#2D4665"
TEXT = "#EDF6FF"
MUTED = "#A5BBD5"
BLUE = "#81C8F6"
GREEN = "#90F1CB"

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
        self.provider_storage = self.data_dir / "providers"
        self.taskbar = None
        self.shell_busy = False
        self.shell_queue = queue.Queue()
        self.explorer_package = None
        self.wall_key = None
        self.wall_sync = None
        self.registered = []
        self.registration = tk.StringVar(value="Checking Explorer registration…")
        self.sync_label = tk.StringVar(value="Follow wallpaper tint")
        self.explorer_material = tk.StringVar(value="clear-blur")
        self.taskbar_material = tk.StringVar(value="clear")
        self.tint_strength = tk.IntVar(value=76)
        self.blur_radius = tk.IntVar(value=18)
        self.shell_state = tk.StringVar(value="Preview mode — no shell changes" if preview_only else "No provider action started")
        self.build_info = "Preview environment — target 26300.10253"
        if not preview_only and sys.platform == "win32":
            from .shell_windows import TaskbarSession, windows_build
            self.taskbar = TaskbarSession(self.provider_storage)
            build, ubr, machine = windows_build()
            self.build_info = compatibility(build, ubr, machine)[1]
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
        s.configure("Glass.Vertical.TScrollbar", background=LINE, troughcolor=PANEL, arrowcolor=MUTED, bordercolor=PANEL)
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
        sidebar = tk.Frame(self.root, bg="#0D182A", width=212, padx=16, pady=22)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        logo = tk.Canvas(sidebar, width=42, height=42, highlightthickness=0, bg="#0D182A")
        logo.pack(anchor="w")
        logo.create_polygon(3,23,21,5,39,23,21,39, fill="#364D85", outline=BLUE, width=2)
        logo.create_polygon(10,19,21,8,32,19,21,30, fill="#8FAEFF", outline="#C3D6FF")
        self.label(sidebar, "GlassOS Studio", size=16, bold=True).pack(anchor="w", pady=(10, 0))
        self.label(sidebar, "WINDOWS PERSONALIZATION", size=8, color=MUTED).pack(anchor="w", pady=(3, 25))
        self.nav = {}
        for name in ("Glass engine", "Theme studio", "Explorer effects", "Recovery & tools"):
            btn = self.button(sidebar, name, lambda n=name: self.show(n))
            btn.pack(fill="x", pady=4)
            self.nav[name] = btn
        self.label(sidebar, "Native • Opt-in providers", size=9, color=GREEN).pack(side="bottom", anchor="w")
        self.label(sidebar, f"Version {__version__}", size=9, color=MUTED).pack(side="bottom", anchor="w", pady=(0, 6))
        self.main = tk.Frame(self.root, bg=BG, padx=23, pady=20)
        self.main.pack(side="left", fill="both", expand=True)
        header = tk.Frame(self.main, bg=BG)
        header.pack(fill="x")
        self.heading = self.label(header, "Glass engine", size=24, bold=True)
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
        self.build_glass()
        self.build_theme()
        self.build_explorer()
        self.build_recovery()
        self.show("Glass engine")


    def build_glass(self):
        page=tk.Frame(self.body,bg=BG)
        self.pages["Glass engine"]=page
        page.columnconfigure(0,weight=1,uniform="g")
        page.columnconfigure(1,weight=1,uniform="g")
        page.rowconfigure(1,weight=1)
        summary=tk.Frame(page,bg="#142942",highlightbackground="#49739D",highlightthickness=1,padx=15,pady=11)
        summary.grid(row=0,columnspan=2,sticky="ew",pady=(0,12))
        self.label(summary,"Background glass · crystal-clear foreground",size=14,bold=True).pack(anchor="w")
        self.label(summary,self.build_info,color="#F2CD91",size=9,wraplength=730,justify="left").pack(anchor="w",pady=(5,0))
        # scrollable control panel so all setup actions stay reachable on 15-inch laptops.
        outer=tk.Frame(page,bg=PANEL,highlightbackground=LINE,highlightthickness=1)
        outer.grid(row=1,column=0,sticky="nsew",padx=(0,7))
        scroll=tk.Canvas(outer,bg=PANEL,highlightthickness=0)
        sb=ttk.Scrollbar(outer,orient="vertical",command=scroll.yview,style="Glass.Vertical.TScrollbar")
        scroll.configure(yscrollcommand=sb.set)
        sb.pack(side="right",fill="y")
        scroll.pack(side="left",fill="both",expand=True)
        content=tk.Frame(scroll,bg=PANEL,padx=15,pady=13)
        item=scroll.create_window((0,0),window=content,anchor="nw")
        scroll.bind("<Configure>",lambda e:scroll.itemconfigure(item,width=e.width))
        content.bind("<Configure>",lambda e:scroll.configure(scrollregion=scroll.bbox("all")))
        scroll.bind("<Enter>",lambda _:scroll.bind_all("<MouseWheel>",lambda e:scroll.yview_scroll(-1 if e.delta>0 else 1,"units")))
        scroll.bind("<Leave>",lambda _:scroll.unbind_all("<MouseWheel>"))
        self.label(content,"Windows File Explorer background",size=13,bold=True).pack(anchor="w")
        self.label(content,"ExplorerBlurMica 2.1.0 · publisher setup required; 26H2 experimental",color=MUTED,size=9,wraplength=360,justify="left").pack(anchor="w",pady=(3,7))
        tk.Label(content,textvariable=self.registration,bg=PANEL,fg=BLUE,justify="left",wraplength=340).pack(anchor="w",pady=(0,7))
        self.material_options(content,self.explorer_material,("clear-blur","acrylic","mica","mica-alt"))
        self.button(content,"Apply to Windows Explorer",self.apply_provider_config,True).pack(fill="x",pady=(8,0))
        self.button(content,"Get Explorer extension",self.prepare_explorer).pack(fill="x",pady=(9,3))
        row=tk.Frame(content,bg=PANEL);row.pack(fill="x",pady=(1,3))
        self.button(row,"Check setup",self.check_registration).pack(side="left",fill="x",expand=True,padx=(0,3))
        self.button(row,"Restore config",self.restore_provider_config).pack(side="left",fill="x",expand=True)
        row=tk.Frame(content,bg=PANEL);row.pack(fill="x",pady=(1,0))
        self.button(row,"Setup / uninstall guide",lambda:webbrowser.open("https://github.com/Maplespe/ExplorerBlurMica#how-to-use")).pack(side="left",fill="x",expand=True,padx=(0,3))
        self.button(row,"Export INI",self.export_explorer_ini).pack(side="left",fill="x",expand=True)
        tk.Frame(content,bg=LINE,height=1).pack(fill="x",pady=13)
        self.button(content,"Open Windows Explorer",self.launch_explorer).pack(fill="x",pady=(0,9))
        self.label(content,"Taskbar background",size=13,bold=True).pack(anchor="w")
        self.label(content,"TranslucentTB 2026.4 · optional portable runtime",color=MUTED,size=9,wraplength=360,justify="left").pack(anchor="w",pady=(3,7))
        self.material_options(content,self.taskbar_material,("clear","blur","acrylic","normal"))
        row=tk.Frame(content,bg=PANEL);row.pack(fill="x",pady=(9,3))
        self.button(row,"Enable taskbar glass",self.start_taskbar,True).pack(side="left",fill="x",expand=True,padx=(0,3))
        self.button(row,"Restore taskbar",self.stop_taskbar).pack(side="left",fill="x",expand=True)
        tk.Frame(content,bg=LINE,height=1).pack(fill="x",pady=13)
        self.label(content,"Material controls",size=13,bold=True).pack(anchor="w")
        for title,var,maximum in (("Tint strength",self.tint_strength,220),("Taskbar blur radius",self.blur_radius,50)):
            line=tk.Frame(content,bg=PANEL);line.pack(fill="x",pady=(8,1))
            self.label(line,title,color=MUTED).pack(side="left")
            value=self.label(line,str(var.get()),color=BLUE,bold=True)
            value.pack(side="right")
            var.trace_add("write",lambda *args,v=var,l=value:(l.configure(text=str(v.get())),self.draw_shell_preview()))
            ttk.Scale(content,from_=0,to=maximum,variable=var,style="Glass.Horizontal.TScale",orient="horizontal",
                      command=lambda x,v=var:v.set(round(float(x)))).pack(fill="x")
        self.label(content,"Enable native transparency in Theme Studio. Start menu and notification styling remain native-only.",
                   color=MUTED,size=9,wraplength=360,justify="left").pack(anchor="w",pady=(10,2))
        self.button(content,"Open Glass Files",self.open_files,True).pack(fill="x")
        self.label(content,"Separate glass browser · real folders · no extension needed",size=9,color=MUTED,wraplength=360,justify="left").pack(anchor="w",pady=(4,12))
        preview=self.section(page,"Wallpaper preview","Simulated glass · Windows may also blur windows behind Explorer.")
        tk.Button(preview,textvariable=self.sync_label,command=self.toggle_sync,bg=CARD,fg=TEXT,relief="flat",pady=7).pack(fill="x",side="bottom")
        if not self.preview_only:
            self.root.after(300,self.check_registration)
            self.root.after(100,self.refresh_wallpaper)
        preview.grid(row=1,column=1,sticky="nsew",padx=(7,0))
        self.shell_canvas=tk.Canvas(preview,bg=BG,highlightthickness=0,height=300)
        self.shell_canvas.pack(fill="both",expand=True,pady=(6,8))
        self.shell_canvas.bind("<Configure>",lambda _:self.draw_shell_preview())
        self.shell_caption=self.label(preview,"",size=10,color=BLUE,wraplength=380,justify="left")
        self.shell_caption.pack(anchor="w")
        tk.Label(preview,textvariable=self.shell_state,bg=PANEL,fg=GREEN,font=("Segoe UI",9),wraplength=380,justify="left").pack(anchor="w",pady=(7,0))
        for v in (self.explorer_material,self.taskbar_material):
            v.trace_add("write",lambda *_:self.draw_shell_preview())

    def material_options(self,parent,var,values):
        select=ttk.Combobox(parent,textvariable=var,values=values,state="readonly",style="Glass.TCombobox")
        select.pack(fill="x")

    def draw_shell_preview(self):
        if not hasattr(self,"shell_canvas"):return
        c=self.shell_canvas
        c.delete("all")
        w=max(c.winfo_width(),240);h=max(c.winfo_height(),250)
        # Compose a real blurred/tinted image for the material illustration.
        from .preview import backdrop
        mode=self.explorer_material.get()
        visual=backdrop(w,h,mode,self.tint_strength.get(),
                        self.taskbar_material.get(),self.blur_radius.get(),self.wall_key)
        if visual is not None:
            from PIL import ImageTk
            self.shell_photo=ImageTk.PhotoImage(visual)
            c.create_image(0,0,anchor="nw",image=self.shell_photo)
        else:
            for y in range(0,h,2):
                c.create_rectangle(0,y,w,y+2,fill=blend("#15395F","#543875",y/h),outline="")
        left,top,right,bottom=12,32,w-12,h-51
        if bottom<top+80:return
        alpha=.26+self.tint_strength.get()/255*.52
        c.create_rectangle(left,top,right,bottom,outline="#B8DDFB",width=1)
        c.create_rectangle(left+1,top+1,right-1,top+33,fill=blend("#2D5784","#122238",alpha),outline="")
        c.create_text(left+10,top+17,text="Glass workspace",fill="#F2FAFF",anchor="w",font=("Segoe UI",10,"bold"))
        c.create_text(right-8,top+17,text="−   □   ×",fill="#FFFFFF",anchor="e",font=("Segoe UI",9))
        side=min(100,(right-left)*.32)
        c.create_rectangle(left+6,top+41,left+side,bottom-7,fill=blend("#264A70","#101C31",alpha),outline="#51799D")
        for i,label in enumerate(("Home","Projects","Documents","Pictures")):
            c.create_text(left+13,top+54+i*22,text=label,fill="#F7FCFF",anchor="w",font=("Segoe UI",8))
        width=right-left-side-6
        for i,label in enumerate(("Projects","Media","Notes","Archive")):
            cx=left+side+(i%2+.5)*width/2;cy=top+67+(i//2)*65
            if cy+26<bottom:
                c.create_rectangle(cx-19,cy-11,cx+19,cy+11,fill="#B7E2FF",outline="#E2F4FF")
                c.create_polygon(cx-19,cy-11,cx-19,cy-15,cx-5,cy-15,cx,cy-11,fill="#E0F5FF",outline="")
                c.create_text(cx,cy+23,text=label,fill="#FFFFFF",font=("Segoe UI",8,"bold"))
        bar=self.taskbar_material.get()
        if bar!="clear":
            c.create_rectangle(16,h-36,w-16,h-10,outline="#6089AD")
        for i,col in enumerate(("#BEEAFF","#87CBFF","#BDECCF","#FFE9A6","#D3BDFF")):
            x=w/2-46+i*23
            c.create_rectangle(x,h-28,x+12,h-16,fill=col,outline="")
        source="Desktop wallpaper" if self.wall_key else "Sample background"
        self.shell_caption.configure(text=f"{source}  •  Explorer: {mode}  •  Taskbar: {bar}")

    def launch_explorer(self):
        if not self.preview_only:
            os.startfile(str(Path.home()))

    def check_registration(self):
        if self.preview_only:return
        if self.shell_busy:
            self.root.after(1000,self.check_registration)
            return
        from .wallpaper import registered_paths
        def done(paths):
            self.registered=paths
            self.registration.set("Registered · appearance unverified" if len(paths)==1 else
                                  "Multiple registrations detected. Check publisher setup." if paths else
                                  "Registration not detected. Get the extension, then follow setup.")
            self.shell_state.set("Registration checked. No settings changed.")
        self.shell_action(registered_paths,done)

    def stop_sync(self):
        self.wall_sync=None
        self.sync_label.set("Follow wallpaper tint")

    def refresh_wallpaper(self):
        from .wallpaper import wallpaper_key,sample,adaptive_tint
        try:
            key=wallpaper_key()
            if key!=self.wall_key:
                image=sample(key)
                self.wall_key=key if image is not None else None
                self.draw_shell_preview()
                if self.wall_sync and image is not None:
                    from .shell_windows import guard_provider
                    guard_provider()
                    tint=adaptive_tint(image,self.engine.backend.get("apps_light")!=0)
                    if self.wall_sync.apply(tint):
                        self.tint_strength.set(tint)
                        self.shell_state.set("Wallpaper tint updated. Reopen Explorer to refresh.")
        except Exception as e:
            self.stop_sync()
            self.shell_state.set(str(e))
        finally:
            self.root.after(5000,self.refresh_wallpaper)

    def toggle_sync(self):
        if self.wall_sync:
            self.stop_sync()
            self.shell_state.set("Automatic tint stopped. Last configuration retained.")
            return
        if self.preview_only:return
        from .wallpaper import Sync,sample,adaptive_tint
        from .shell_windows import guard_provider
        image=sample(self.wall_key)
        if image is None:
            self.shell_state.set("Choose a local picture as your Windows wallpaper first.")
            return
        if not messagebox.askyesno("Follow wallpaper","While GlassOS is open, adjust Explorer tint for each new wallpaper. This writes config.ini locally. Reopen Explorer to see changes. Continue?",parent=self.root):return
        try:
            guard_provider()
            binary=self._choose_installed()
            if not binary:return
            sync=Sync(binary,self.explorer_material.get(),sha256_file(binary))
            tint=adaptive_tint(image,self.engine.backend.get("apps_light")!=0)
            sync.apply(tint)
            self.tint_strength.set(tint)
            self.wall_sync=sync
            self.sync_label.set("Stop automatic tint")
            self.shell_state.set("Following wallpaper while open. Reopen Explorer to refresh.")
        except Exception as e:
            messagebox.showerror("Wallpaper sync",str(e),parent=self.root)

    def shell_action(self,work,done=None):
        if self.preview_only:
            self.shell_state.set("Preview only — no downloads or changes.");return
        if self.shell_busy:
            self.set_status("A provider operation is already running.",True);return
        self.shell_busy=True
        self.shell_state.set("Working… please wait")
        def run():
            try:self.shell_queue.put((True,work(),done))
            except Exception as e:self.shell_queue.put((False,str(e),None))
        threading.Thread(target=run,daemon=True).start()
        self.root.after(100,self.poll_shell_action)

    def poll_shell_action(self):
        try:ok,result,done=self.shell_queue.get_nowait()
        except queue.Empty:
            self.root.after(100,self.poll_shell_action);return
        self.shell_busy=False
        if ok:
            self.shell_state.set("Operation completed — verify appearance on Windows.")
            if done:
                try:done(result)
                except Exception as e:self.set_status(str(e),True)
            else:self.set_status(str(result))
        else:
            self.shell_state.set("Provider operation blocked or failed.")
            self.set_status(str(result),True)
            messagebox.showerror("Glass provider",str(result),parent=self.root)

    def provider_consent(self,name):
        if self.preview_only:
            self.shell_state.set("Preview only — no shell changes.");return False
        return messagebox.askyesno("Optional glass provider",
            f"{name} is third-party software obtained directly from its publisher. It modifies Windows shell appearance. "
            "Your build may be incompatible; test one surface in a Windows VM first. The archive must pass the publisher SHA-256 check. Continue?",
            parent=self.root)

    def open_files(self):
        import subprocess
        if self.preview_only:
            return
        try:
            from .windows import high_contrast
            if high_contrast():
                raise RuntimeError("High Contrast is active. Use Windows Explorer for accessible browsing.")
            cmd=[sys.executable]
            env=os.environ.copy()
            if getattr(sys,"frozen",False):
                env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
            else:
                cmd.append(str(Path(__file__).resolve().parents[1]/"app.py"))
            subprocess.Popen(cmd+["--files"],env=env)
            self.set_status("Opening a separate Glass Files window. Windows Explorer stays unchanged.")
        except Exception as exc:
            messagebox.showerror("Glass Files",str(exc),parent=self.root)

    def prepare_explorer(self):
        if not self.provider_consent(EXPLORER.name):return
        mode,tint,color=self.explorer_material.get(),self.tint_strength.get(),"#132543"
        def work():
            from .shell_windows import guard_provider
            guard_provider()
            binary=prepare_provider(EXPLORER,self.provider_storage)
            from .wallpaper import registered_paths
            if binary not in registered_paths():
                prepare_explorer_configuration(binary,mode,tint,color)
            return binary
        def done(binary):
            self.explorer_package=binary
            self.set_status("Verified Explorer package prepared. Registration is deliberately NOT performed on your unverified build.")
            messagebox.showinfo("Explorer setup",
                "Verified files ready. If already registered, click Check setup. Otherwise test in a VM first. Keep the extracted folder in a permanent location, run the publisher’s register.cmd as administrator, reopen Explorer and click Check setup. "
                "The GlassOS app does not register the DLL or restart Explorer automatically. For removal, use the publisher's uninstall instructions.",
                parent=self.root)
            os.startfile(str(binary.parent))
        self.shell_action(work,done)

    def _choose_installed(self):
        if self.preview_only:
            self.shell_state.set("Preview only.");return None
        try:
            official=verify_provider(EXPLORER,self.provider_storage/f"{EXPLORER.key}-{EXPLORER.version}")
        except Exception as e:
            messagebox.showerror("Explorer provider","Prepare the verified official package first. "+str(e),parent=self.root);return None
        from .wallpaper import registered_paths
        paths=registered_paths()
        if len(paths)!=1:
            messagebox.showinfo("Explorer setup","Expected one registered ExplorerBlurMica extension. Complete publisher setup and click Check setup.",parent=self.root)
            return None
        path=paths[0]
        if not path.is_file():
            messagebox.showerror("Explorer setup","Registered DLL is missing. Repair publisher setup.",parent=self.root)
            return None
        if path.name.casefold()!=EXPLORER.binary.casefold() or sha256_file(path)!=sha256_file(official):
            messagebox.showerror("Explorer provider","Selected DLL does not match the verified official version.",parent=self.root);return None
        return path

    def apply_provider_config(self):
        if not self.provider_consent(EXPLORER.name):return
        binary=self._choose_installed()
        if not binary:return
        try:
            from .shell_windows import guard_provider
            guard_provider()
            self.stop_sync()
            config=prepare_explorer_configuration(binary,self.explorer_material.get(),self.tint_strength.get(),"#132543")
            self.set_status(f"Config saved to {config.name}. Reopen Explorer. Registration and appearance have not been verified.")
        except RuntimeError as e:
            messagebox.showerror("Explorer",str(e),parent=self.root)
        except OSError:
            messagebox.showwarning("Configuration permissions","This provider folder is protected. Use Export INI, then replace config.ini through Windows Explorer with your permission. Back up the old config first.",parent=self.root)

    def restore_provider_config(self):
        binary=self._choose_installed()
        if not binary:return
        try:
            self.stop_sync()
            restored=restore_explorer_configuration(binary)
            self.set_status("Original provider configuration restored. Reopen Explorer." if restored else "No GlassOS provider config backup exists.")
        except OSError as e:messagebox.showerror("Restore config",str(e),parent=self.root)

    def export_explorer_ini(self):
        file=filedialog.asksaveasfilename(parent=self.root,initialfile="config.ini",defaultextension=".ini",
                                         filetypes=[("INI file","*.ini")])
        if file:
            from .core import atomic_write
            try:
                atomic_write(Path(file),explorer_config(self.explorer_material.get(),self.tint_strength.get()))
                self.set_status("Explorer background configuration exported.")
            except Exception as e:messagebox.showerror("Export INI",str(e),parent=self.root)

    def start_taskbar(self):
        if not self.provider_consent(TASKBAR.name):return
        values=(self.taskbar_material.get(),self.tint_strength.get(),"#132543",self.blur_radius.get())
        self.shell_action(lambda:self.taskbar.start(*values))

    def stop_taskbar(self):
        if self.preview_only:return
        self.shell_action(lambda:"Managed taskbar helper exited. Check the default taskbar." if self.taskbar.stop()
                          else "No managed helper is running. Exit any orphaned helper using its own tray menu.")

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
                     "Native controls need no admin. Optional external providers need explicit setup.",
                     "Custom Start / notification styling is not enabled on unverified builds.",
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
            "Glass engine":"Background glass for supported Windows shell surfaces.",
            "Theme studio":"Control Windows appearance from one place.",
            "Explorer effects":"Temporary and reversible window-level transparency.",
            "Recovery & tools":"Backup protection and compatibility information.",
        }[name])
        if name=="Explorer effects":
            self.refresh_windows()
        self.update_badge()
        if name=="Glass engine":
            self.draw_shell_preview()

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
            if self.taskbar and self.taskbar.running:
                self.taskbar.stop()
            self.opacity.restore_all()
            changed=self.engine.restore()
            self.set_status("Native settings restored. Explorer provider requires its own publisher uninstall." if changed else "No native backup found.")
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
        if self.shell_busy:
            messagebox.showinfo("GlassOS Studio", "Please wait for the current provider operation to finish.", parent=self.root)
            return
        try:
            if self.taskbar and self.taskbar.running:
                self.taskbar.stop()
            self.opacity.restore_all()
        except Exception as e:
            if not messagebox.askyesno("Recovery pending", f"{e}\nExit the managed taskbar helper via its tray menu or close affected Explorer windows as appropriate. Exit anyway?",parent=self.root):
                return
        self.root.destroy()
