"""
installer.py - Setup fuer OneNote-Export (ohne Python lauffaehig, wird mit PyInstaller gebaut).

Installiert fuer den aktuellen Benutzer (keine Administratorrechte):
  %LOCALAPPDATA%\\Programs\\OneNote-Export
  Startmenue-Verknuepfung, optional Desktop-Verknuepfung
  Eintrag unter "Installierte Apps" mit Deinstallation
"""
import os
import shutil
import subprocess
import sys
import threading
import zipfile

from i18n import t

APP = "OneNote-Export"
VERSION = "1.0"
REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\OneNoteExport"
TARGET = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "Programs", APP)
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def res(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def ps(cmd):
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", cmd],
                          capture_output=True, creationflags=NOWIN, timeout=60)


def make_shortcuts(exe, desktop):
    q = lambda s: s.replace("'", "''")
    cmd = ("$w = New-Object -ComObject WScript.Shell; "
           "$targets = @([Environment]::GetFolderPath('Programs'))%s; "
           "foreach ($d in $targets) { $l = $w.CreateShortcut((Join-Path $d '%s.lnk')); "
           "$l.TargetPath = '%s'; $l.WorkingDirectory = '%s'; $l.IconLocation = '%s,0'; "
           "$l.Description = '%s'; $l.Save() }") % (
        " + @([Environment]::GetFolderPath('Desktop'))" if desktop else "", APP, q(exe), q(os.path.dirname(exe)), q(exe),
        q(t("lnk_desc")))
    ps(cmd)


UNINSTALL_PS = r'''$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Windows.Forms
$r = [System.Windows.Forms.MessageBox]::Show('__ASK__', 'OneNote-Export', 'YesNo', 'Question')
if ($r -ne 'Yes') { exit }
Get-Process 'OneNote-Export' | Stop-Process -Force
foreach ($d in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'))) { Remove-Item (Join-Path $d 'OneNote-Export.lnk') -Force }
Remove-Item 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\OneNoteExport' -Recurse -Force
Start-Process cmd -ArgumentList '/c timeout /t 2 /nobreak >nul & rmdir /s /q "__TARGET__"' -WindowStyle Hidden
[System.Windows.Forms.MessageBox]::Show('__DONE__', 'OneNote-Export') | Out-Null
'''


def install(desktop, progress):
    if os.path.isdir(TARGET):
        progress(t("inst_old"))
        subprocess.run(["taskkill", "/IM", APP + ".exe", "/F"], capture_output=True, creationflags=NOWIN)
        shutil.rmtree(TARGET, ignore_errors=True)
        if os.path.isdir(os.path.join(TARGET, "_internal")):
            raise RuntimeError(t("inst_running"))
    progress(t("inst_copy"))
    os.makedirs(TARGET, exist_ok=True)
    with zipfile.ZipFile(res("app.zip")) as z:
        z.extractall(TARGET)
    exe = os.path.join(TARGET, APP + ".exe")
    with open(os.path.join(TARGET, "deinstallieren.ps1"), "w", encoding="utf-8-sig") as fh:
        fh.write(UNINSTALL_PS.replace("__TARGET__", TARGET).replace("__ASK__", t("un_ask")).replace("__DONE__", t("un_done")))
    progress(t("inst_lnk"))
    make_shortcuts(exe, desktop)
    progress(t("inst_reg"))
    import winreg
    size_kb = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(TARGET) for f in fs) // 1024
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_KEY) as k:
        for name, val in (("DisplayName", APP), ("DisplayVersion", VERSION), ("Publisher", APP),
                          ("DisplayIcon", exe + ",0"), ("InstallLocation", TARGET),
                          ("UninstallString", 'powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%s"'
                           % os.path.join(TARGET, "deinstallieren.ps1"))):
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, size_kb)
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)
    return exe


def run():
    sys.path.insert(0, res("."))
    from gui import _dpi_aware, _round_rect, ACCENT, ACCENT_HOVER, BG, CARD, BORDER, TEXT, MUTED, SUCCESS, ERROR
    _dpi_aware()
    import tkinter as tk
    from tkinter import font as tkfont

    root = tk.Tk()
    root.title(APP + " – Setup")
    root.configure(bg=BG)
    root.resizable(False, False)
    scale = root.winfo_fpixels("1i") / 96.0
    S = lambda v: int(round(v * scale))
    fams = set(tkfont.families())
    base = "Segoe UI Variable Text" if "Segoe UI Variable Text" in fams else "Segoe UI"
    disp = "Segoe UI Variable Display" if "Segoe UI Variable Display" in fams else base
    try:
        ic = tk.PhotoImage(file=res("icon.png"))
        root.iconphoto(True, ic)
    except Exception:
        pass
    W = S(520)
    outer = tk.Frame(root, bg=BG, padx=S(28), pady=S(24))
    outer.pack(fill="both", expand=True)
    head = tk.Frame(outer, bg=BG)
    head.pack(fill="x")
    badge = tk.Canvas(head, width=S(44), height=S(44), bg=BG, highlightthickness=0)
    badge.pack(side="left", padx=(0, S(14)))
    _round_rect(badge, 0, 0, S(44), S(44), S(11), fill=ACCENT, outline="")
    badge.create_text(S(22), S(22), text="N", fill="white", font=(disp, 17, "bold"))
    ht = tk.Frame(head, bg=BG)
    ht.pack(side="left")
    tk.Label(ht, text=t("inst_title", APP), font=(disp, 16, "bold"), bg=BG, fg=TEXT).pack(anchor="w")
    tk.Label(ht, text=t("inst_sub", VERSION),
             font=(base, 10), bg=BG, fg=MUTED).pack(anchor="w")

    info = tk.Canvas(outer, bg=BG, highlightthickness=0, height=S(112))
    info.pack(fill="x", pady=(S(20), 0))
    inner = tk.Frame(info, bg=CARD)
    win = info.create_window(S(18), S(14), window=inner, anchor="nw")
    for k_, line in enumerate((t("inst_desc"), t("inst_loc") + TARGET)):
        tk.Label(inner, text=line, font=(base, 10), bg=CARD, fg=TEXT if k_ == 0 else MUTED, anchor="w",
                 justify="left", wraplength=W - S(40)).pack(anchor="w", pady=(0, S(6)))

    def redraw(_=None):
        w = info.winfo_width()
        h = inner.winfo_reqheight() + S(28)
        info.configure(height=h)
        info.itemconfigure(win, width=w - S(36))
        info.delete("bg")
        _round_rect(info, 1, 1, w - 2, h - 2, S(14), fill=CARD, outline=BORDER, tags="bg")
        info.tag_lower("bg")
    info.bind("<Configure>", redraw)
    inner.bind("<Configure>", redraw)

    v_desk = tk.BooleanVar(value=True)
    opt = tk.Frame(outer, bg=BG)
    opt.pack(fill="x", pady=(S(14), 0))
    box = tk.Canvas(opt, width=S(20), height=S(20), bg=BG, highlightthickness=0, cursor="hand2")
    box.pack(side="left")
    lbl = tk.Label(opt, text=t("inst_desk"), font=(base, 10), bg=BG, fg=TEXT, padx=S(8), cursor="hand2")
    lbl.pack(side="left")

    def draw_box():
        box.delete("all")
        if v_desk.get():
            _round_rect(box, 1, 1, S(19), S(19), S(5), fill=ACCENT, outline="")
            box.create_line(S(5), S(10), S(8.5), S(13.5), S(15), S(6.5), fill="white", width=max(2, S(2)),
                            capstyle="round", joinstyle="round")
        else:
            _round_rect(box, 1, 1, S(19), S(19), S(5), fill=CARD, outline="#B9BDC9")
    for w_ in (box, lbl):
        w_.bind("<Button-1>", lambda e: (v_desk.set(not v_desk.get()), draw_box()))
    draw_box()

    status = tk.Label(outer, text="", font=(base, 10), bg=BG, fg=MUTED, anchor="w", justify="left", wraplength=W)
    status.pack(fill="x", pady=(S(14), 0))
    btn = tk.Canvas(outer, width=W, height=S(48), bg=BG, highlightthickness=0, cursor="hand2")
    btn.pack(fill="x", pady=(S(10), 0))
    st = {"text": t("inst_btn"), "on": True, "hover": False, "mode": "install", "exe": None}

    def draw_btn(_=None):
        w = btn.winfo_width()
        btn.delete("all")
        col = (ACCENT_HOVER if st["hover"] else ACCENT) if st["on"] else "#C7C9D3"
        _round_rect(btn, 1, 1, w - 2, S(47), S(12), fill=col, outline="")
        btn.create_text(w // 2, S(24), text=st["text"], fill="white", font=(base, 11, "bold"))
    btn.bind("<Configure>", draw_btn)
    btn.bind("<Enter>", lambda e: (st.update(hover=True), draw_btn()))
    btn.bind("<Leave>", lambda e: (st.update(hover=False), draw_btn()))

    def ui(fn):
        root.after(0, fn)

    def work():
        try:
            exe = install(v_desk.get(), lambda m: ui(lambda: status.configure(text=m, fg=MUTED)))

            def ok():
                st.update(exe=exe, mode="start", text=t("inst_start"), on=True)
                status.configure(text=t("inst_ok", t("inst_ok_desk") if v_desk.get() else ""), fg=SUCCESS)
                draw_btn()
            ui(ok)
        except Exception as e:
            def bad(msg=str(e)):
                st.update(mode="install", text=t("inst_retry"), on=True)
                status.configure(text=t("inst_fail") + msg, fg=ERROR)
                draw_btn()
            ui(bad)

    def click(_=None):
        if not st["on"]:
            return
        if st["mode"] == "start":
            subprocess.Popen([st["exe"]], cwd=os.path.dirname(st["exe"]))
            root.destroy()
            return
        st.update(on=False, text=t("inst_busy"))
        draw_btn()
        threading.Thread(target=work, daemon=True).start()
    btn.bind("<Button-1>", click)
    root.update_idletasks()
    root.geometry("%dx%d" % (W + S(56), outer.winfo_reqheight()))
    root.mainloop()


if __name__ == "__main__":
    try:
        if "--silent" in sys.argv:          # fuer automatische Tests / stille Installation
            install("--no-desktop" not in sys.argv, lambda m: None)
        else:
            run()
    except BaseException:
        import tempfile
        import traceback
        with open(os.path.join(tempfile.gettempdir(), "OneNote-Export-Setup.log"), "w", encoding="utf-8") as fh:
            traceback.print_exc(file=fh)
        raise
