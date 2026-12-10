"""
gui.py - Fenster fuer den OneNote-Export (nur Python-Standardbibliothek / Tkinter).
"""
import os
import queue
import subprocess
import sys
import threading

from i18n import t
from osutil import open_path, show_folder
t_ = t

ACCENT = "#5B4FE5"
ACCENT_HOVER = "#4A3FD0"
ACCENT_SOFT = "#EEEDFC"
BG = "#F4F5F8"
CARD = "#FFFFFF"
BORDER = "#E3E5EB"
TEXT = "#1B1D24"
MUTED = "#6B7080"
SUCCESS = "#14955B"
ERROR = "#C93C3C"


def _dpi_aware():
    if os.name != "nt":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def _round_rect(cv, x0, y0, x1, y1, r, **kw):
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
           x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return cv.create_polygon(pts, smooth=True, splinesteps=24, **kw)


def run_gui(export, safe_name, preset=None):
    _dpi_aware()
    import tkinter as tk
    from tkinter import filedialog, font as tkfont

    root = tk.Tk()
    root.title("OneNote-Export")
    root.configure(bg=BG)
    try:
        # macOS rechnet in Punkten (72 dpi) und skaliert selbst -> dort nicht verkleinern
        scale = root.winfo_fpixels("1i") / 96.0 if sys.platform == "win32" else max(1.0, root.winfo_fpixels("1i") / 96.0)
    except Exception:
        scale = 1.0

    def S(v):
        return int(round(v * scale))

    fams = set(tkfont.families())
    def first(*names):
        for n in names:
            if n in fams:
                return n
        return "TkDefaultFont"
    base = first("Segoe UI Variable Text", "Segoe UI", "SF Pro Text", ".AppleSystemUIFont", "Helvetica Neue",
                 "Inter", "Ubuntu", "Cantarell", "Noto Sans", "DejaVu Sans")
    disp = first("Segoe UI Variable Display", "SF Pro Display", ".AppleSystemUIFont", "Helvetica Neue") if base != "TkDefaultFont" else base
    if disp == "TkDefaultFont":
        disp = base
    F_TITLE = (disp, 17, "bold")
    F_SUB = (base, 10)
    F_CAP = (base, 8, "bold")
    F_PATH = (base, 10)
    F_BTN = (base, 11, "bold")
    F_LINK = (base, 10)
    F_STAT_N = (disp, 16, "bold")
    F_STAT_L = (base, 9)
    F_MONO = (first("Cascadia Mono", "Consolas", "SF Mono", "Menlo", "Ubuntu Mono", "DejaVu Sans Mono"), 9)

    W = S(640)
    root.minsize(W, 10)
    root.resizable(False, False)
    # eigenes Fenster-Icon (Akzent-Quadrat mit weissem "Blatt")
    try:
        ic = tk.PhotoImage(width=32, height=32)
        ic.put(ACCENT, to=(0, 0, 32, 32))
        ic.put("#FFFFFF", to=(9, 6, 23, 26))
        for yy in (11, 15, 19):
            ic.put(ACCENT, to=(12, yy, 20, yy + 2))
        root.iconphoto(True, ic)
        root._icon = ic
    except Exception:
        pass

    outer = tk.Frame(root, bg=BG, padx=S(26), pady=S(22))
    outer.pack(fill="both", expand=True)

    # ---------- Kopf
    head = tk.Frame(outer, bg=BG)
    head.pack(fill="x")
    badge = tk.Canvas(head, width=S(40), height=S(40), bg=BG, highlightthickness=0)
    badge.pack(side="left", padx=(0, S(12)))
    _round_rect(badge, 0, 0, S(40), S(40), S(10), fill=ACCENT, outline="")
    badge.create_text(S(20), S(20), text="N", fill="white", font=(disp, 16, "bold"))
    ht = tk.Frame(head, bg=BG)
    ht.pack(side="left", fill="x")
    tk.Label(ht, text="OneNote-Export", font=F_TITLE, bg=BG, fg=TEXT).pack(anchor="w")
    tk.Label(ht, text=t("app_sub"),
             font=F_SUB, bg=BG, fg=MUTED).pack(anchor="w")

    # ---------- Karte mit abgerundeten Ecken
    class Card(tk.Canvas):
        def __init__(self, parent, pady=0):
            super().__init__(parent, bg=BG, highlightthickness=0, height=10)
            self.inner = tk.Frame(self, bg=CARD)
            self.win = self.create_window(S(18), S(14), window=self.inner, anchor="nw")
            self.bind("<Configure>", self._redraw)
            self.inner.bind("<Configure>", self._redraw)
            self.pack(fill="x", pady=(pady, 0))

        def _redraw(self, _=None):
            w = self.winfo_width()
            h = self.inner.winfo_reqheight() + S(28)
            self.configure(height=h)
            self.itemconfigure(self.win, width=max(10, w - S(36)))
            self.delete("bg")
            _round_rect(self, 1, 1, w - 2, h - 2, S(14), fill=CARD, outline=BORDER, tags="bg")
            self.tag_lower("bg")

    # ---------- Auswahlzeile
    def picker(parent, caption, placeholder, command):
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x")
        icon = tk.Canvas(row, width=S(34), height=S(34), bg=CARD, highlightthickness=0)
        icon.pack(side="left", padx=(0, S(12)))
        _round_rect(icon, 0, 0, S(34), S(34), S(9), fill=ACCENT_SOFT, outline="")
        icon.create_text(S(17), S(17), text="📄" if caption == t("cap_src") else "📁", font=(base, 12))
        mid = tk.Frame(row, bg=CARD)
        mid.pack(side="left", fill="x", expand=True)
        tk.Label(mid, text=caption, font=F_CAP, bg=CARD, fg=MUTED).pack(anchor="w")
        val = tk.Label(mid, text=placeholder, font=F_PATH, bg=CARD, fg=MUTED, anchor="w", justify="left")
        val.pack(anchor="w", fill="x")
        link = tk.Label(row, text=t("choose"), font=F_LINK, bg=CARD, fg=ACCENT, cursor="hand2", padx=S(6))
        link.pack(side="right")
        link.bind("<Button-1>", lambda e: command())
        link.bind("<Enter>", lambda e: link.configure(fg=ACCENT_HOVER, font=(base, 10, "underline")))
        link.bind("<Leave>", lambda e: link.configure(fg=ACCENT, font=F_LINK))
        for w in (row, mid, val, icon):
            w.bind("<Button-1>", lambda e: command())
            w.configure(cursor="hand2")
        return val

    card = Card(outer, pady=S(20))
    state = {"file": preset or "", "dest": os.path.dirname(preset) if preset else "", "busy": False, "result": None}
    v_file = picker(card.inner, t("cap_src"), t("ph_src"), lambda: pick_file())
    tk.Frame(card.inner, bg=BORDER, height=1).pack(fill="x", pady=S(12))
    v_dest = picker(card.inner, t("cap_dst"), t("ph_dst"), lambda: pick_dest())
    target_lbl = tk.Label(outer, text="", font=(base, 9), bg=BG, fg=MUTED, anchor="w", justify="left")
    target_lbl.pack(fill="x", pady=(S(8), 0))

    def short(p, n=58):
        return p if len(p) <= n else "…" + p[-(n - 1):]

    def target():
        f = state["file"]
        if not f:
            return ""
        name = safe_name(os.path.splitext(os.path.basename(f))[0], 80) + "_export"
        return os.path.join(state["dest"] or os.path.dirname(f), name)

    def refresh():
        if state["file"]:
            v_file.configure(text=short(state["file"]), fg=TEXT)
        if state["dest"]:
            v_dest.configure(text=short(state["dest"]), fg=TEXT)
        tg = target()
        target_lbl.configure(text=(t_("result") + short(tg, 80)) if tg else "")
        set_btn_enabled(bool(state["file"]) and not state["busy"])

    def pick_file():
        if state["busy"]:
            return
        p = filedialog.askopenfilename(title=t("dlg_src"),
                                       filetypes=[(t("ft_one"), "*.one"), (t("ft_all"), "*.*")])
        if p:
            state["file"] = os.path.normpath(p)
            if not state["dest"]:
                state["dest"] = os.path.dirname(state["file"])
            show("form")
            refresh()

    def pick_dest():
        if state["busy"]:
            return
        p = filedialog.askdirectory(title=t("dlg_dst"), initialdir=state["dest"] or None)
        if p:
            state["dest"] = os.path.normpath(p)
            show("form")
            refresh()

    # ---------- Optionen + Hauptknopf
    def checkbox(parent, text, var, top):
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x", pady=(top, 0))
        box = tk.Canvas(row, width=S(20), height=S(20), bg=BG, highlightthickness=0, cursor="hand2")
        box.pack(side="left")
        lbl = tk.Label(row, text=text, font=F_SUB, bg=BG, fg=TEXT, cursor="hand2", padx=S(8))
        lbl.pack(side="left")

        def draw_box():
            box.delete("all")
            if var.get():
                _round_rect(box, 1, 1, S(19), S(19), S(5), fill=ACCENT, outline="")
                box.create_line(S(5), S(10), S(8.5), S(13.5), S(15), S(6.5), fill="white", width=max(2, S(2)),
                                capstyle="round", joinstyle="round")
            else:
                _round_rect(box, 1, 1, S(19), S(19), S(5), fill=CARD, outline="#B9BDC9")

        def toggle(_=None):
            var.set(not var.get())
            draw_box()
        box.bind("<Button-1>", toggle)
        lbl.bind("<Button-1>", toggle)
        draw_box()

    opt = tk.Frame(outer, bg=BG)
    opt.pack(fill="x", pady=(S(10), 0))
    v_open = tk.BooleanVar(value=True)
    v_claude = tk.BooleanVar(value=True)
    checkbox(opt, t("opt_claude"), v_claude, S(4))
    checkbox(opt, t("open_after"), v_open, S(8))

    btn = tk.Canvas(outer, height=S(48), bg=BG, highlightthickness=0, cursor="hand2")
    btn.pack(fill="x", pady=(S(14), 0))
    btn_state = {"enabled": False, "hover": False, "text": t("export")}

    def draw_btn(_=None):
        w = btn.winfo_width()
        btn.delete("all")
        col = (ACCENT_HOVER if btn_state["hover"] else ACCENT) if btn_state["enabled"] else "#C7C9D3"
        _round_rect(btn, 1, 1, w - 2, S(47), S(12), fill=col, outline="")
        btn.create_text(w // 2, S(24), text=btn_state["text"], fill="white", font=F_BTN)

    def set_btn_enabled(on, text=None):
        btn_state["enabled"] = on
        if text:
            btn_state["text"] = text
        btn.configure(cursor="hand2" if on else "arrow")
        draw_btn()
    btn.bind("<Configure>", draw_btn)
    btn.bind("<Enter>", lambda e: (btn_state.update(hover=True), draw_btn()))
    btn.bind("<Leave>", lambda e: (btn_state.update(hover=False), draw_btn()))
    btn.bind("<Button-1>", lambda e: start() if btn_state["enabled"] else None)

    # ---------- Bereich fuer Fortschritt / Ergebnis
    area = tk.Frame(outer, bg=BG)
    area.pack(fill="x", pady=(S(18), 0))

    prog = tk.Frame(area, bg=BG)
    status = tk.Label(prog, text="", font=F_SUB, bg=BG, fg=TEXT, anchor="w")
    status.pack(fill="x")
    bar = tk.Canvas(prog, height=S(6), bg=BG, highlightthickness=0)
    bar.pack(fill="x", pady=(S(8), S(10)))
    logbox = tk.Text(prog, height=5, font=F_MONO, bg=CARD, fg=MUTED, relief="flat", bd=0,
                     highlightthickness=1, highlightbackground=BORDER, padx=S(10), pady=S(8), wrap="word")
    logbox.pack(fill="both", expand=True)
    logbox.configure(state="disabled")
    anim = {"x": 0.0, "on": False}

    def animate():
        if not anim["on"]:
            return
        w = bar.winfo_width()
        bar.delete("all")
        _round_rect(bar, 0, 0, w, S(6), S(3), fill="#E1E3EA", outline="")
        seg = w * 0.28
        x = (anim["x"] % 1.3) * w - seg
        _round_rect(bar, max(0, x), 0, min(w, x + seg), S(6), S(3), fill=ACCENT, outline="")
        anim["x"] += 0.018
        root.after(16, animate)

    done = tk.Frame(area, bg=BG)
    done_card = Card(done)
    done_title = tk.Label(done_card.inner, text="", font=(disp, 13, "bold"), bg=CARD, fg=SUCCESS, anchor="w")
    done_title.pack(fill="x")
    done_sub = tk.Label(done_card.inner, text="", font=F_SUB, bg=CARD, fg=MUTED, anchor="w", justify="left")
    done_sub.pack(fill="x", pady=(S(2), S(12)))
    stats = tk.Frame(done_card.inner, bg=CARD)
    stats.pack(fill="x")
    stat_labels = []
    for k in range(4):
        stats.columnconfigure(k, weight=1, uniform="stat")
        cell = tk.Frame(stats, bg=CARD)
        cell.grid(row=0, column=k, sticky="ew")
        n = tk.Label(cell, text="", font=F_STAT_N, bg=CARD, fg=TEXT)
        n.pack()
        l = tk.Label(cell, text="", font=F_STAT_L, bg=CARD, fg=MUTED)
        l.pack()
        stat_labels.append((n, l))
    acts = tk.Frame(done_card.inner, bg=CARD)
    acts.pack(fill="x", pady=(S(14), 0))

    def action(parent, text, cmd):
        f = tkfont.Font(family=base, size=10, weight="bold")
        w, h = f.measure(text) + S(32), S(36)
        a = tk.Canvas(parent, width=w, height=h, bg=CARD, highlightthickness=0, cursor="hand2")
        a.pack(side="left", padx=(0, S(10)))

        def draw(hover=False):
            a.delete("all")
            _round_rect(a, 1, 1, w - 1, h - 1, S(10), fill="#E2E0FA" if hover else ACCENT_SOFT, outline="")
            a.create_text(w // 2, h // 2, text=text, fill=ACCENT, font=f)
        draw()
        a.bind("<Button-1>", lambda e: cmd())
        a.bind("<Enter>", lambda e: draw(True))
        a.bind("<Leave>", lambda e: draw(False))
        return a

    def open_result():
        r = state["result"]
        if r:
            open_path(os.path.join(r["out_dir"], "index.html"))

    def show_folder():
        r = state["result"]
        if r:
            show_folder(r["out_dir"])
    action(acts, t("btn_open"), open_result)
    action(acts, t("btn_folder"), show_folder)

    def fit():
        root.update_idletasks()
        root.geometry("%dx%d" % (W, outer.winfo_reqheight()))

    def show(which):
        prog.pack_forget()
        done.pack_forget()
        if which == "prog":
            prog.pack(fill="both", expand=True)
        elif which in ("done", "error"):
            done.pack(fill="x")
        root.after(10, fit)

    # ---------- Ablauf
    q = queue.Queue()

    def log(msg):
        q.put(("log", msg))

    def worker(f, out, claude=True):
        try:
            q.put(("done", export(f, out, log=log, claude=claude)))
        except BaseException as e:      # auch SystemExit (z. B. kennwortgeschuetzt)
            q.put(("error", str(e) or e.__class__.__name__))

    STAGES = [("Lese", t("st_work")), ("Reading", t("st_work")), ("Ausdrucke", t("st_sharp")),
              ("Printouts", t("st_sharp")), ("Claude", t("st_claude"))]

    def poll():
        try:
            while True:
                kind, val = q.get_nowait()
                if kind == "log":
                    logbox.configure(state="normal")
                    logbox.insert("end", val + "\n")
                    logbox.see("end")
                    logbox.configure(state="disabled")
                    for key, txt in STAGES:
                        if val.startswith(key):
                            status.configure(text=txt)
                elif kind == "done":
                    finish(val, None)
                elif kind == "error":
                    finish(None, val)
        except queue.Empty:
            pass
        root.after(120, poll)

    def finish(res, err):
        anim["on"] = False
        state["busy"] = False
        state["result"] = res
        if err:
            done_title.configure(text=t("failed"), fg=ERROR)
            done_sub.configure(text=err, wraplength=W - S(120))
            for n, l in stat_labels:
                n.configure(text="")
                l.configure(text="")
            acts.pack_forget()
        else:
            done_title.configure(text=t("done"), fg=SUCCESS)
            done_sub.configure(text=t("in_s", res["seconds"], short(res["out_dir"], 70)), wraplength=W - S(120))
            vals = [(res["pages"], t("n_pages")), (res["images"], t("n_images")), (res["attachments"], t("n_att")),
                    ("{:,}".format(res["strokes"]).replace(",", "'"), t("n_strokes"))]
            for (n, l), (a, b) in zip(stat_labels, vals):
                n.configure(text=str(a))
                l.configure(text=b)
            acts.pack(fill="x", pady=(S(14), 0))
            if v_open.get():
                open_result()
        set_btn_enabled(True, t("again"))
        show("done")
        done_card._redraw()
        root.after(60, fit)

    def start():
        f = state["file"]
        if not f or not os.path.isfile(f):
            return
        d = state["dest"] or os.path.dirname(f)
        try:
            os.makedirs(d, exist_ok=True)
        except OSError as e:
            finish(None, t("dest_bad", e))
            return
        state["busy"] = True
        set_btn_enabled(False, t("exporting"))
        logbox.configure(state="normal")
        logbox.delete("1.0", "end")
        logbox.configure(state="disabled")
        status.configure(text=t("st_read"))
        show("prog")
        anim["on"] = True
        animate()
        threading.Thread(target=worker, args=(f, target(), v_claude.get()), daemon=True).start()

    refresh()
    show("form")
    root.after(120, poll)
    root.mainloop()
