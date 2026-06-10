#!/usr/bin/env python3
"""
Mainframe Claude Bridge - GUI Moderna v2.1
python mainframe_claude_gui.py
"""

import ftplib, io, os, sys, threading, json, re, tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime



# ── Palette UI in stile IntelliJ IDEA (tema Darcula) ──────────────────────────
# NB: l'editor dei sorgenti PDS usa colori propri (verde su nero) e NON dipende
#     da queste costanti, quindi resta invariato.
BG      = "#2B2B2B"   # sfondo principale (come l'editor Darcula)
BG2     = "#3C3F41"   # toolbar, pannelli, barre
BG3     = "#45494A"   # campi input, elementi "rialzati" / hover
ACCENT  = "#4A88C7"   # blu IntelliJ (azioni primarie, sottolineatura tab)
ACCENT2 = "#5394EC"   # blu link/selezione (accento secondario)
GREEN   = "#499C54"   # verde "Run" IntelliJ (Connetti, OK)
AMBER   = "#CC7832"   # arancione keyword Darcula (warning, libreria)
RED     = "#C75450"   # rosso errore Darcula
SUBTEXT = "#808080"   # testo secondario / disabilitato-soft
WHITE   = "#BBBBBB"   # testo UI standard Darcula
SEL_BG  = "#4E5254"   # separatori e selezione (grigio neutro)
DIS_BG  = "#3C3F41"; DIS_FG = "#6E6E6E"
INFO_COL = "#3592C4"  # azzurro info IntelliJ

FONT_MONO  = ("Courier New", 15)
FONT_MONOS = ("Courier New", 11)
FONT_UI    = ("Consolas", 10)         if sys.platform=="win32" else ("Menlo", 10)
FONT_UIB   = ("Consolas", 10, "bold") if sys.platform=="win32" else ("Menlo", 10, "bold")
FONT_TITLE = ("Consolas", 13, "bold") if sys.platform=="win32" else ("Menlo", 13, "bold")
FONT_SM    = ("Consolas", 9)          if sys.platform=="win32" else ("Menlo", 9)
FONT_MEM_TITLE = ("Consolas", 11, "bold") if sys.platform=="win32" else ("Menlo", 11, "bold")

MAX_OPEN_SOURCES = 8
LIBRARIES_FILE = os.path.join(os.path.expanduser("~"), "mainframe_libraries.json")

# Libreria sorgente COBOL: mostra il bottone INFO quando si è in questa libreria
SOURCE_LIB  = "BLIB00.SOURCE.COBOL"
# Libreria JCL: dove cercare i JCL che usano il programma
JCL_LIB     = "BLIB00.JCL.CNTL"
# ── NUOVE: librerie per COPY e DCLGEN ──────────────────────────────────
COPYLIB_LIB = "BLIB00.COPYLIB.COBOL"
DCLGEN_LIB  = "BLIB00.DB2LIB.DCL"

def _init_scrollbar_style():
    st = ttk.Style()
    st.theme_use("clam")
    st.layout("Hidden.Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "nswe"})])
    st.configure("Hidden.Vertical.TScrollbar", troughcolor=BG, background=BG, width=0)

class DarkScrollbar(tk.Canvas):
    def __init__(self, parent, command=None, hide_when_full=False, **kw):
        self.c_bg = BG; self.c_thumb = "#595B5D"; self.c_hover = "#6E6E6E"
        super().__init__(parent, width=10, bg=self.c_bg, highlightthickness=0, bd=0, cursor="hand2")
        self.command = command; self._hidden = False; self._hide_when_full = hide_when_full
        self.create_rectangle(0, 0, 0, 0, fill=self.c_thumb, outline="", tags="t", width=0)
        self.bind("<Button-1>", self._on_click); self.bind("<B1-Motion>", self._on_drag)
        self.bind("<Enter>", lambda e: self.itemconfig("t", fill=self.c_hover))
        self.bind("<Leave>", lambda e: self.itemconfig("t", fill=self.c_thumb))

    def set(self, lo, hi):
        lo, hi = float(lo), float(hi)
        if self._hide_when_full and lo <= 0.0 and hi >= 1.0:
            if not self._hidden: self.pack_forget(); self._hidden = True
            return
        if self._hidden: self.pack(side="right", fill="y"); self._hidden = False
        self.update_idletasks(); h = self.winfo_height()
        self.coords("t", 2, int(lo*h), 8, int(hi*h))

    def _on_click(self, e):
        if self.command: self.command("moveto", e.y / self.winfo_height() - 0.1)
    def _on_drag(self, e):
        if self.command: self.command("moveto", e.y / self.winfo_height() - 0.1)
    def configure(self, **kw):
        if 'command' in kw: self.command = kw.pop('command')
        super().configure(**kw)
    def hide(self): self.pack_forget(); self._hidden = True
    def show(self): self.pack(side="right", fill="y"); self._hidden = False
    def _do_hide(self): self.hide()
    def _do_show(self): self.show()

def load_libraries():
    if os.path.exists(LIBRARIES_FILE):
        with open(LIBRARIES_FILE, "r") as f: return json.load(f)
    return ["BLIB00.SOURCE.COBOL"]

def save_libraries(libs):
    with open(LIBRARIES_FILE, "w") as f: json.dump(libs, f)

def do_ftp_connect(host, port, user, pw):
    f = ftplib.FTP(); f.connect(host, int(port), timeout=30); f.login(user, pw)
    f.set_pasv(True); f.sendcmd("TYPE A"); return f

def do_list(ftp, pds, user):
    m = []; ftp.cwd(f"'{pds}'"); lines = []
    ftp.retrlines("LIST", lines.append)
    for l in lines:
        parts = l.split()
        if not parts or parts[0] == "Name" or "TOTAL" in parts[0]: continue
        name = parts[0].strip()
        created = parts[2] if len(parts) > 2 else "N/D"
        changed = f"{parts[3]} {parts[4]}" if len(parts) > 4 else (parts[3] if len(parts) > 3 else "N/D")
        userid  = parts[-1] if len(parts) >= 8 else (parts[6] if len(parts) == 7 else "N/D")
        m.append({"name": name, "meta": {"created": created, "changed": changed, "user": userid}})
    ftp.cwd(f"'{user}.'"); return m

def do_download(ftp, pds, member):
    lines = []
    ftp.encoding = "latin-1"
    try:
        ftp.retrlines(f"RETR '{pds}({member})'", lines.append)
    except ftplib.error_reply as e:
        if not str(e).startswith("200"):
            raise
    result = "\n".join(lines)
    result = result.replace("{", "à")
    return result



# ─────────────────────────────────────────────────────────────
class SourceTab:
    """Dati + widget di un singolo tab sorgente."""
    def __init__(self, member, txt, meta):
        self.member = member; self.txt = txt; self.meta = meta
        self.frame = None; self.stxt = None; self.sb_src = None
        self._tab_x = 0; self._tab_w = 100; self._xbtn_x = 80
        self.is_local    = bool(meta.get("local_path"))
        self.is_editable = False
        self.is_editing  = False
        self._lock_btn   = None
        self._lock_icon  = None
        self._lock_text  = None
        self._line_num   = None
        self._lbl_changed = None
        self._lbl_user    = None
        self._info_btn    = None   # Bottone INFO PROGRAMMA
        self.source_lib   = ""     # Libreria PDS da cui è stato scaricato


# ─────────────────────────────────────────────────────────────
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.withdraw()
        self._show_splash()

        self.title("Mainframe \u2194 Claude Bridge")
        self.configure(bg=BG)

        self.ftp = None; self.members = []; self.cur_member = ""
        self.open_sources = []
        self.libraries = load_libraries()
        self.v_host = tk.StringVar(value="SYSS"); self.v_port = tk.StringVar(value="21")
        self.v_user = tk.StringVar(); self.v_pass = tk.StringVar()
        self.v_pds  = tk.StringVar()
        self.v_srch = tk.StringVar()

        ttk.Style().theme_use("clam"); _init_scrollbar_style()
        self._build()
        self.after(100, lambda: self._apply_state(False))
        self.after(120, lambda: self._splash_on_ready() if hasattr(self,'_splash_on_ready') else None)

    # ── HELPER: verifica se il tab è stato aperto da BLIB00.SOURCE.COBOL ──
    def _is_source_lib(self, st_obj=None):
        if st_obj is not None:
            return st_obj.source_lib == SOURCE_LIB
        return self.v_pds.get().strip().upper() == SOURCE_LIB

    def _is_jcl_lib(self, st_obj=None):
        return self._is_source_lib(st_obj)

    # ── SPLASH ──────────────────────────────────────────────
    def _show_splash(self):
        sp = tk.Toplevel(self); self._splash = sp; sp.overrideredirect(True)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        W, H = 400, 240; sp.geometry(f"{W}x{H}+{(sw-W)//2}+{(sh-H)//2}")
        sp.configure(bg=BG2); sp.attributes("-topmost", True)
        for side,dim in [("top","height"),("bottom","height"),("left","width"),("right","width")]:
            kw = {dim: 2}
            tk.Frame(sp, bg=ACCENT2, **kw).pack(fill="x" if "height" in kw else "y", side=side)
        body = tk.Frame(sp, bg=BG2); body.pack(fill="both", expand=True, padx=22, pady=18)
        top = tk.Frame(body, bg=BG2); top.pack(fill="x", pady=(8,0))
        tk.Label(top, text="\u2b21", font=("Segoe UI",28), fg=ACCENT2, bg=BG2).pack(side="left", padx=(0,12))
        titf = tk.Frame(top, bg=BG2); titf.pack(side="left")
        tk.Label(titf, text="Mainframe \u2194 Claude Bridge", font=("Segoe UI",13,"bold"), fg=WHITE, bg=BG2).pack(anchor="w")
        self._splash_lbl = tk.Label(titf, text="Inizializzazione in corso...", font=("Segoe UI",9), fg=SUBTEXT, bg=BG2)
        self._splash_lbl.pack(anchor="w")
        pb_frame = tk.Frame(body, bg=BG2); pb_frame.pack(fill="x", pady=(22,0))
        self._pb_canvas = tk.Canvas(pb_frame, bg=BG3, height=4, highlightthickness=0, bd=0, relief="flat")
        self._pb_canvas.pack(fill="x")
        self._pb_pos = 0.0; self._pb_dir = 1; self._splash_ready = False
        self._pb_rect = self._pb_canvas.create_rectangle(0, 0, 0, 4, fill=ACCENT2, outline="")
        self._splash_pct = tk.Label(body, text="0%", font=("Consolas", 9), fg=SUBTEXT, bg=BG2)
        self._splash_pct.pack(pady=(10,0))
        self._pb_running = True
        self._animate_splash_pb()
        self._animate_pct()
        btn = tk.Button(body, text="Avvia  \u25b6", font=("Consolas",10,"bold"), fg=BG, bg=SUBTEXT,
                        relief="flat", bd=0, padx=16, pady=6, cursor="arrow",
                        activebackground=SUBTEXT, activeforeground=BG, command=self._close_splash)
        btn.pack(pady=(14,2)); self._splash_btn = btn
        def _on_build_done():
            self._splash_ready = True
            self._pb_running = False
            self._splash_lbl.config(text="Pronto. Clicca per avviare.", fg=ACCENT2)
            try: self._splash_pct.config(text="100%")
            except Exception: pass
            try:
                w = self._pb_canvas.winfo_width() or 340
                self._pb_canvas.coords(self._pb_rect, 0, 0, w, 4)
            except Exception: pass
            btn.config(bg=ACCENT2, cursor="hand2", activebackground=WHITE, fg=BG)
            btn.bind("<Enter>", lambda e: btn.config(bg=WHITE))
            btn.bind("<Leave>", lambda e: btn.config(bg=ACCENT2))
        self._splash_on_ready = _on_build_done
        tk.Label(body, text="v2.1  \u2022  Esselunga S.p.A.", font=("Segoe UI",8), fg=SUBTEXT, bg=BG2).pack(side="bottom", anchor="e")
        sp.update()

    def _close_splash(self):
        if not getattr(self, '_splash_ready', False): return
        self._pb_running = False
        try: self._splash.destroy()
        except Exception: pass
        self.deiconify()
        self.state("zoomed")
        self.resizable(False, False)

    def _animate_splash_pb(self):
        if not getattr(self, '_pb_running', False): return
        try:
            cw = self._pb_canvas.winfo_width() or 340
            seg = int(cw * 0.35); speed = 6
            self._pb_pos += speed * self._pb_dir
            if self._pb_pos + seg >= cw: self._pb_pos = cw - seg; self._pb_dir = -1
            elif self._pb_pos <= 0: self._pb_pos = 0; self._pb_dir = 1
            x0 = int(self._pb_pos); x1 = x0 + seg
            self._pb_canvas.coords(self._pb_rect, x0, 0, x1, 4)
            self._splash.after(16, self._animate_splash_pb)
        except Exception: pass

    def _animate_pct(self):
        if not getattr(self, '_pb_running', False): return
        try:
            cur = int(self._splash_pct.cget("text").replace("%",""))
            if cur < 92:
                self._splash_pct.config(text=f"{cur + 1}%")
                self._splash.after(60, self._animate_pct)
        except Exception: pass

    # ── HELPERS UI ───────────────────────────────────────────
    def _btn(self, parent, txt, cmd, bg=ACCENT, fg=BG):
        b = tk.Button(parent, text=txt, command=cmd, font=FONT_UIB,
                      fg=fg, bg=bg, activebackground=WHITE, activeforeground=BG,
                      relief="flat", cursor="hand2", bd=0, highlightthickness=0,
                      padx=12, pady=5, disabledforeground=DIS_FG)
        b._orig_bg=bg; b._orig_fg=fg
        b.bind("<Enter>", lambda e,b=b: b.config(bg=WHITE,fg=BG) if str(b["state"])!="disabled" else None)
        b.bind("<Leave>", lambda e,b=b: b.config(bg=b._orig_bg,fg=b._orig_fg) if str(b["state"])!="disabled" else None)
        return b

    def _entry(self, parent, variable, **kw):
        return tk.Entry(parent, textvariable=variable, font=FONT_MONOS,
                        fg=WHITE, bg=BG3, insertbackground=WHITE, relief="flat", bd=5,
                        disabledbackground=DIS_BG, disabledforeground=DIS_FG, **kw)

    def _make_popup(self, title, w, h):
        sw = self.winfo_screenwidth(); sh = self.winfo_screenheight()
        win = tk.Toplevel(self); win.title(title); win.configure(bg=BG2)
        win.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        win.resizable(False, False); win.grab_set(); win.transient(self)
        win.lift(); win.focus_force(); return win

    def _centered_msgbox(self, kind, title, msg, parent=None):
        icons = {"info": ("ℹ", ACCENT), "warn": ("⚠", AMBER),
                 "error": ("✕", RED),   "yesno": ("?", ACCENT2)}
        icon_txt, icon_col = icons.get(kind, ("ℹ", ACCENT))
        lines   = msg.count("\n") + 1
        max_len = max((len(l) for l in msg.splitlines()), default=30)
        W = min(max(380, max_len * 7 + 80), 560)
        H = min(max(190, lines * 22 + 160), 420)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        win = tk.Toplevel(parent or self); win.title(title); win.configure(bg=BG2)
        win.geometry(f"{W}x{H}+{(sw-W)//2}+{(sh-H)//2}")
        win.resizable(False, False); win.grab_set(); win.transient(parent or self)
        win.lift(); win.focus_force()
        tk.Frame(win, bg=icon_col, height=3).pack(fill="x")
        body = tk.Frame(win, bg=BG2); body.pack(fill="both", expand=True, padx=24, pady=16)
        top = tk.Frame(body, bg=BG2); top.pack(fill="x", pady=(0, 10))
        tk.Label(top, text=icon_txt, font=("Segoe UI", 20), fg=icon_col, bg=BG2).pack(side="left", padx=(0, 12))
        tk.Label(top, text=title, font=("Consolas", 11, "bold"), fg=WHITE, bg=BG2).pack(side="left", anchor="w")
        tk.Label(body, text=msg, font=("Consolas", 9), fg="#a6adc8", bg=BG2,
                 justify="left", anchor="w", wraplength=W - 60).pack(anchor="w", pady=(0, 14))
        tk.Frame(body, bg=SEL_BG, height=1).pack(fill="x", pady=(0, 10))
        btn_row = tk.Frame(body, bg=BG2); btn_row.pack(fill="x")
        result = [None]
        def _close(val=None):
            result[0] = val; win.grab_release(); win.destroy()
        if kind == "yesno":
            self._btn(btn_row, "No",  lambda: _close(False), "#45475a", WHITE).pack(side="left")
            self._btn(btn_row, "Si",  lambda: _close(True),  ACCENT2,   BG  ).pack(side="right")
        else:
            self._btn(btn_row, "OK",  lambda: _close(True),  ACCENT2,   BG  ).pack(side="right")
        win.bind("<Return>", lambda e: _close(True))
        win.bind("<Escape>", lambda e: _close(False))
        win.wait_window(); return result[0]

    # ── BUILD ────────────────────────────────────────────────
    def _build(self):
        # Filo d'accento in cima alla finestra
        tk.Frame(self, bg=ACCENT2, height=2).pack(fill="x")

        bar = tk.Frame(self, bg=BG2, height=54); bar.pack(fill="x"); bar.pack_propagate(False)
        tk.Label(bar, text="\u2b21", font=("Segoe UI",26), fg=ACCENT2, bg=BG2).pack(side="left", padx=(16,10), pady=6)
        tk.Label(bar, text="Mainframe",     font=FONT_TITLE, fg=WHITE,   bg=BG2).pack(side="left")
        tk.Label(bar, text=" \u2194 ",      font=FONT_TITLE, fg=SUBTEXT, bg=BG2).pack(side="left")
        tk.Label(bar, text="Claude Bridge", font=FONT_TITLE, fg=ACCENT2, bg=BG2).pack(side="left")

        # Badge di stato connessione (pill)
        self._status_pill = tk.Frame(bar, bg=BG3, highlightthickness=1, highlightbackground=SEL_BG)
        self._status_pill.pack(side="right", padx=16, pady=11)
        self.cdot = tk.Label(self._status_pill, text="\u25cf", font=("Segoe UI",11), fg=RED, bg=BG3)
        self.cdot.pack(side="left", padx=(11,5), pady=3)
        self.clbl = tk.Label(self._status_pill, text="Disconnesso", font=FONT_SM, fg=SUBTEXT, bg=BG3)
        self.clbl.pack(side="left", padx=(0,12), pady=3)
        tk.Frame(self, bg=SEL_BG, height=1).pack(fill="x")

        body = tk.Frame(self, bg=BG); body.pack(fill="both", expand=True, padx=10, pady=(6,0))
        left = tk.Frame(body, bg=BG, width=350); left.pack(side="left", fill="y", padx=(0,8)); left.pack_propagate(False)
        right = tk.Frame(body, bg=BG); right.pack(side="left", fill="both", expand=True)
        self._left(left)

        _tab_font = ("Consolas", 9) if sys.platform=="win32" else ("Menlo", 9)
        self._tab_font_tk = _tab_font

        self._tabbar = tk.Canvas(right, bg=BG2, height=38, highlightthickness=0, bd=0)
        self._tabbar.pack(fill="x")
        self._tabbar.bind("<Button-1>", self._on_tabbar_click)
        self._tabbar.bind("<Motion>",   self._on_tabbar_motion)
        self._tabbar.bind("<Leave>", self._on_tabbar_leave)

        self.src_nb = tk.Frame(right, bg=BG, highlightthickness=0, bd=0)
        self.src_nb.pack(fill="both", expand=True)
        self._nb_pages   = []
        self._nb_current = 0

        self.v_find_global = tk.StringVar()
        self._FIND_PLACEHOLDER = "Cerca nel file..."
        self._find_count_labels = []
        self._find_matches = []
        self._find_match_idx = -1

        def _search_all(*_):
            q = self.v_find_global.get()
            if q == self._FIND_PLACEHOLDER: q = ""
            total = 0
            self._find_matches.clear()
            self._find_match_idx = -1
            for st in self.open_sources:
                try:
                    st.stxt.tag_remove("search_hi", "1.0", "end")
                    if not q: continue
                    count = 0; start = "1.0"
                    is_active = st is self._get_active_source()
                    first_pos = None
                    while True:
                        pos = st.stxt.search(q, start, stopindex="end", nocase=True)
                        if not pos: break
                        end = f"{pos}+{len(q)}c"
                        st.stxt.tag_add("search_hi", pos, end)
                        if is_active:
                            self._find_matches.append(pos)
                            if first_pos is None: first_pos = pos
                        count += 1; start = end
                    if is_active and first_pos:
                        st.stxt.see(first_pos)
                        self._find_match_idx = 0
                    total += count
                except Exception: pass
            txt = f"{total}" if (q and total) else ("—" if q else "    ")
            for lbl in self._find_count_labels:
                try: lbl.config(text=txt)
                except Exception: pass

        def _find_next(direction=1):
            if not self._find_matches: return
            self._find_match_idx = (self._find_match_idx + direction) % len(self._find_matches)
            pos = self._find_matches[self._find_match_idx]
            st = self._get_active_source()
            if st and st.stxt:
                st.stxt.see(pos)
                st.stxt.tag_remove("search_cur", "1.0", "end")
                q = self.v_find_global.get()
                if q and q != self._FIND_PLACEHOLDER:
                    end = f"{pos}+{len(q)}c"
                    st.stxt.tag_add("search_cur", pos, end)
                    st.stxt.tag_config("search_cur", background="#f9e2af", foreground="black",
                                       relief="raised", borderwidth=1)

        self._search_all = _search_all
        self._find_next  = _find_next
        self.v_find_global.trace_add("write", _search_all)

        def _ctrlf(e):
            st = self._get_active_source()
            if st and hasattr(st, '_srch_entry'):
                try: st._srch_entry.focus_set()
                except Exception: pass
            return "break"
        self.bind("<Control-f>", _ctrlf)
        self.bind("<Control-F>", _ctrlf)
        self.bind("<F5>",        lambda e: (_find_next(+1), "break")[1])
        self.bind("<Shift-F5>",  lambda e: (_find_next(-1), "break")[1])

        self._placeholder_frame = tk.Frame(self.src_nb, bg=BG)
        self._placeholder_frame.place(relx=0, rely=0, relwidth=1, relheight=1)
        self._nb_pages.append((None, self._placeholder_frame))
        self._show_placeholder_content()
        self.after(50,  self._draw_tabs)
        self.after(200, self._draw_tabs)

        self._bot_expanded = False
        toggle_bar = tk.Frame(right, bg=BG2, height=32)
        toggle_bar.pack(fill="x", pady=(4,0)); toggle_bar.pack_propagate(False)
        bottom = tk.Frame(right, bg=BG2)

        self._toggle_arrow = tk.Label(toggle_bar, text="▲", font=("Segoe UI", 9),
                                      fg=SUBTEXT, bg=BG2, cursor="hand2")
        self._toggle_arrow.pack(side="right", padx=10)

        def _toggle_bottom():
            if self._bot_expanded:
                bottom.pack_forget(); self._toggle_arrow.config(text="▲"); self._bot_expanded = False
            else:
                bottom.pack(fill="x", after=toggle_bar); self._toggle_arrow.config(text="▼"); self._bot_expanded = True

        self._toggle_arrow.bind("<Button-1>", lambda e: _toggle_bottom())

        def _show_bot(idx, tabs, btns):
            if not self._bot_expanded: _toggle_bottom()
            for i, (t, b) in enumerate(zip(tabs, btns)):
                if i == idx:
                    t.place(relx=0, rely=0, relwidth=1, relheight=1); t.lift()
                    b.config(fg=WHITE, bg=BG3)
                    tk.Frame(b, bg=ACCENT2, height=2).place(relx=0, rely=1.0, anchor="sw", relwidth=1)
                else:
                    t.place_forget(); b.config(fg=SUBTEXT, bg=BG2)

        btn_ana = tk.Button(toggle_bar, text="  ⬡ Analisi AI  ", font=FONT_UI,
                            fg=WHITE, bg=BG3, relief="flat", bd=0, highlightthickness=0, cursor="hand2", pady=6)
        btn_log = tk.Button(toggle_bar, text="  \U0001f4cb Log  ", font=FONT_UI,
                            fg=SUBTEXT, bg=BG2, relief="flat", bd=0, highlightthickness=0, cursor="hand2", pady=6)
        btn_ana.pack(side="left"); btn_log.pack(side="left")

        _tabs_ref = []
        _btns = [btn_ana, btn_log]
        btn_ana.config(command=lambda: _show_bot(0, _tabs_ref, _btns))
        btn_log.config(command=lambda: _show_bot(1, _tabs_ref, _btns))
        tk.Frame(btn_ana, bg=ACCENT2, height=2).place(relx=0, rely=1.0, anchor="sw", relwidth=1)

        tk.Frame(bottom, bg=SEL_BG, height=1).pack(fill="x")
        bot_content = tk.Frame(bottom, bg=BG, height=258); bot_content.pack(fill="both", expand=True)
        bot_content.pack_propagate(False)

        t_ana = tk.Frame(bot_content, bg=BG, highlightthickness=0, bd=0)
        t_log = tk.Frame(bot_content, bg=BG, highlightthickness=0, bd=0)
        _tabs_ref += [t_ana, t_log]
        t_ana.place(relx=0, rely=0, relwidth=1, relheight=1)
        self._tab_ana(t_ana); self._tab_log(t_log)

    def _show_placeholder_content(self):
        f = self._placeholder_frame
        tk.Label(f, text="\u2b21", font=("Segoe UI",48), fg=BG3, bg=BG).pack(pady=(50,8))
        tk.Label(f, text="Nessun sorgente aperto", font=("Segoe UI",14), fg=SUBTEXT, bg=BG).pack()
        tk.Label(f, text="Fai doppio clic su un membro nella lista per aprirlo",
                 font=FONT_SM, fg=BG3, bg=BG).pack(pady=(4,0))

    def _left(self, p):
        cf = tk.LabelFrame(p, text=" CONNESSIONE FTP ", font=FONT_SM, fg=SUBTEXT, bg=BG2, bd=1, relief="solid")
        cf.pack(fill="x", pady=(0,12))
        ci = tk.Frame(cf, bg=BG2); ci.pack(fill="x", padx=10, pady=10)
        for row, lbl in enumerate(["Host","Porta","UserID","Password"]):
            tk.Label(ci, text=lbl, font=FONT_SM, fg=SUBTEXT, bg=BG2).grid(row=row, column=0, sticky="w", pady=2)
        self.ent_host = self._entry(ci, self.v_host);            self.ent_host.grid(row=0, column=1, sticky="ew", padx=(10,0), pady=2)
        self.ent_port = self._entry(ci, self.v_port);            self.ent_port.grid(row=1, column=1, sticky="ew", padx=(10,0), pady=2)
        self.ent_user = self._entry(ci, self.v_user);            self.ent_user.grid(row=2, column=1, sticky="ew", padx=(10,0), pady=2)
        self.ent_pass = self._entry(ci, self.v_pass, show="*");  self.ent_pass.grid(row=3, column=1, sticky="ew", padx=(10,0), pady=2)
        self.ent_user.bind("<Return>", lambda e: self._connect())
        self.ent_pass.bind("<Return>", lambda e: self._connect())
        ci.columnconfigure(1, weight=1)
        br = tk.Frame(ci, bg=BG2); br.grid(row=4, column=0, columnspan=2, pady=(12,0), sticky="ew")
        self.btn_conn = self._btn(br, "Connetti",    self._connect,    GREEN, BG)
        self.btn_disc = self._btn(br, "Disconnetti", self._disconnect, RED,   BG)
        self.btn_conn.pack(side="left", fill="x", expand=True, padx=(0,4))
        self.btn_disc.pack(side="left", fill="x", expand=True, padx=(4,0))

        pf = tk.LabelFrame(p, text=" LIBRERIA PDS ", font=FONT_SM, fg=SUBTEXT, bg=BG2, bd=1, relief="solid")
        pf.pack(fill="x", pady=(0,12))
        pi = tk.Frame(pf, bg=BG2); pi.pack(fill="x", padx=10, pady=10)
        self.ent_pds = self._entry(pi, self.v_pds); self.ent_pds.pack(fill="x", pady=(0,10))
        pb2 = tk.Frame(pi, bg=BG2); pb2.pack(fill="x")
        self.btn_libs = self._btn(pb2, " \u2630 ", self._open_lib_manager, AMBER, BG)
        self.btn_list = self._btn(pb2, "Carica Lista", self._list_members, GREEN, BG)
        self.btn_libs.pack(side="left", padx=(0,4))
        self.btn_list.pack(side="left", fill="x", expand=True)
        lf_row = tk.Frame(pi, bg=BG2); lf_row.pack(fill="x", pady=(8,0))
        self.btn_open_local = self._btn(lf_row, "\U0001f4c2  Apri file da PC", self._open_local_file, "#45475a", WHITE)
        self.btn_open_local.pack(fill="x")

        mf = tk.LabelFrame(p, text=" MEMBRI ", font=FONT_SM, fg=SUBTEXT, bg=BG2, bd=1, relief="solid")
        mf.pack(fill="both", expand=True)
        mi = tk.Frame(mf, bg=BG2); mi.pack(fill="both", expand=True, padx=10, pady=10)
        cnt_row = tk.Frame(mi, bg=BG2); cnt_row.pack(fill="x", pady=(0,5))
        self.mcnt = tk.Label(cnt_row, text="— membri", font=FONT_SM, fg=AMBER, bg=BG2); self.mcnt.pack(side="left")
        self.open_badge = tk.Label(cnt_row, text="", font=FONT_SM, fg=SUBTEXT, bg=BG2); self.open_badge.pack(side="right")
        sr = tk.Frame(mi, bg=BG3, bd=0); sr.pack(fill="x", pady=(0,8))
        tk.Label(sr, text=" \u2315 ", font=("Segoe UI",11), fg=SUBTEXT, bg=BG3).pack(side="left", padx=2)
        self.v_srch.trace_add("write", self._filter)
        self.ent_srch = tk.Entry(sr, textvariable=self.v_srch, font=FONT_MONOS,
                                 fg=WHITE, bg=BG3, insertbackground=WHITE, relief="flat", bd=5,
                                 disabledbackground=DIS_BG, disabledforeground=DIS_FG)
        self.ent_srch.pack(side="left", fill="x", expand=True)
        def _limit_srch(*_):
            v = self.v_srch.get()
            if len(v) > 8:
                self.v_srch.set(v[:8])
        self.v_srch.trace_add("write", _limit_srch)
        lb_cont = tk.Frame(mi, bg=BG, bd=0); lb_cont.pack(fill="both", expand=True)
        self.sb_lb = DarkScrollbar(lb_cont, hide_when_full=True); self.sb_lb.pack(side="right", fill="y")
        self.lb = tk.Listbox(lb_cont, font=FONT_MONOS, fg=WHITE, bg=BG,
                             selectbackground="#2F65CA", selectforeground="#FFFFFF",
                             relief="flat", yscrollcommand=self._on_lb_scroll,
                             activestyle="none", cursor="hand2", bd=0, highlightthickness=0)
        self.lb.pack(side="left", fill="both", expand=True)
        self.sb_lb.configure(command=self.lb.yview)
        self.lb.bind("<<ListboxSelect>>", self._on_sel)
        self.lb.bind("<Double-1>",        self._download)

    def _tab_ana(self, p):
        tb = tk.Frame(p, bg=BG2, pady=6); tb.pack(fill="x")
        tk.Frame(p, bg=SEL_BG, height=1).pack(fill="x")
        w = tk.Frame(p, bg=BG3); w.pack(fill="both", expand=True, padx=1, pady=1)
        vs_r = DarkScrollbar(w, hide_when_full=False); vs_r.pack(side="right", fill="y")
        self.rtxt = tk.Text(w, font=FONT_MONO, fg=WHITE, bg=BG3, insertbackground=WHITE,
                            relief="flat", wrap="word", yscrollcommand=vs_r.set,
                            state="disabled", bd=8, selectbackground=SEL_BG)
        self.rtxt.pack(fill="both", expand=True); vs_r.configure(command=self.rtxt.yview)
        self._placeholder_ai = tk.Frame(w, bg=BG3)
        self._placeholder_ai.place(relx=0.5, rely=0.5, anchor="center")
        tk.Label(self._placeholder_ai, text="⬡", font=("Segoe UI", 36),
                 fg="#5A5A5A", bg=BG3).pack(pady=(0, 8))
        tk.Label(self._placeholder_ai, text="Features in arrivo",
                 font=("Consolas", 13, "bold"), fg="#6E6E6E", bg=BG3).pack()
        tk.Label(self._placeholder_ai, text="Analisi AI del sorgente mainframe",
                 font=FONT_SM, fg="#5A5A5A", bg=BG3).pack(pady=(4, 0))

    def _tab_log(self, p):
        br = tk.Frame(p, bg=BG2, pady=5); br.pack(fill="x", side="bottom")
        self._btn(br, "Pulisci log", lambda: self._clear_log(), "#45475a", WHITE).pack(side="right", padx=8)
        tk.Frame(p, bg=SEL_BG, height=1).pack(fill="x", side="bottom")
        w = tk.Frame(p, bg=BG3); w.pack(fill="both", expand=True, padx=1, pady=1)
        vs_l = DarkScrollbar(w, hide_when_full=False); vs_l.pack(side="right", fill="y")
        self.ltxt = tk.Text(w, font=FONT_MONOS, fg=SUBTEXT, bg=BG3, insertbackground=WHITE,
                            relief="flat", wrap="word", yscrollcommand=vs_l.set, state="disabled", bd=8)
        self.ltxt.pack(fill="both", expand=True); vs_l.configure(command=self.ltxt.yview)

    # ─────────────────────────────────────────────────────────
    # ── CTRL+CLICK: APERTURA COPY / DCLGEN ──────────────────
    # ─────────────────────────────────────────────────────────

    def _get_cobol_word_at(self, stxt, index):
        try:
            line_no, col = map(int, index.split("."))
            line_text = stxt.get(f"{line_no}.0", f"{line_no}.end")
        except Exception:
            return None, None, None

        valid = re.compile(r'[A-Za-z0-9#$@\-]')

        start = col
        while start > 0 and valid.match(line_text[start - 1] if start - 1 < len(line_text) else ""):
            start -= 1

        end = col
        while end < len(line_text) and valid.match(line_text[end]):
            end += 1

        word = line_text[start:end].strip("-").strip()
        if not word:
            return None, None, None

        return word.upper(), f"{line_no}.{start}", f"{line_no}.{end}"

    def _classify_copy_word(self, stxt, word, click_index):
        try:
            line_no = int(click_index.split(".")[0])
            line_text = stxt.get(f"{line_no}.0", f"{line_no}.end")
            area = line_text[6:72].upper() if len(line_text) > 6 else line_text.upper()
        except Exception:
            return None

        # ── EXEC SQL INCLUDE nomemembro END-EXEC  (DCLGEN) ──
        m_inc = re.search(r'\bEXEC\s+SQL\s+INCLUDE\s+(\S+)', area)
        if m_inc and m_inc.group(1).rstrip(".") == word:
            return ('DCLGEN', word, DCLGEN_LIB)

        # ── COPY nomemembro ──
        m_copy = re.search(r'\bCOPY\s+([A-Z0-9#$@\-]+)', area)
        if m_copy and m_copy.group(1).rstrip(".") == word:
            if word.startswith("DCL"):
                return ('DCLGEN', word, DCLGEN_LIB)
            return ('COPY', word, COPYLIB_LIB)

        # ── Cerca nelle righe vicine (riga di continuazione) ──
        if line_no > 1:
            prev = stxt.get(f"{line_no-1}.0", f"{line_no-1}.end")
            prev_area = prev[6:72].upper() if len(prev) > 6 else prev.upper()
            m_prev = re.search(r'\bCOPY\s+([A-Z0-9#$@\-]*)\s*$', prev_area)
            if m_prev:
                name = (m_prev.group(1) or word).rstrip(".")
                if not name: name = word
                if name.startswith("DCL"):
                    return ('DCLGEN', name, DCLGEN_LIB)
                return ('COPY', name, COPYLIB_LIB)

        return None

    def _on_ctrl_click(self, event, st_obj):
        """Handler per Ctrl+Click sinistro sull'editor sorgente."""
        stxt = st_obj.stxt
        if not stxt: return "break"

        idx = stxt.index(f"@{event.x},{event.y}")
        word, w_start, w_end = self._get_cobol_word_at(stxt, idx)
        if not word:
            return "break"

        result = self._classify_copy_word(stxt, word, idx)
        if not result:
            self.log(f"Ctrl+Click: '{word}' non è una COPY né DCLGEN riconoscibile.", "WARN")
            return "break"

        kind, member_name, _ = result

        # ── Prova SEMPRE entrambe le librerie, nell'ordine:
        #    prima COPYLIB_LIB, poi DCLGEN_LIB
        libs_to_try = [COPYLIB_LIB, DCLGEN_LIB]
        self.log(f"Ctrl+Click: ricerca '{member_name}' in {libs_to_try} …")

        # Flash highlight sulla parola cliccata
        if w_start and w_end:
            stxt.tag_config("ctrl_click_hi", background=ACCENT2, foreground=BG)
            stxt.tag_add("ctrl_click_hi", w_start, w_end)
            stxt.after(350, lambda: stxt.tag_remove("ctrl_click_hi", "1.0", "end"))

        if not self.ftp:
            self._centered_msgbox("warn", "Non connesso",
                "Devi essere connesso al mainframe per aprire una COPY/DCLGEN.")
            return "break"

        self._fetch_copy_member(member_name, libs_to_try, kind)
        return "break"

    def _fetch_copy_member(self, member_name: str, libs_to_try, kind: str):
        """
        Scarica il membro 'member_name' provando le librerie in 'libs_to_try'
        nell'ordine indicato su una connessione FTP dedicata.
        Apre il popup con la prima libreria che risponde positivamente.
        Se nessuna contiene il membro, mostra un errore esplicito con l'elenco.
        'libs_to_try' può essere una stringa (singola lib) o una lista.
        """
        if isinstance(libs_to_try, str):
            libs_to_try = [libs_to_try]

        host = self.v_host.get().strip()
        port = int(self.v_port.get().strip())
        user = self.v_user.get().strip()
        pw   = self.v_pass.get().strip()

        # ── Popup di attesa ───────────────────────────────────
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        W, H = 400, 120
        wait_win = tk.Toplevel(self)
        wait_win.title(f"Ricerca {member_name}…")
        wait_win.configure(bg=BG2)
        wait_win.geometry(f"{W}x{H}+{(sw-W)//2}+{(sh-H)//2}")
        wait_win.resizable(False, False)
        wait_win.overrideredirect(True)
        wait_win.attributes("-topmost", True)
        accent_col = ACCENT2 if kind == "COPY" else "#cba6f7"
        tk.Frame(wait_win, bg=accent_col, height=3).pack(fill="x")
        wb = tk.Frame(wait_win, bg=BG2); wb.pack(fill="both", expand=True, padx=18, pady=12)
        icon_txt = "📋" if kind == "COPY" else "🗃"
        n_libs = len(libs_to_try)
        tk.Label(wb,
                 text=f"{icon_txt}  Ricerca '{member_name}' in {n_libs} libreri{'a' if n_libs == 1 else 'e'}…",
                 font=("Consolas", 10, "bold"), fg=WHITE, bg=BG2).pack(anchor="w")
        status_lbl = tk.Label(wb, text=f"{libs_to_try[0]}({member_name})",
                              font=FONT_MONOS, fg=AMBER, bg=BG2)
        status_lbl.pack(anchor="w", pady=(4, 0))
        pb = ttk.Progressbar(wb, mode="indeterminate")
        pb.pack(fill="x", pady=(8, 0)); pb.start(10)
        wait_win.update()

        def _update_status(msg):
            self.after(0, lambda m=msg: status_lbl.config(text=m))

        def do():
            ftp2       = None
            found_lib  = None
            found_txt  = None

            try:
                ftp2 = ftplib.FTP()
                ftp2.connect(host, port, timeout=30)
                ftp2.login(user, pw)
                ftp2.set_pasv(True)
                ftp2.sendcmd("TYPE A")
                ftp2.encoding = "latin-1"

                for lib in libs_to_try:
                    _update_status(f"{lib}({member_name})")
                    self.log(f"Provo {lib}({member_name})…")
                    lines = []
                    try:
                        ftp2.retrlines(f"RETR '{lib}({member_name})'", lines.append)
                        # Successo: membro trovato in questa libreria
                        found_lib = lib
                        found_txt = "\n".join(lines).replace("{", "à")
                        self.log(f"Trovato in {lib}.", "OK")
                        break
                    except ftplib.error_reply as e:
                        if not str(e).startswith("200"):
                            self.log(f"Non trovato in {lib}: {e}", "WARN")
                    except ftplib.error_perm as e:
                        self.log(f"Non trovato in {lib}: {e}", "WARN")
                    except Exception as e:
                        self.log(f"Errore su {lib}: {e}", "WARN")

            except Exception as e:
                self.after(0, lambda err=e: _on_error_conn(err))
                return
            finally:
                try:
                    if ftp2: ftp2.quit()
                except Exception:
                    pass

            if found_lib is not None:
                lib_ok  = found_lib
                txt_ok  = found_txt
                self.after(0, lambda l=lib_ok, t=txt_ok: _on_success(t, l))
            else:
                self.after(0, _on_not_found)

        def _on_success(txt, lib_found):
            try: pb.stop(); wait_win.destroy()
            except Exception: pass
            self._show_copy_popup(member_name, lib_found, kind, txt)

        def _on_not_found():
            try: pb.stop(); wait_win.destroy()
            except Exception: pass
            libs_str = "\n".join(f"  • {l}({member_name})" for l in libs_to_try)
            self._centered_msgbox(
                "error",
                f"Membro '{member_name}' non trovato",
                f"Il membro non è stato trovato in nessuna delle librerie cercate:\n\n"
                f"{libs_str}"
            )
            self.log(f"'{member_name}' non trovato in: {libs_to_try}", "ERR")

        def _on_error_conn(err):
            try: pb.stop(); wait_win.destroy()
            except Exception: pass
            self._centered_msgbox(
                "error",
                "Errore connessione FTP",
                f"Impossibile connettersi per scaricare '{member_name}':\n\n{err}"
            )
            self.log(f"Errore connessione FTP per '{member_name}': {err}", "ERR")

        threading.Thread(target=do, daemon=True).start()

    def _show_copy_popup(self, member_name: str, lib: str, kind: str, txt: str):
        """
        Apre un popup con l'editor identico a quello principale
        per visualizzare il contenuto di una COPY o DCLGEN.
        """
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        W = min(1100, sw - 100)
        H = min(780,  sh - 100)

        accent_col = ACCENT if kind == "COPY" else ACCENT2
        icon_txt   = "📋" if kind == "COPY" else "🗃"

        win = tk.Toplevel(self)
        win.title(f"{kind}: {lib}({member_name})")
        win.configure(bg=BG)
        win.geometry(f"{W}x{H}+{(sw-W)//2}+{(sh-H)//2}")
        win.resizable(True, True)
        win.transient(self); win.lift(); win.focus_force()

        # ── Header ────────────────────────────────────────────
        tk.Frame(win, bg=accent_col, height=3).pack(fill="x")
        hdr = tk.Frame(win, bg=BG2, height=50); hdr.pack(fill="x"); hdr.pack_propagate(False)
        SEP_COL = "#4a4a5e"
        _BOLD = ("Consolas", 13, "bold") if sys.platform=="win32" else ("Menlo", 13, "bold")
        _META = ("Consolas", 10)         if sys.platform=="win32" else ("Menlo", 10)

        inner = tk.Frame(hdr, bg=BG2); inner.place(relx=0, rely=0.5, anchor="w", x=12)
        tk.Label(inner, text=icon_txt, font=("Segoe UI", 14), fg=accent_col, bg=BG2).pack(side="left", padx=(0, 8))
        tk.Label(inner, text=member_name, font=_BOLD, fg=WHITE, bg=BG2).pack(side="left")
        tk.Frame(inner, bg=SEP_COL, width=2, height=16).pack(side="left", padx=12)
        tk.Label(inner, text=kind, font=_META, fg=accent_col, bg=BG2).pack(side="left")
        tk.Frame(inner, bg=SEP_COL, width=2, height=16).pack(side="left", padx=12)
        tk.Label(inner, text=lib, font=_META, fg=AMBER, bg=BG2).pack(side="left")
        tk.Frame(inner, bg=SEP_COL, width=2, height=16).pack(side="left", padx=12)
        n_lines = len(txt.splitlines())
        tk.Label(inner, text=f"{n_lines} righe", font=_META, fg=SUBTEXT, bg=BG2).pack(side="left")

        close_btn = tk.Button(hdr, text="✕", font=("Segoe UI", 13),
                              fg="#5a5a6a", bg=BG2, relief="flat", bd=0,
                              cursor="hand2", highlightthickness=0,
                              activebackground=BG2, activeforeground=RED,
                              command=win.destroy)
        close_btn.place(relx=1.0, rely=0.5, anchor="e", x=-14)
        close_btn.bind("<Enter>", lambda e: close_btn.config(fg=RED))
        close_btn.bind("<Leave>", lambda e: close_btn.config(fg="#5a5a6a"))

        # ── Barra ricerca ─────────────────────────────────────
        tk.Frame(win, bg=SEP_COL, height=1).pack(fill="x")
        toolbar = tk.Frame(win, bg=BG2, height=38); toolbar.pack(fill="x"); toolbar.pack_propagate(False)

        v_find = tk.StringVar()
        PH = "Cerca…"
        srch_frame = tk.Frame(toolbar, bg="#1a1a2a", highlightthickness=1,
                              highlightbackground="#3a3a4a")
        srch_frame.pack(side="left", padx=(10, 6), pady=6)
        tk.Label(srch_frame, text="🔍", font=("Segoe UI", 9), fg="#5a5a6a", bg="#1a1a2a").pack(side="left", padx=(6,2))
        srch_ent = tk.Entry(srch_frame, textvariable=v_find, font=("Consolas", 10),
                            fg="#9a9aaa", bg="#1a1a2a", insertbackground="#9a9aaa",
                            relief="flat", bd=0, width=26)
        srch_ent.pack(side="left", pady=4, padx=(0, 2))
        srch_ent.insert(0, PH); srch_ent.config(fg="#4a4a5a")
        cnt_lbl = tk.Label(srch_frame, text="    ", font=("Consolas", 9),
                           fg="#5a5a6a", bg="#1a1a2a", width=4, anchor="w")
        cnt_lbl.pack(side="left", padx=(0, 5))

        def _save_local():
            p = filedialog.asksaveasfilename(
                defaultextension=".cpy",
                initialfile=f"{member_name}.cpy",
                filetypes=[("COBOL Copy", "*.cpy"), ("Text", "*.txt"), ("Tutti", "*.*")]
            )
            if p:
                with open(p, "w", encoding="utf-8") as f: f.write(txt)
                self.log(f"{kind} '{member_name}' salvata: {p}", "OK")

        save_btn = tk.Button(toolbar, text="⬇ Salva", font=FONT_UIB,
                             fg=BG, bg=accent_col, relief="flat", bd=0,
                             cursor="hand2", highlightthickness=0, padx=10, pady=4,
                             activebackground=WHITE, activeforeground=BG,
                             command=_save_local)
        save_btn.pack(side="right", padx=(0, 10), pady=6)

        tk.Frame(win, bg=SEP_COL, height=1).pack(fill="x")

        # ── Area editor ───────────────────────────────────────
        src_container = tk.Frame(win, bg="black"); src_container.pack(fill="both", expand=True)
        w_frame = tk.Frame(src_container, bg="black"); w_frame.pack(fill="both", expand=True, padx=1, pady=1)

        sb = DarkScrollbar(w_frame, hide_when_full=True); sb.pack(side="right", fill="y")

        ln_txt = tk.Text(w_frame, font=FONT_MONO, fg="#4a5a7a", bg="#0d0d0d",
                         width=7, state="disabled", relief="flat", bd=0, padx=4, pady=0,
                         highlightthickness=0, wrap="none", cursor="arrow",
                         selectbackground="#0d0d0d", selectforeground="#4a5a7a",
                         exportselection=False)
        ln_txt.pack(side="left", fill="y")
        tk.Frame(w_frame, bg="#1e1e2e", width=1).pack(side="left", fill="y")

        def _sync_ln(lo, hi):
            sb.set(lo, hi)
            ln_txt.yview_moveto(lo)

        stxt = tk.Text(w_frame, font=FONT_MONO, fg="#1EFF0B", bg="black",
                       insertbackground=WHITE, relief="flat", wrap="none",
                       yscrollcommand=_sync_ln,
                       state="normal", bd=0, padx=10, pady=0,
                       selectbackground=SEL_BG)
        stxt.pack(side="left", fill="both", expand=True)
        sb.configure(command=lambda *a: (stxt.yview(*a), ln_txt.yview_moveto(stxt.yview()[0])))

        for tag, col in [("kw_red","#FF1E07"),("kw_blue","#0024FF"),("kw_cics","#0055CC"),
                          ("comment","#57F2EC"),("pre_id","#0024FF"),
                          ("number","#fab387"),("string","#ffffff"),("dot","#FFE000"),
                          ("col17","#FFE000"),("eject","#003080"),
                          ("search_hi","#f9e2af"),("search_cur","#f9e2af")]:
            stxt.tag_config(tag, foreground=col)
        stxt.tag_config("search_hi",  background="#f9e2af", foreground="black")
        stxt.tag_config("search_cur", background="#f9e2af", foreground="black",
                        relief="raised", borderwidth=1)
        stxt.tag_raise("kw_blue"); stxt.tag_raise("kw_cics")

        stxt.insert("1.0", txt)
        stxt.config(state="disabled")

        _fake_st = SourceTab(member_name, txt, {})
        _fake_st.stxt = stxt
        _fake_st.is_local = False
        _fake_st.is_editing = False
        self._highlight(_fake_st)
        stxt.config(state="disabled")

        n = int(stxt.index("end-1c").split(".")[0])
        nums = "\n".join(f"{i:06d}" for i in range(1, n + 1))
        ln_txt.config(state="normal"); ln_txt.delete("1.0","end")
        ln_txt.insert("1.0", nums); ln_txt.config(state="disabled")

        # ── Ricerca nel popup ─────────────────────────────────
        _find_matches = []; _find_idx = [-1]

        def _do_search(*_):
            q = v_find.get()
            if q == PH: q = ""
            stxt.tag_remove("search_hi", "1.0", "end")
            stxt.tag_remove("search_cur", "1.0", "end")
            _find_matches.clear(); _find_idx[0] = -1
            if not q:
                cnt_lbl.config(text="    "); return
            start = "1.0"; first = None
            while True:
                pos = stxt.search(q, start, stopindex="end", nocase=True)
                if not pos: break
                end = f"{pos}+{len(q)}c"
                stxt.tag_add("search_hi", pos, end)
                _find_matches.append(pos)
                if first is None: first = pos
                start = end
            cnt_lbl.config(text=str(len(_find_matches)) if _find_matches else "—")
            if first:
                stxt.see(first); _find_idx[0] = 0
                stxt.tag_remove("search_cur", "1.0", "end")
                stxt.tag_add("search_cur", first, f"{first}+{len(q)}c")

        def _find_popup_next(direction=1):
            if not _find_matches: return
            _find_idx[0] = (_find_idx[0] + direction) % len(_find_matches)
            pos = _find_matches[_find_idx[0]]
            stxt.see(pos)
            stxt.tag_remove("search_cur", "1.0", "end")
            q = v_find.get()
            if q and q != PH:
                stxt.tag_add("search_cur", pos, f"{pos}+{len(q)}c")

        v_find.trace_add("write", _do_search)

        def _fi(e):
            if srch_ent.get() == PH: v_find.set(""); srch_ent.config(fg="#9a9aaa")
        def _fo(e):
            if not v_find.get():
                srch_ent.config(fg="#4a4a5a")
                srch_ent.after(1, lambda: srch_ent.insert(0, PH) if not v_find.get() else None)
        srch_ent.bind("<FocusIn>",  _fi)
        srch_ent.bind("<FocusOut>", _fo)
        srch_ent.bind("<Return>",   lambda e: _find_popup_next(+1))
        srch_ent.bind("<F5>",       lambda e: _find_popup_next(+1))
        srch_ent.bind("<Escape>",   lambda e: (v_find.set(""), stxt.focus_set()))
        win.bind("<F5>",            lambda e: _find_popup_next(+1))
        win.bind("<Shift-F5>",      lambda e: _find_popup_next(-1))
        win.bind("<Control-f>",     lambda e: srch_ent.focus_set())
        win.bind("<Control-F>",     lambda e: srch_ent.focus_set())
        win.bind("<Escape>",        lambda e: win.destroy())

        def _mw(e):
            try: stxt.yview_scroll(int(-1*(e.delta/120)), "units")
            except Exception: pass
        win.bind("<MouseWheel>", _mw)
        win.bind("<Button-4>", lambda e: stxt.yview_scroll(-1, "units"))
        win.bind("<Button-5>", lambda e: stxt.yview_scroll(+1, "units"))

        self.log(f"{kind} '{member_name}' aperta da {lib}.", "OK")

    # ─────────────────────────────────────────────────────────
    # ── ANALISI "INFO PROGRAMMA" ─────────────────────────────
    # ─────────────────────────────────────────────────────────

    def _parse_program_info(self, st_obj: "SourceTab") -> dict:
        src   = st_obj.txt
        lines = src.splitlines()

        info = {
            "copies":        [],
            "dclgens":       [],
            "is_cics":       False,
            "is_batch":      False,
            "compile_opts":  [],
            "has_linkage":   False,
            "jcl_refs":      [],
            "input_files":   [],
            "output_files":  [],
            "parm_cards":    [],
            "sql_queries":   [],
            "sql_count":     0,
        }

        cbl_pat = re.compile(r'^\s*(?:CBL|PROCESS)\s+(.+)', re.IGNORECASE)
        for line in lines[:20]:
            m = cbl_pat.match(line)
            if m:
                opts = [o.strip().upper() for o in m.group(1).split(',') if o.strip()]
                info["compile_opts"].extend(opts)

        src_area_b = []
        for line in lines:
            col7 = line[6:7] if len(line) > 6 else ""
            if col7 in ('*', '/'):
                continue
            area = line[6:72] if len(line) > 6 else line
            src_area_b.append(area)
        src_clean = "\n".join(src_area_b)

        info["has_linkage"] = bool(
            re.search(r'\bLINKAGE\s+SECTION\b', src_clean, re.IGNORECASE)
        )

        cics_from_cbl = any(
            re.match(r'CICS(OPT)?(\(.*\))?$', o) for o in info["compile_opts"]
        )
        cics_exec = bool(
            re.search(r'EXEC[\s\n]+CICS\b', src_clean, re.IGNORECASE | re.MULTILINE)
        )
        cics_eib_certain = re.compile(
            r'\b(DFHCOMMAREA|DFHEIBLK|EIBRESP|EIBRESP2|EIBCALEN'
            r'|EIBAID|EIBFN|EIBTRNID|EIBDATE|EIBTIME|DFHRESP)\b',
            re.IGNORECASE
        )
        cics_from_eib = bool(cics_eib_certain.search(src_clean))
        cics_verbs = re.compile(
            r'\b(SEND\s+MAP|RECEIVE\s+MAP|SEND\s+TEXT|SEND\s+PAGE'
            r'|XCTL\s+PROGRAM|LINK\s+PROGRAM|RETURN\s+TRANSID'
            r'|HANDLE\s+CONDITION|HANDLE\s+AID|IGNORE\s+CONDITION'
            r'|ASKTIME|FORMATTIME|SYNCPOINT)\b',
            re.IGNORECASE
        )
        cics_from_verbs = bool(cics_verbs.search(src_clean))
        info["is_cics"] = (
            cics_from_cbl
            or cics_exec
            or (cics_from_eib and cics_from_verbs)
        )
        info["is_batch"] = not info["is_cics"]
        cics_reasons = []
        if cics_from_cbl:   cics_reasons.append("opzione CBL/PROCESS CICS")
        if cics_exec:       cics_reasons.append("EXEC CICS nel sorgente")
        if cics_from_eib:   cics_reasons.append("area dati EIB (DFHCOMMAREA, DFHEIBLK, ...)")
        if cics_from_verbs: cics_reasons.append("verbi CICS (SEND MAP, XCTL, LINK PROGRAM, ...)")
        info["cics_reasons"] = cics_reasons

        copy_pat  = re.compile(r'\bCOPY\s+([A-Z0-9#$@\-]+)', re.IGNORECASE)
        copies_seen = set()
        for line in lines:
            if len(line) > 6 and line[6] in ('*', '/'): continue
            area = line[6:72] if len(line) > 6 else line
            for m in copy_pat.finditer(area):
                name = m.group(1).upper()
                if name not in copies_seen and name.upper() != "SQLCA":
                    copies_seen.add(name); info["copies"].append(name)

        dclgen_pat  = re.compile(
            r'(?:COPY\s+(DCL\w+)|EXEC\s+SQL\s+INCLUDE\s+(\w+)\s+END-EXEC)',
            re.IGNORECASE
        )
        dclgens_seen = set()
        for line in lines:
            if len(line) > 6 and line[6] in ('*', '/'): continue
            area = line[6:72] if len(line) > 6 else line
            m = dclgen_pat.search(area)
            if m:
                name = (m.group(1) or m.group(2) or "").upper()
                if name and name not in dclgens_seen and name.upper() != "SQLCA":
                    dclgens_seen.add(name); info["dclgens"].append(name)

        if info["is_batch"]:
            fd_map = {}; select_file = None; org_type = "SEQUENTIAL"
            for line in lines:
                if len(line) > 6 and line[6] in ('*', '/'): continue
                area = line[6:72] if len(line) > 6 else line
                up   = area.upper()
                ms = re.search(r'\bSELECT\s+(\S+)', up)
                if ms: select_file = ms.group(1).rstrip('.'); org_type = "SEQUENTIAL"
                mo = re.search(r'\bORGANIZATION\s+IS\s+(\w+)', up)
                if mo and select_file: org_type = mo.group(1)
                ma = re.search(r'\bACCESS\s+MODE\s+IS\s+(\w+)', up)
                if ma and select_file and ma.group(1) in ("RANDOM","DYNAMIC"):
                    org_type = "VSAM_" + org_type
                maz = re.search(r'\bASSIGN\s+TO\s+(\S+)', up)
                if maz and select_file:
                    fd_map[select_file] = {"assign": maz.group(1).rstrip('.'), "org": org_type}

            open_pat = re.compile(
                r'\bOPEN\s+(INPUT|OUTPUT|I-O|EXTEND)\s+((?:[A-Z0-9\-]+\s*)+)',
                re.IGNORECASE
            )
            for line in lines:
                if len(line) > 6 and line[6] in ('*', '/'): continue
                area = line[6:72] if len(line) > 6 else line
                for m in open_pat.finditer(area.upper()):
                    mode = m.group(1)
                    for n in m.group(2).split():
                        n = n.strip().rstrip('.')
                        if not n: continue
                        org = (fd_map.get(n) or {}).get("org", "SEQUENTIAL")
                        if mode == "INPUT":
                            if n not in info["input_files"]: info["input_files"].append(n)
                        elif mode in ("OUTPUT", "EXTEND"):
                            if n not in info["output_files"]: info["output_files"].append(n)
                        elif mode == "I-O":
                            if n not in info["input_files"]:  info["input_files"].append(n)
                            if n not in info["output_files"]: info["output_files"].append(n)

            parm_pat = re.compile(r'\b(SYSIN|SYSPAR|CARDIN|PARMIN|PARMCARD|CARD\w*)\b', re.IGNORECASE)
            for line in lines:
                if len(line) > 6 and line[6] in ('*', '/'): continue
                area = line[6:72] if len(line) > 6 else line
                for m in parm_pat.finditer(area):
                    name = m.group(1).upper()
                    if name not in info["parm_cards"]: info["parm_cards"].append(name)

        exec_sql_pat = re.compile(r'EXEC\s+SQL(.*?)END-EXEC', re.DOTALL | re.IGNORECASE)
        dml_keywords = re.compile(
            r'^\s*(SELECT|INSERT|UPDATE|DELETE|MERGE'
            r'|DECLARE\s+[\w][\w-]*\s+CURSOR'   # DECLARE nomecursore CURSOR
            r'|FETCH)',                           # OPEN e CLOSE esclusi: non interessano
            re.IGNORECASE
        )
        for block in exec_sql_pat.findall(src):
            block_stripped = block.strip()
            if dml_keywords.match(block_stripped):
                # Rimuove i numeri di riga COBOL (es. "000001", "000002" …)
                # che compaiono a fine o inizio di token quando il sorgente
                # ha righe continuation numerate
                cleaned = re.sub(r'\b\d{6}\b', '', block_stripped)
                query = "EXEC SQL " + re.sub(r'\s+', ' ', cleaned).strip() + " END-EXEC"
                info["sql_queries"].append(query)
        info["sql_count"] = len(info["sql_queries"])

        return info

    def _search_jcl_refs(self, member_name: str, callback, log_cb=None):
        if not self.ftp:
            self.after(0, lambda: callback([]))
            return

        host = self.v_host.get().strip()
        port = int(self.v_port.get().strip())
        user = self.v_user.get().strip()
        pw   = self.v_pass.get().strip()
        pgm  = member_name.strip().upper()

        def _log(msg, lv="INFO"):
            self.after(0, lambda m=msg, l=lv: self.log(f"[JCL] {m}", l))

        def _status(msg):
            if log_cb:
                self.after(0, lambda m=msg: log_cb(m))

        def do():
            found = []
            ftp2  = None
            try:
                _log(f"Connessione a {host}:{port} per ricerca JCL...")
                ftp2 = ftplib.FTP()
                ftp2.connect(host, port, timeout=60)
                ftp2.login(user, pw)
                ftp2.set_pasv(True)
                ftp2.sendcmd("TYPE A")
                ftp2.encoding = "latin-1"
                _log("Connesso. Recupero lista membri JCL...")

                jcl_members = []
                nlst_raw = []
                try:
                    ftp2.retrlines(f"NLST '{JCL_LIB}(*)'", nlst_raw.append)
                    cleaned = []
                    for name in nlst_raw:
                        name = name.strip()
                        if '(' in name and ')' in name:
                            name = name[name.index('(')+1 : name.index(')')]
                        elif '.' in name:
                            continue
                        if name:
                            cleaned.append(name)
                    jcl_members = cleaned
                    _log(f"NLST(*): {len(nlst_raw)} righe → {len(jcl_members)} membri")
                except Exception as e_nlst:
                    _log(f"NLST(*) fallito: {e_nlst} — provo LIST...", "WARN")
                    jcl_members = []
                    raw = []
                    try:
                        ftp2.cwd(f"'{JCL_LIB}'")
                        ftp2.retrlines("LIST", raw.append)
                    except Exception as e_list:
                        _log(f"LIST fallito: {e_list}", "ERR")
                    for l in raw:
                        parts = l.split()
                        if not parts: continue
                        first = parts[0].strip()
                        if first in ("Name", "Volume", "Migrated") or first.startswith("-"):
                            continue
                        if "TOTAL" in first.upper() or "VSAM" in first.upper():
                            continue
                        if re.match(r'^[A-Z0-9#$@][A-Z0-9#$@\-]{0,7}$', first, re.IGNORECASE):
                            jcl_members.append(first)

                if not jcl_members:
                    _log(f"NESSUN MEMBRO trovato in {JCL_LIB}", "ERR")
                    self.after(0, lambda f=found: callback(f))
                    return

                pgm_esc = re.escape(pgm)
                pat = re.compile(
                    r'(?<=[=\s])' + pgm_esc + r'(?=[,\s/\r\n]|$)',
                    re.IGNORECASE | re.MULTILINE
                )
                _log(f"Scansione {len(jcl_members)} JCL per '{pgm}'...")

                _status(f"⏳  Ricerca server-side per '{pgm}'...")
                srchfor_ok = False
                srchfor_cmds = [
                    f"SRCHFOR {pgm}",
                    f"SITE SRCHFOR {pgm}",
                    f"SITE SRCHFOR '{pgm}'",
                ]
                try:
                    ftp2.cwd(f"'{JCL_LIB}'")
                    resp = None
                    for cmd in srchfor_cmds:
                        try:
                            resp = ftp2.sendcmd(cmd)
                            if "Unrecognized" in resp or "unrecognized" in resp or "unknown" in resp.lower():
                                resp = None; continue
                            break
                        except Exception:
                            resp = None; continue

                    if not resp:
                        raise Exception("Nessuna variante SRCHFOR supportata")

                    srch_lines = []
                    ftp2.retrlines("LIST", srch_lines.append)

                    if len(srch_lines) > len(jcl_members) * 0.9:
                        raise Exception(f"SRCHFOR ha restituito {len(srch_lines)} righe — non ha filtrato")

                    for l in srch_lines:
                        parts = l.split()
                        if not parts: continue
                        first = parts[0].strip()
                        if first in ("Name","Volume","Migrated") or first.startswith("-"): continue
                        if "TOTAL" in first.upper(): continue
                        if re.match(r'^[A-Z0-9#$@][A-Z0-9#$@\-]{0,7}$', first, re.IGNORECASE):
                            found.append(first)
                    srchfor_ok = True

                except Exception as e_srch:
                    _log(f"SRCHFOR non disponibile: {e_srch} — scansione manuale", "WARN")
                    _status(f"⏳  Scansione manuale {len(jcl_members)} JCL...")
                    try: ftp2.quit()
                    except Exception: pass
                    ftp2 = ftplib.FTP()
                    ftp2.connect(host, port, timeout=60)
                    ftp2.login(user, pw)
                    ftp2.set_pasv(True)
                    ftp2.sendcmd("TYPE A")
                    ftp2.encoding = "latin-1"

                if not srchfor_ok:
                    total = len(jcl_members)
                    for i, jcl in enumerate(jcl_members[:6000]):
                        try:
                            jcl_lines = []
                            ftp2.retrlines(f"RETR '{JCL_LIB}({jcl})'", jcl_lines.append)
                            if pat.search("\n".join(jcl_lines)):
                                found.append(jcl)
                        except Exception as e_r:
                            _log(f"  Errore {jcl}: {e_r}", "WARN")
                        if i % 100 == 0:
                            _status(f"⏳  Scansione... ({i}/{total})")

                found = sorted(set(found))
                _status(f"✓  Completata — {len(found)} JCL trovati")

            except Exception as e:
                self.after(0, lambda err=e: self.log(f"[JCL] Errore generale: {err}", "ERR"))
            finally:
                try:
                    if ftp2: ftp2.quit()
                except Exception:
                    pass
            self.after(0, lambda f=found: callback(f))

        threading.Thread(target=do, daemon=True).start()

    def _show_info_popup(self, st_obj: "SourceTab"):
        info = self._parse_program_info(st_obj)

        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        W = min(1200, sw - 80)
        H = min(860,  sh - 80)
        win = tk.Toplevel(self)
        win.title(f"INFO PROGRAMMA — {st_obj.member}")
        win.configure(bg=BG)
        win.geometry(f"{W}x{H}+{(sw-W)//2}+{(sh-H)//2}")
        win.resizable(True, True)
        win.transient(self); win.lift(); win.focus_force()

        tk.Frame(win, bg=INFO_COL, height=3).pack(fill="x")
        hdr = tk.Frame(win, bg=BG2, height=52); hdr.pack(fill="x"); hdr.pack_propagate(False)
        tk.Label(hdr, text="ℹ", font=("Segoe UI", 22), fg=INFO_COL, bg=BG2).pack(side="left", padx=(14,8))
        tk.Label(hdr, text=f"INFO PROGRAMMA  —  {st_obj.member}", font=FONT_TITLE, fg=WHITE, bg=BG2).pack(side="left")
        tk.Frame(win, bg=SEL_BG, height=1).pack(fill="x")

        # ── TIPO PROGRAMMA: sezione FISSA fuori dal canvas scrollabile ──────
        fixed_info = tk.Frame(win, bg=BG)
        fixed_info.pack(fill="x", padx=0, pady=0)

        def _fixed_section_hdr(parent, title, color=INFO_COL):
            f = tk.Frame(parent, bg=BG)
            f.pack(fill="x", padx=14, pady=(10, 2))
            tk.Frame(f, bg=color, width=4).pack(side="left", fill="y")
            tk.Label(f, text=f"  {title}", font=FONT_MEM_TITLE, fg=color, bg=BG).pack(side="left")
            tk.Frame(parent, bg=SEL_BG, height=1).pack(fill="x", padx=14, pady=(0, 2))

        def _fixed_item(parent, label, value, val_color=WHITE):
            row = tk.Frame(parent, bg=BG); row.pack(fill="x", padx=18, pady=2)
            tk.Label(row, text=f"{label}:", font=FONT_SM, fg=SUBTEXT, bg=BG, width=22, anchor="w").pack(side="left")
            tk.Label(row, text=value, font=FONT_MONOS, fg=val_color, bg=BG, anchor="w").pack(side="left")

        _fixed_section_hdr(fixed_info, "TIPO PROGRAMMA", INFO_COL)
        _fixed_item(fixed_info, "Membro",            st_obj.member, WHITE)
        _fixed_item(fixed_info, "Libreria sorgente", self.v_pds.get().strip().upper(), AMBER)
        tk.Frame(win, bg=BG3, height=1).pack(fill="x")

        # ── Area scrollabile: solo COPY/DCLGEN e QUERY SQL ──────────────────
        outer = tk.Frame(win, bg=BG); outer.pack(fill="both", expand=True, padx=0, pady=0)
        canvas = tk.Canvas(outer, bg=BG, highlightthickness=0, bd=0)
        vsb = DarkScrollbar(outer, command=canvas.yview, hide_when_full=False)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        canvas.configure(yscrollcommand=vsb.set)

        scroll_frame = tk.Frame(canvas, bg=BG)
        canvas_win = canvas.create_window((0, 0), window=scroll_frame, anchor="nw")

        def _on_frame_configure(e):
            canvas.configure(scrollregion=canvas.bbox("all"))
        def _on_canvas_configure(e):
            canvas.itemconfig(canvas_win, width=e.width)
        scroll_frame.bind("<Configure>", _on_frame_configure)
        canvas.bind("<Configure>", _on_canvas_configure)
        canvas.after(50, lambda: canvas.configure(scrollregion=canvas.bbox("all")))

        def _on_mousewheel(e):
            try: canvas.yview_scroll(int(-1*(e.delta/120)), "units")
            except Exception: pass
        def _on_mousewheel_linux_up(e):
            try: canvas.yview_scroll(-1, "units")
            except Exception: pass
        def _on_mousewheel_linux_down(e):
            try: canvas.yview_scroll(1, "units")
            except Exception: pass

        outer.bind_all("<MouseWheel>",  _on_mousewheel)
        outer.bind_all("<Button-4>",    _on_mousewheel_linux_up)
        outer.bind_all("<Button-5>",    _on_mousewheel_linux_down)

        def _on_popup_close():
            try:
                outer.unbind_all("<MouseWheel>")
                outer.unbind_all("<Button-4>")
                outer.unbind_all("<Button-5>")
            except Exception: pass
            win.destroy()

        win.protocol("WM_DELETE_WINDOW", _on_popup_close)

        PAD = dict(padx=18, pady=4)

        def _section_hdr(title, color=INFO_COL):
            """Header di sezione sempre visibile nel canvas."""
            f = tk.Frame(scroll_frame, bg=BG2)
            f.pack(fill="x", padx=0, pady=(8, 0))
            tk.Frame(f, bg=color, width=4).pack(side="left", fill="y")
            tk.Label(f, text=f"  {title}", font=FONT_MEM_TITLE,
                     fg=color, bg=BG2, pady=7).pack(side="left")
            tk.Frame(scroll_frame, bg=SEL_BG, height=1).pack(fill="x", pady=0)

        def _list_items(body_frame, items, color=WHITE, placeholder="—"):
            if not items:
                row = tk.Frame(body_frame, bg=BG); row.pack(fill="x", padx=34, pady=2)
                tk.Label(row, text=placeholder, font=FONT_MONOS, fg=SUBTEXT, bg=BG).pack(side="left")
                return
            for item in items:
                row = tk.Frame(body_frame, bg=BG); row.pack(fill="x", padx=34, pady=1)
                tk.Label(row, text="• ", font=FONT_MONOS, fg=color, bg=BG).pack(side="left")
                tk.Label(row, text=item, font=FONT_MONOS, fg=color, bg=BG, anchor="w").pack(side="left")

        def _format_sql(raw: str) -> str:
            q = re.sub(r'^\s*EXEC\s+SQL\s*', '', raw, flags=re.IGNORECASE).strip()
            q = re.sub(r'\s*END-EXEC\s*$',   '', q,   flags=re.IGNORECASE).strip()
            q = re.sub(r'\s+', ' ', q).strip()
            indent = '    '

            def _split_list(s):
                return [x.strip() for x in re.split(r'\s*,\s*', s.strip()) if x.strip()]

            def _fmt_col_list(items):
                """Prima col senza virgola, le successive con , a inizio riga."""
                if not items: return ''
                return (f"{indent}  {items[0]}" +
                        ''.join(f"\n{indent}, {c}" for c in items[1:]))

            def _fmt_clause_rest(rest):
                """
                Spezza le clausole SQL su righe allineate:
                  FROM   tabella
                  INNER JOIN   tabella
                          ON   condizione
                         AND   condizione   (in JOIN-context)
                       WHERE   condizione
                         AND   condizione   (in WHERE-context)
                    ORDER BY   campo
                """
                tok_pat = re.compile(
                    r'\b(FROM|INNER\s+JOIN|LEFT(?:\s+OUTER)?\s+JOIN|RIGHT(?:\s+OUTER)?\s+JOIN'
                    r'|FULL(?:\s+OUTER)?\s+JOIN|JOIN|ON|WHERE|AND|OR'
                    r'|GROUP\s+BY|ORDER\s+BY|HAVING|UNION(?:\s+ALL)?'
                    r'|FETCH\s+FIRST|WITH\s+(?:UR|CS|RS|RR))\b',
                    re.IGNORECASE
                )
                parts = tok_pat.split(rest)
                tokens = []
                if parts[0].strip():
                    tokens.append(('', parts[0].strip()))
                i = 1
                while i < len(parts):
                    kw   = parts[i].strip() if i < len(parts) else ''
                    text = parts[i+1].strip() if i+1 < len(parts) else ''
                    tokens.append((kw, text))
                    i += 2
                lines = []
                in_join = False
                for kw, text in tokens:
                    if not kw:
                        lines.append('    ' + text)
                        continue
                    kw_n = re.sub(r'\s+', ' ', kw).upper()
                    if kw_n == 'FROM':
                        in_join = False
                        lines.append(f'    FROM  {text}'.rstrip())
                    elif re.match(r'(INNER\s+JOIN|LEFT(?:\s+OUTER)?\s+JOIN|RIGHT(?:\s+OUTER)?\s+JOIN|FULL(?:\s+OUTER)?\s+JOIN|JOIN)', kw, re.I):
                        in_join = True
                        lines.append(f'    {kw_n}  {text}'.rstrip())
                    elif kw_n == 'ON':
                        lines.append(f'            ON  {text}'.rstrip())
                    elif kw_n in ('AND', 'OR'):
                        if in_join:
                            lines.append(f'           {kw_n}  {text}'.rstrip())
                        else:
                            lines.append(f'         {kw_n}  {text}'.rstrip())
                    elif kw_n == 'WHERE':
                        in_join = False
                        lines.append(f'         WHERE  {text}'.rstrip())
                    elif kw_n == 'ORDER BY':
                        lines.append(f'      ORDER BY  {text}'.rstrip())
                    elif kw_n == 'GROUP BY':
                        lines.append(f'      GROUP BY  {text}'.rstrip())
                    elif kw_n == 'HAVING':
                        lines.append(f'        HAVING  {text}'.rstrip())
                    elif re.match(r'UNION', kw, re.I):
                        lines.append(f'         {kw_n}')
                        if text: lines.append(f'    {text}')
                    elif re.match(r'FETCH\s+FIRST', kw, re.I):
                        lines.append(f'      FETCH FIRST  {text}'.rstrip())
                    elif re.match(r'WITH\s+(UR|CS|RS|RR)', kw, re.I):
                        lines.append(f'          {kw_n}'.rstrip())
                    else:
                        lines.append(f'    {kw} {text}'.rstrip())
                return '\n'.join(lines)

            def _clean(parts):
                lines = []
                for part in parts:
                    for ln in part.splitlines():
                        ln = ln.rstrip()
                        if ln: lines.append(ln)
                return '\n'.join(lines)

            # ── DECLARE nomecursore CURSOR [WITH ...] FOR SELECT ... ──────────
            decl_m = re.match(
                r'^(DECLARE\s+)([\w][\w-]*)\s+(CURSOR\b)(.*?)\bFOR\s+(SELECT\s+)(.*?)(\bFROM\b.*)',
                q, re.IGNORECASE | re.DOTALL
            )
            if decl_m:
                kw_decl  = decl_m.group(1).rstrip()
                cur_name = decl_m.group(2)
                kw_curs  = decl_m.group(3)
                options  = decl_m.group(4).strip()   # es. WITH ROWSET POSITIONING
                kw_sel   = decl_m.group(5).rstrip()
                cols_str = decl_m.group(6).strip()
                rest     = decl_m.group(7)
                # Eventuale INTO prima di FROM (cursore con INTO nella SELECT — raro)
                into_m = re.match(r'^(.*?)\s+(INTO\s+)(.*?)\s+(FROM\b.*)', cols_str + ' ' + rest,
                                  re.IGNORECASE | re.DOTALL)
                if into_m:
                    cols  = _split_list(into_m.group(1))
                    hvars = _split_list(into_m.group(3))
                    rest2 = into_m.group(4)
                    parts = [
                        f"{kw_decl} {cur_name} {kw_curs}",
                        *(([f"    {options}"] if options else [])),
                        f"    FOR {kw_sel}",
                        _fmt_col_list(cols),
                        f"    INTO",
                        _fmt_col_list(hvars),
                        _fmt_clause_rest(rest2),
                    ]
                else:
                    # Senza INTO: SELECT col1, col2 ... FROM ...
                    # Stacca le colonne dal FROM
                    from_m = re.match(r'^(.*?)\s+(FROM\b.*)', cols_str, re.IGNORECASE | re.DOTALL)
                    if from_m:
                        cols = _split_list(from_m.group(1))
                        rest = from_m.group(2)
                    else:
                        cols = _split_list(cols_str)
                    parts = [
                        f"{kw_decl} {cur_name} {kw_curs}",
                        *(([f"    {options}"] if options else [])),
                        f"    FOR {kw_sel}",
                        _fmt_col_list(cols),
                        _fmt_clause_rest(rest),
                    ]
                return _clean(parts)

            # ── SELECT ... INTO ... FROM ──────────────────────────────────────
            sel_m = re.match(
                r'^(SELECT\s+)(.*?)\s+(INTO\s+)(.*?)\s+(FROM\b.*)',
                q, re.IGNORECASE | re.DOTALL
            )
            if sel_m:
                kw_sel   = sel_m.group(1).rstrip()
                cols_str = sel_m.group(2)
                kw_into  = sel_m.group(3).rstrip()
                hvars    = sel_m.group(4)
                rest     = sel_m.group(5)
                cols = _split_list(cols_str); hvs = _split_list(hvars)
                parts = [kw_sel, _fmt_col_list(cols),
                         f"    {kw_into}", _fmt_col_list(hvs),
                         _fmt_clause_rest(rest)]
                return _clean(parts)

            # ── FETCH ... [FOR :n ROWS] INTO :v1 , :v2 ... ───────────────────
            fetch_m = re.match(
                r'^(FETCH\b)(.*?)\bINTO\b\s*(.*)',
                q, re.IGNORECASE | re.DOTALL
            )
            if fetch_m:
                kw_fetch   = fetch_m.group(1)
                fetch_opts = fetch_m.group(2).strip()   # es. NEXT ROWSET FROM CURSOR FOR :n ROWS
                hvars_str  = fetch_m.group(3).strip()
                hvs = _split_list(hvars_str)
                # Spezza "FOR :n ROWS" su riga propria se presente
                for_m = re.match(r'^(.*?)\s+(FOR\s+\S+\s+ROWS?)\s*$', fetch_opts, re.IGNORECASE)
                if for_m:
                    before_for = for_m.group(1).strip()
                    for_clause = for_m.group(2).strip()
                    fetch_lines = []
                    if before_for:
                        fetch_lines.append(f"{kw_fetch} {before_for}")
                    else:
                        fetch_lines.append(kw_fetch)
                    fetch_lines.append(f"    {for_clause}")
                else:
                    fetch_lines = [f"{kw_fetch} {fetch_opts}" if fetch_opts else kw_fetch]
                parts = fetch_lines + [f"    INTO", _fmt_col_list(hvs)]
                return _clean(parts)

            # ── Fallback generico ─────────────────────────────────────────────
            breaks = [
                r'\bFROM\b', r'\bINNER\s+JOIN\b', r'\bLEFT(?:\s+OUTER)?\s+JOIN\b',
                r'\bRIGHT(?:\s+OUTER)?\s+JOIN\b', r'\bFULL(?:\s+OUTER)?\s+JOIN\b',
                r'\bJOIN\b', r'\bWHERE\b', r'\bAND\b', r'\bOR\b',
                r'\bGROUP\s+BY\b', r'\bORDER\s+BY\b', r'\bHAVING\b',
                r'\bUNION(?:\s+ALL)?\b', r'\bINSERT\s+INTO\b', r'\bVALUES\b',
                r'\bSET\b', r'\bDELETE\s+FROM\b',
                r'\bDECLARE\b', r'\bOPEN\b', r'\bFETCH\b', r'\bCLOSE\b',
            ]
            for pat in breaks:
                q = re.sub(r'(?<!\n)(' + pat + r')', r'\n    \1', q, flags=re.IGNORECASE)
            return _clean([q])

        SQL_KW_MAIN  = ("#89b4fa", r'\b(SELECT|FROM|WHERE|INSERT\s+INTO|UPDATE|DELETE\s+FROM'
                                    r'|VALUES|SET|DECLARE|OPEN|FETCH|CLOSE|FOR|UNION(?:\s+ALL)?'
                                    r'|INTERSECT|EXCEPT)\b')
        SQL_KW_JOIN  = ("#a6e3a1", r'\b(INNER\s+JOIN|LEFT(?:\s+OUTER)?\s+JOIN|RIGHT(?:\s+OUTER)?\s+JOIN'
                                    r'|FULL(?:\s+OUTER)?\s+JOIN|JOIN|ON|USING)\b')
        SQL_KW_LOGIC = ("#cba6f7", r'\b(AND|OR|NOT|IN|EXISTS|BETWEEN|LIKE|IS\s+NULL|IS\s+NOT\s+NULL'
                                    r'|CASE|WHEN|THEN|ELSE|END)\b')
        SQL_KW_AGG   = ("#f9e2af", r'\b(COUNT|SUM|AVG|MAX|MIN|COALESCE|NULLIF|CAST|SUBSTR|CHAR'
                                    r'|INTEGER|DECIMAL|DATE|TIME|TIMESTAMP|YEAR|MONTH|DAY)\b')
        SQL_KW_OTH   = ("#fab387", r'\b(GROUP\s+BY|ORDER\s+BY|HAVING|DISTINCT|ALL|AS|INTO'
                                    r'|WITH\s+UR|WITH\s+CS|WITH\s+RS|WITH\s+RR|OPTIMIZE\s+FOR'
                                    r'|FETCH\s+FIRST|ROWS?\s+ONLY)\b')
        SQL_COLON    = ("#f38ba8", r':[A-Z0-9\-]+')
        SQL_COMMA    = ("#6c7086", r',')

        def _sql_block(parent, queries):
            if not queries:
                row = tk.Frame(parent, bg=BG); row.pack(fill="x", padx=34, pady=2)
                tk.Label(row, text="Nessuna query SQL trovata.", font=FONT_MONOS, fg=SUBTEXT, bg=BG).pack(side="left")
                return
            for i, q in enumerate(queries, 1):
                formatted = _format_sql(q)
                n_lines   = formatted.count('\n') + 2
                hdr_q = tk.Frame(parent, bg="#0d0d1a", highlightthickness=1,
                                 highlightbackground="#2a2a4a")
                hdr_q.pack(fill="x", padx=34, pady=(10, 0))
                tk.Label(hdr_q, text=f"  — Query #{i} —", font=("Consolas", 9, "bold"),
                         fg="#74c7ec", bg="#0d0d1a", pady=4).pack(side="left")
                _fmt_ref = formatted
                copy_btn = tk.Label(hdr_q, text="⎘ copia", font=("Consolas", 8),
                                    fg="#585b70", bg="#0d0d1a",
                                    cursor="hand2", padx=8, pady=4)
                copy_btn.pack(side="right")
                def _copy(f=_fmt_ref, btn=copy_btn):
                    win.clipboard_clear(); win.clipboard_append(f)
                    btn.config(text="✓ copiato", fg=GREEN)
                    btn.after(1500, lambda b=btn: b.config(text="⎘ copia", fg="#585b70"))
                copy_btn.bind("<Button-1>", lambda e, f=_fmt_ref, btn=copy_btn: _copy(f, btn))
                copy_btn.bind("<Enter>",    lambda e, b=copy_btn: b.config(fg=WHITE))
                copy_btn.bind("<Leave>",    lambda e, b=copy_btn: b.config(fg="#585b70"))
                tf = tk.Frame(parent, bg="#060610", highlightthickness=1,
                              highlightbackground="#2a2a4a")
                tf.pack(fill="x", padx=34, pady=(0, 4))
                ql = tk.Text(tf, font=("Courier New", 11), fg="#cdd6f4", bg="#060610",
                             relief="flat", bd=8, height=min(n_lines, 30),
                             state="normal", wrap="none", cursor="arrow",
                             selectbackground=SEL_BG, exportselection=True)
                ql.pack(fill="x")
                ql.insert("1.0", formatted)
                for col, pat in [SQL_KW_MAIN, SQL_KW_JOIN, SQL_KW_LOGIC,
                                  SQL_KW_AGG, SQL_KW_OTH,
                                  ("#f38ba8", SQL_COLON[1]),
                                  ("#6c7086", SQL_COMMA[1])]:
                    tag = f"t{id(ql)}{col.replace('#','')}"
                    ql.tag_config(tag, foreground=col)
                    start = "1.0"
                    while True:
                        pos = ql.search(pat, start, stopindex="end", regexp=True, nocase=True)
                        if not pos: break
                        matched = ql.get(pos, f"{pos} lineend")
                        m = re.match(pat, matched, re.IGNORECASE)
                        if not m: break
                        end = f"{pos}+{len(m.group(0))}c"
                        ql.tag_add(tag, pos, end)
                        start = end
                ql.config(state="disabled")

        # ── COPY / DCLGEN ─────────────────────────────────────────────────────
        n_cd = len(info["copies"]) + len(info["dclgens"])
        _section_hdr(f"COPY / DCLGEN  ({n_cd})", ACCENT2)

        cd_body = tk.Frame(scroll_frame, bg=BG)
        cd_body.pack(fill="x", padx=0, pady=(4, 8))

        def _build_copy_dclgen_inline(parent):
            all_items = [(c, ACCENT2) for c in info["copies"]] + \
                        [(d, "#cba6f7") for d in info["dclgens"]]
            if not all_items:
                tk.Label(parent, text="Nessuna COPY o DCLGEN trovata.",
                         font=FONT_MONOS, fg=SUBTEXT, bg=BG).pack(padx=34, pady=4, anchor="w")
                return
            container = tk.Frame(parent, bg=BG)
            container.pack(fill="x", padx=28, pady=(4, 8))
            flow = tk.Frame(container, bg=BG)
            flow.pack(fill="x")
            pill_widgets = []
            for item, color in all_items:
                pill = tk.Frame(flow, bg=BG3, padx=7, pady=3, cursor="hand2")
                lbl = tk.Label(pill, text=item, font=FONT_MONOS, fg=color, bg=BG3, cursor="hand2")
                lbl.pack()
                # Tooltip "copiato"
                copied_lbl = tk.Label(pill, text="✓", font=FONT_SM, fg=GREEN, bg=BG3)
                def _copy_pill(e, txt=item, p=pill, cl=copied_lbl):
                    win.clipboard_clear(); win.clipboard_append(txt)
                    cl.place(relx=1.0, rely=0.0, anchor="ne", x=-2, y=2)
                    p.after(900, cl.place_forget)
                def _enter_pill(e, p=pill): p.config(bg=SEL_BG); [w.config(bg=SEL_BG) for w in p.winfo_children()]
                def _leave_pill(e, p=pill): p.config(bg=BG3); [w.config(bg=BG3) for w in p.winfo_children() if w != copied_lbl]
                for w in [pill, lbl]: w.bind("<Button-1>", _copy_pill)
                pill.bind("<Enter>", _enter_pill); pill.bind("<Leave>", _leave_pill)
                pill_widgets.append(pill)

            def _reflow(event=None):
                w = flow.winfo_width()
                if w < 10: return
                for p in pill_widgets: p.place_forget()
                x, y, row_h = 4, 4, 0
                for p in pill_widgets:
                    p.update_idletasks()
                    pw = p.winfo_reqwidth(); ph = p.winfo_reqheight()
                    if x + pw + 4 > w and x > 4:
                        x = 4; y += row_h + 6; row_h = 0
                    p.place(x=x, y=y); x += pw + 8; row_h = max(row_h, ph)
                flow.config(height=max(y + row_h + 8, 28))
                canvas.after(10, lambda: canvas.configure(scrollregion=canvas.bbox("all")))

            flow.bind("<Configure>", _reflow)
            flow.after(20, _reflow)

        _build_copy_dclgen_inline(cd_body)

        # ── QUERY SQL ──────────────────────────────────────────────────────────
        sql_col = "#57F2EC" if info["sql_count"] else SUBTEXT
        _section_hdr(f"QUERY SQL  ({info['sql_count']})", sql_col)

        sql_body = tk.Frame(scroll_frame, bg=BG)
        sql_body.pack(fill="x", padx=0, pady=(4, 12))
        _sql_block(sql_body, info["sql_queries"])

        canvas.update_idletasks()
        canvas.configure(scrollregion=canvas.bbox("all"))

    # ── GESTIONE TAB SORGENTI ────────────────────────────────
    def _make_source_tab(self, st_obj: SourceTab):
        _BOLD  = ("Consolas", 15, "bold") if sys.platform=="win32" else ("Menlo", 15, "bold")
        _META  = ("Consolas", 10)         if sys.platform=="win32" else ("Menlo", 10)
        SEP_COL = "#4a4a5e"
        FIND_TAG = "search_hi"

        f = tk.Frame(self.src_nb, bg=BG); st_obj.frame = f

        # ── Toolbar header 46px ──
        tb = tk.Frame(f, bg=BG2, height=46); tb.pack(fill="x"); tb.pack_propagate(False)
        _PY = (9, 9)

        dl_btn = tk.Button(tb, text="\u2b07", font=("Segoe UI", 14),
                           fg="#5a5a6a", bg=BG2,
                           activebackground=BG3, activeforeground=ACCENT,
                           relief="flat", bd=0, cursor="hand2", highlightthickness=0,
                           command=lambda s=st_obj: self._save_src(s))
        dl_btn.pack(side="right", padx=(2, 8), pady=_PY)
        dl_btn.bind("<Enter>", lambda e: dl_btn.config(fg=ACCENT))
        dl_btn.bind("<Leave>", lambda e: dl_btn.config(fg="#5a5a6a"))

        ul_enabled = st_obj.is_local
        ul_btn = tk.Button(tb, text="\u2b06", font=("Segoe UI", 14),
                           fg=GREEN if ul_enabled else "#3a3a4a", bg=BG2,
                           activebackground=BG3, activeforeground=GREEN,
                           relief="flat", bd=0,
                           cursor="hand2" if ul_enabled else "arrow",
                           highlightthickness=0,
                           state="normal" if ul_enabled else "disabled",
                           command=lambda s=st_obj: self._upload_to_pds(s))
        ul_btn.pack(side="right", padx=(2, 2), pady=_PY)
        if ul_enabled:
            ul_btn.bind("<Enter>", lambda e: ul_btn.config(fg=GREEN))
            ul_btn.bind("<Leave>", lambda e: ul_btn.config(fg="#5a5a6a"))
        st_obj._ul_btn = ul_btn

        _lock_enabled = st_obj.is_editable and not st_obj.is_local
        pill_bg     = "#1a1200" if _lock_enabled else "#111118"
        pill_border = AMBER     if _lock_enabled else "#2a2a3a"
        lock_pill = tk.Frame(tb, bg=pill_bg, highlightthickness=1, highlightbackground=pill_border)
        lock_icon_lbl = tk.Label(lock_pill, text="\U0001f512",
                                 font=("Segoe UI", 11),
                                 fg=AMBER if _lock_enabled else "#353545",
                                 bg=pill_bg, cursor="hand2" if _lock_enabled else "arrow")
        lock_icon_lbl.pack(side="left", padx=(7, 2), pady=3)
        lock_text_lbl = tk.Label(lock_pill, text="BLOCCATO",
                                 font=("Consolas", 8, "bold"),
                                 fg=AMBER if _lock_enabled else "#353545",
                                 bg=pill_bg, cursor="hand2" if _lock_enabled else "arrow")
        lock_text_lbl.pack(side="left", padx=(0, 8), pady=3)
        lock_pill.pack(side="right", padx=(4, 4), pady=_PY)

        st_obj._lock_btn  = lock_pill
        st_obj._lock_icon = lock_icon_lbl
        st_obj._lock_text = lock_text_lbl

        if _lock_enabled:
            def _enter_lock(e):
                lock_pill.config(highlightbackground=WHITE)
                lock_icon_lbl.config(fg=WHITE); lock_text_lbl.config(fg=WHITE)
            def _leave_lock(e):
                is_ed = st_obj.is_editing
                c = GREEN if is_ed else AMBER
                lock_pill.config(highlightbackground=c)
                lock_icon_lbl.config(fg=c); lock_text_lbl.config(fg=c)
            for w in (lock_pill, lock_icon_lbl, lock_text_lbl):
                w.bind("<Enter>", _enter_lock); w.bind("<Leave>", _leave_lock)
                w.bind("<Button-1>", lambda e, s=st_obj: self._toggle_lock(s))

        if self._is_source_lib(st_obj):
            _info_pill_bg     = "#001a1f"
            _info_pill_border = INFO_COL
            info_pill = tk.Frame(tb, bg=_info_pill_bg, highlightthickness=1,
                                 highlightbackground=_info_pill_border, cursor="hand2")
            info_icon_lbl = tk.Label(info_pill, text="ℹ",
                                     font=("Segoe UI", 11),
                                     fg=INFO_COL, bg=_info_pill_bg, cursor="hand2")
            info_icon_lbl.pack(side="left", padx=(7, 2), pady=3)
            info_text_lbl = tk.Label(info_pill, text="INFO",
                                     font=("Consolas", 8, "bold"),
                                     fg=INFO_COL, bg=_info_pill_bg, cursor="hand2")
            info_text_lbl.pack(side="left", padx=(0, 8), pady=3)
            info_pill.pack(side="right", padx=(4, 4), pady=_PY)
            def _info_enter(e, p=info_pill, i=info_icon_lbl, t=info_text_lbl):
                p.config(highlightbackground=WHITE); i.config(fg=WHITE); t.config(fg=WHITE)
            def _info_leave(e, p=info_pill, i=info_icon_lbl, t=info_text_lbl):
                p.config(highlightbackground=INFO_COL); i.config(fg=INFO_COL); t.config(fg=INFO_COL)
            for _w in (info_pill, info_icon_lbl, info_text_lbl):
                _w.bind("<Enter>", _info_enter); _w.bind("<Leave>", _info_leave)
                _w.bind("<Button-1>", lambda e, s=st_obj: self._show_info_popup(s))
            st_obj._info_btn = info_pill

        srch_frame = tk.Frame(tb, bg="#1a1a2a", highlightthickness=1,
                              highlightbackground="#3a3a4a", highlightcolor=ACCENT)
        srch_frame.pack(side="right", padx=(0, 6), pady=_PY)
        tk.Label(srch_frame, text=" \U0001f50d", font=("Segoe UI", 10), fg="#5a5a6a", bg="#1a1a2a").pack(side="left", padx=(6,2))
        srch_entry = tk.Entry(srch_frame, textvariable=self.v_find_global, font=("Consolas", 10),
                              fg="#9a9aaa", bg="#1a1a2a", insertbackground="#9a9aaa",
                              relief="flat", bd=0, width=28)
        srch_entry.pack(side="left", pady=5, padx=(0, 2))
        _PH = self._FIND_PLACEHOLDER
        if not self.v_find_global.get():
            srch_entry.insert(0, _PH); srch_entry.config(fg="#4a4a5a")
        def _on_focus_in(e, en=srch_entry):
            if en.get() == _PH: self.v_find_global.set(""); en.config(fg="#9a9aaa")
        def _on_focus_out(e, en=srch_entry):
            if not self.v_find_global.get():
                en.config(fg="#4a4a5a")
                en.after(1, lambda: en.insert(0, _PH) if not self.v_find_global.get() else None)
        srch_entry.bind("<FocusIn>",  _on_focus_in)
        srch_entry.bind("<FocusOut>", _on_focus_out)
        find_count = tk.Label(srch_frame, text="    ", font=("Consolas", 9),
                              fg="#5a5a6a", bg="#1a1a2a", width=4, anchor="w")
        find_count.pack(side="left", padx=(0, 5))
        self._find_count_labels.append(find_count)
        srch_frame.bind("<Button-1>", lambda e: srch_entry.focus_set())
        def _srch_enter(e): srch_frame.config(highlightbackground=ACCENT); srch_entry.config(fg="#cdd6f4")
        def _srch_leave(e): srch_frame.config(highlightbackground="#3a3a4a")
        for wg in (srch_frame, srch_entry):
            wg.bind("<Enter>", _srch_enter); wg.bind("<Leave>", _srch_leave)
        srch_entry.bind("<Escape>", lambda e: (self.v_find_global.set(""), st_obj.stxt.focus_set() if st_obj.stxt else None))
        srch_entry.bind("<F5>",     lambda e: (self._find_next(+1) if hasattr(self,"_find_next") else None, "break")[1])
        srch_entry.bind("<Return>", lambda e: (self._find_next(+1) if hasattr(self,"_find_next") else None, "break")[1])
        st_obj._srch_entry = srch_entry

        inner = tk.Frame(tb, bg=BG2)
        inner.place(relx=0, rely=0.5, anchor="w", x=10)
        tk.Label(inner, text="\U0001f4c4", font=("Segoe UI",13), fg=WHITE, bg=BG2).pack(side="left", padx=(4,6))
        tk.Label(inner, text=st_obj.member, font=_BOLD, fg="#d4d4d4", bg=BG2).pack(side="left")
        tk.Frame(inner, bg=SEP_COL, width=2, height=18).pack(side="left", padx=14)
        tk.Label(inner, text=f"{len(st_obj.txt.splitlines())} righe", font=_META, fg="#7f849c", bg=BG2).pack(side="left")
        tk.Frame(inner, bg=SEP_COL, width=2, height=18).pack(side="left", padx=14)
        tk.Label(inner, text="Creato:", font=_META, fg="#6c7086", bg=BG2).pack(side="left")
        tk.Label(inner, text=f"  {st_obj.meta.get('created','-')}", font=_META, fg="#cdd6f4", bg=BG2).pack(side="left")
        tk.Frame(inner, bg=SEP_COL, width=2, height=18).pack(side="left", padx=14)
        tk.Label(inner, text="Modifica:", font=_META, fg="#6c7086", bg=BG2).pack(side="left")
        lbl_changed = tk.Label(inner, text=f"  {st_obj.meta.get('changed','-')}", font=_META, fg="#cdd6f4", bg=BG2)
        lbl_changed.pack(side="left")
        tk.Frame(inner, bg=SEP_COL, width=2, height=18).pack(side="left", padx=14)
        tk.Label(inner, text="User:", font=_META, fg="#6c7086", bg=BG2).pack(side="left")
        lbl_user = tk.Label(inner, text=f"  {st_obj.meta.get('user','-')}", font=_META, fg="#cdd6f4", bg=BG2)
        lbl_user.pack(side="left")
        st_obj._lbl_changed = lbl_changed
        st_obj._lbl_user    = lbl_user

        tk.Frame(f, bg=SEP_COL, height=1).pack(fill="x")

        # ── Editor area ──
        src_container = tk.Frame(f, bg="black"); src_container.pack(fill="both", expand=True)
        w = tk.Frame(src_container, bg="black"); w.pack(fill="both", expand=True, padx=1, pady=1)
        st_obj.sb_src = DarkScrollbar(w, hide_when_full=True); st_obj.sb_src.pack(side="right", fill="y")

        ln_txt = tk.Text(w, font=FONT_MONO, fg="#4a5a7a", bg="#0d0d0d",
                         width=7, state="disabled", relief="flat",
                         bd=0, padx=4, pady=0,
                         highlightthickness=0, wrap="none", cursor="arrow",
                         selectbackground="#0d0d0d", selectforeground="#4a5a7a",
                         exportselection=False)
        ln_txt.pack(side="left", fill="y")
        tk.Frame(w, bg="#1e1e2e", width=1).pack(side="left", fill="y")
        st_obj._line_num = ln_txt

        _local_bg = "#060614" if st_obj.is_local else "black"
        _local_state = "normal" if st_obj.is_local else "disabled"
        st_obj.stxt = tk.Text(w, font=FONT_MONO, fg="#1EFF0B", bg=_local_bg,
                               insertbackground=WHITE, relief="flat", wrap="none",
                               yscrollcommand=lambda lo, hi, s=st_obj: (s.sb_src.set(lo, hi), self._sync_line_nums(s)),
                               state=_local_state,
                               bd=0, padx=10, pady=0,
                               selectbackground=SEL_BG)
        st_obj.stxt.pack(side="left", fill="both", expand=True)
        st_obj.sb_src.configure(command=lambda *a, s=st_obj: (s.stxt.yview(*a), self._sync_line_nums(s)))

        for tag, col in [("kw_red","#FF1E07"),("kw_blue","#0024FF"),("kw_cics","#0055CC"),
                          ("comment","#57F2EC"),("pre_id","#0024FF"),
                          ("number","#fab387"),("string","#ffffff"),("dot","#f9e2af"),
                          ("col17","#f9e2af"),("eject","#003080")]:
            st_obj.stxt.tag_config(tag, foreground=col)
        st_obj.stxt.tag_raise("kw_blue"); st_obj.stxt.tag_raise("kw_cics")
        st_obj.stxt.tag_config(FIND_TAG, background="#f9e2af", foreground="black")
        st_obj.stxt.tag_config("editing_bg", background="#0a0a1a")

        # ── CTRL+CLICK per aprire COPY / DCLGEN ──────────────
        def _on_motion_check_copy(e, s=st_obj):
            try:
                idx = s.stxt.index(f"@{e.x},{e.y}")
                word, _, _ = self._get_cobol_word_at(s.stxt, idx)
                if word:
                    result = self._classify_copy_word(s.stxt, word, idx)
                    if result:
                        s.stxt.config(cursor="hand2")
                        return
                s.stxt.config(cursor="xterm")
            except Exception:
                pass

        st_obj.stxt.bind("<Control-Button-1>",
                         lambda e, s=st_obj: self._on_ctrl_click(e, s))
        st_obj.stxt.bind("<Motion>", _on_motion_check_copy)

        return f

    def _nb_select(self, idx):
        self._nb_current = idx
        for i, (_, f) in enumerate(self._nb_pages):
            if i == idx: f.place(relx=0, rely=0, relwidth=1, relheight=1); f.lift()
            else: f.place_forget()
        self.after(0, self._draw_tabs)
        self.after(10, lambda: self._search_all() if hasattr(self, '_search_all') else None)

    def _nb_add(self, frame):
        self._nb_pages.append((None, frame))
        frame.place(relx=0, rely=0, relwidth=1, relheight=1)

    def _nb_forget(self, idx):
        if 0 <= idx < len(self._nb_pages):
            _, f = self._nb_pages.pop(idx)
            f.place_forget(); f.destroy()
        self._nb_current = max(0, min(self._nb_current, len(self._nb_pages)-1))
        if self._nb_pages: self._nb_select(self._nb_current)

    def _close_source_tab(self, st_obj: SourceTab):
        idx = self.open_sources.index(st_obj)
        self.open_sources.remove(st_obj)
        if hasattr(st_obj, '_find_count_lbl'):
            try: self._find_count_labels.remove(st_obj._find_count_lbl)
            except ValueError: pass
        self._nb_forget(idx)
        self._update_open_badge(); self._pop_lb()
        self.log(f"Chiuso sorgente {st_obj.member}.", "WARN")
        if not self.open_sources:
            self._placeholder_frame = tk.Frame(self.src_nb, bg=BG)
            self._nb_pages.append((None, self._placeholder_frame))
            self._show_placeholder_content()
            self._nb_select(0)
        self._draw_tabs()

    def _get_active_source(self):
        idx = self._nb_current
        if idx < len(self.open_sources): return self.open_sources[idx]
        return None

    def _on_src_tab_changed(self, _=None):
        st_obj = self._get_active_source()
        if st_obj: self.cur_member = st_obj.member
        self._draw_tabs()

    # ── TAB BAR CUSTOM ──────────────────────────────────────
    _X_SEL   = "#BBBBBB"
    _X_IDLE  = "#808080"

    def _draw_tabs(self):
        TH = 38; PAD_L = 20; PAD_R = 42; MIN_W = 160
        c = self._tabbar; c.delete("all")
        if not self.open_sources:
            c.create_rectangle(0, 0, 200, TH, fill=BG3, outline="")
            c.create_text(100, TH//2, text="— nessun sorgente —", fill=SUBTEXT,
                          font=self._tab_font_tk, anchor="center")
            return
        x = 0; cur = self._nb_current
        for i, st_obj in enumerate(self.open_sources):
            short = (st_obj.member[:10] + "\u2026") if len(st_obj.member) > 12 else st_obj.member
            tmp = tk.Label(self, text=short, font=self._tab_font_tk)
            text_w = tmp.winfo_reqwidth(); tmp.destroy()
            tw_px = max(text_w + PAD_L + PAD_R + 8, MIN_W)
            is_sel = (i == cur)
            bg_col = BG        if is_sel else BG2
            fg_col = WHITE     if is_sel else SUBTEXT
            c.create_rectangle(x, 0, x + tw_px, TH, fill=bg_col, outline="")
            if not is_sel:
                c.create_line(x + tw_px - 1, 6, x + tw_px - 1, TH - 6, fill=SEL_BG, width=1)
            if is_sel:
                c.create_rectangle(x, TH - 2, x + tw_px, TH, fill=ACCENT, outline="")
            c.create_text(x + PAD_L, TH // 2, text=short, fill=fg_col,
                          font=self._tab_font_tk, anchor="w", tags=(f"tab_{i}", f"text_{i}"))
            xbtn_cx  = x + tw_px - 14; xbtn_cy  = TH // 2; xbtn_hit = x + tw_px - 26
            r = 8; x_col = self._X_SEL if is_sel else self._X_IDLE
            c.create_oval(xbtn_cx - r, xbtn_cy - r, xbtn_cx + r, xbtn_cy + r,
                          fill="", outline="", tags=f"xcircle_{i}")
            c.create_text(xbtn_cx, xbtn_cy, text="\u00d7", fill=x_col,
                          font=("Segoe UI", 13, "bold"), anchor="center", tags=f"x_{i}")
            st_obj._tab_x = x; st_obj._tab_w = tw_px; st_obj._xbtn_x = xbtn_hit
            st_obj._xbtn_cx = xbtn_cx; st_obj._xbtn_cy = xbtn_cy
            x += tw_px
        c.configure(scrollregion=(0, 0, x, TH))

    def _on_tabbar_click(self, event):
        for i, st_obj in enumerate(self.open_sources):
            x0 = st_obj._tab_x; x1 = x0 + st_obj._tab_w
            if x0 <= event.x < x1:
                if event.x >= st_obj._xbtn_x: self._close_source_tab(st_obj)
                else:
                    self._nb_select(i)
                    st_obj2 = self._get_active_source()
                    if st_obj2: self.cur_member = st_obj2.member
                    self._draw_tabs()
                return

    def _x_color(self, i):
        return self._X_SEL if i == self._nb_current else self._X_IDLE

    def _reset_x_colors(self):
        c = self._tabbar; c.configure(cursor="")
        for i in range(len(self.open_sources)):
            c.itemconfig(f"x_{i}",       fill=self._x_color(i))
            c.itemconfig(f"xcircle_{i}", fill="")

    def _on_tabbar_motion(self, event):
        c = self._tabbar
        for i, st_obj in enumerate(self.open_sources):
            if st_obj._tab_x <= event.x < st_obj._tab_x + st_obj._tab_w:
                if event.x >= st_obj._xbtn_x:
                    c.configure(cursor="hand2")
                    c.itemconfig(f"x_{i}", fill="#ff6b6b"); c.itemconfig(f"xcircle_{i}", fill="#45475a")
                else:
                    c.configure(cursor="")
                    c.itemconfig(f"x_{i}", fill=self._x_color(i)); c.itemconfig(f"xcircle_{i}", fill="")
                return
        self._reset_x_colors()

    def _on_tabbar_leave(self, event=None): self._reset_x_colors()
    def _refresh_tab_label(self, st_obj=None): self._draw_tabs()

    def _update_open_badge(self):
        n = len(self.open_sources)
        if n == 0: self.open_badge.config(text="")
        else:
            col = RED if n >= MAX_OPEN_SOURCES else SUBTEXT
            self.open_badge.config(text=f"{n}/{MAX_OPEN_SOURCES} aperti", fg=col)

    # ── SYNTAX HIGHLIGHT ────────────────────────────────────
    def _highlight(self, st_obj: SourceTab):
        stxt = st_obj.stxt; stxt.config(state="normal")
        for tag in ["kw_red","kw_blue","kw_cics","comment","number","string","dot","pre_id","col17","eject"]:
            stxt.tag_remove(tag,"1.0","end")
        content = stxt.get("1.0","end"); lines = content.split("\n")
        kw_red=[
            "PERFORM","MOVE","IF","ELSE","END-IF","CALL","GOBACK","STOP RUN",
            "EVALUATE","WHEN","END-EVALUATE","READ","WRITE","OPEN","CLOSE",
            "REWRITE","DELETE","RETURN","THRU","UNTIL","VARYING","COMPUTE",
            "ADD","SUBTRACT","MULTIPLY","DIVIDE","INITIALIZE","ACCEPT",
            "DISPLAY","CONTINUE","EXIT","SET","SORT","MERGE","SEARCH","GO TO",
            "NEXT SENTENCE","ALTER","NOT","AND","OR","THEN","AT",
            "END-PERFORM","EQUAL","TO","IS","FILLER",
            "ZERO","ZEROS","ZEROES","SPACES","SPACE",
            "HIGH-VALUE","HIGH-VALUES","LOW-VALUE","LOW-VALUES","QUOTE","ALL",
            "IDENTIFICATION","ENVIRONMENT","DIVISION",
            "DATA","PROCEDURE","SECTION",
            "WORKING-STORAGE","FILE",
            "LINKAGE","LOCAL-STORAGE",
            "INPUT-OUTPUT","CONFIGURATION",
            "FILE-CONTROL","PROGRAM-ID","AUTHOR",
            "DATE-WRITTEN","INSTALLATION","DATE-COMPILED",
            "SPECIAL-NAMES","OBJECT-COMPUTER","SOURCE-COMPUTER","DECIMAL-POINT",
            "PICTURE","PIC","COMP-3","COMP-4","COMP","COMP-5",
            "VALUE","OCCURS","REDEFINES","INDEXED BY","DEPENDING ON",
            "BINARY","PACKED-DECIMAL","JUSTIFIED","JUST",
            "SELECT","ASSIGN","ORGANIZATION","ACCESS MODE",
            "RECORD KEY","FILE STATUS","LABEL","RECORD",
            "BLOCK CONTAINS","RECORDING MODE","FD","SD","REPLACING",
            "CLASS","USAGE","NATIONAL","POINTER","SYNC","FROM","BY",
            "FUNCTION","NATIONAL-OF","DISPLAY-OF","ADDRESS","OF","NULL",
            "END","END-SEARCH","COMMA","INDEXED","SEQUENTIAL","RANDOM",
            "FILE","STATUS","RECORD","KEY","ACCESS","MODE","LABEL","RECORD",
            "STANDARD","END-READ","LENGTH","OTHER","ANY","ALSO","TRUE",
            "DYNAMIC","RECORDS","ARE","WHEN-COMPILED","DATE","TIME","INPUT",
            "OUTPUT","USING","INVALID","OMITTED","NUMERIC","VALUES",
        ]
        def tag_kw(ln,area,off,kwlist,tag):
            for kw in kwlist:
                pat=r'(?<![A-Z0-9\-])'+re.escape(kw)+r'(?![A-Z0-9\-])'
                for m in re.finditer(pat,area,re.IGNORECASE):
                    stxt.tag_add(tag,f"{ln}.{m.start()+off}",f"{ln}.{m.end()+off}")

        stxt.tag_config("kw_red",  foreground="#FF1E07")
        stxt.tag_config("kw_blue", foreground="#0024FF")
        stxt.tag_config("kw_cics", foreground="#0024FF")
        stxt.tag_config("comment", foreground="#57F2EC")
        stxt.tag_config("pre_id",  foreground="#0024FF")
        stxt.tag_config("number",  foreground="#fab387")
        stxt.tag_config("string",  foreground="#ffffff")
        stxt.tag_config("dot",     foreground="#FFE000")
        stxt.tag_config("col17",   foreground="#FFE000")
        stxt.tag_config("eject",   foreground="#0024FF")
        stxt.tag_raise("kw_blue"); stxt.tag_raise("kw_cics")

        id_div_line = None
        for idx, line in enumerate(lines):
            c7 = line[6:7] if len(line) > 6 else ""
            if c7 in ("*","/"): continue
            if re.search(r'IDENTIFICATION\s+DIVISION', line, re.IGNORECASE):
                id_div_line = idx; break
        found_id_div = id_div_line is not None

        in_exec_sql  = False
        in_exec_cics = False
        in_string    = False

        for idx, line in enumerate(lines):
            ln  = idx + 1
            raw = line

            if len(raw) >= 1:
                stxt.tag_add("col17", f"{ln}.0", f"{ln}.{min(6, len(raw))}")

            if found_id_div and idx < id_div_line:
                col7 = raw[6:7] if len(raw) > 6 else ""
                if col7 in ("*", "/"):
                    stxt.tag_add("comment", f"{ln}.0", f"{ln}.end")
                else:
                    stxt.tag_add("pre_id", f"{ln}.0", f"{ln}.end")
                continue

            col7 = raw[6:7] if len(raw) > 6 else ""

            if col7 in ("*", "/"):
                in_string = False
                stxt.tag_add("comment", f"{ln}.0", f"{ln}.end")
                continue

            if len(raw) > 72:
                stxt.tag_add("number", f"{ln}.72", f"{ln}.end")

            is_continuation = (col7 == '-')
            if is_continuation:
                area = raw[6:72] if len(raw) > 6 else raw
                off  = 6
                if in_string:
                    reopen = area.find("'")
                    if reopen != -1:
                        search_from = reopen + 1
                        end_q = area.find("'", search_from)
                        if end_q == -1:
                            stxt.tag_add("string", f"{ln}.{off+reopen}", f"{ln}.{off+len(area)}")
                        else:
                            stxt.tag_add("string", f"{ln}.{off+reopen}", f"{ln}.{off+end_q+1}")
                            in_string = False
                    else:
                        stxt.tag_add("string", f"{ln}.{off}", f"{ln}.{off+len(area)}")
                if in_string:
                    continue
                up = area.upper()
                for m in re.finditer(r'\.', area):
                    s = m.start() + off; stxt.tag_add("dot", f"{ln}.{s}", f"{ln}.{s+1}")
                tag_kw(ln, area, off, kw_red, "kw_red")
                continue

            area = raw[6:72] if len(raw) > 6 else raw
            off  = 6
            up   = area.upper()

            if in_exec_sql:
                em = re.search(r'END-EXEC', up)
                if em: stxt.tag_add("kw_blue", f"{ln}.{off}", f"{ln}.{em.end()+off}"); in_exec_sql = False
                else:  stxt.tag_add("kw_blue", f"{ln}.{off}", f"{ln}.{off+len(area)}")
                continue

            if in_exec_cics:
                em = re.search(r'END-EXEC', up)
                if em: stxt.tag_add("kw_cics", f"{ln}.{off}", f"{ln}.{em.end()+off}"); in_exec_cics = False
                else:  stxt.tag_add("kw_cics", f"{ln}.{off}", f"{ln}.{off+len(area)}")
                continue

            if re.match(r'\s*EJECT\b', area, re.IGNORECASE):
                stxt.tag_add("eject", f"{ln}.{off}", f"{ln}.{off+len(area)}")
                continue

            xm = re.search(r'EXEC\s+SQL', up)
            if xm:
                sc = xm.start() + off; em = re.search(r'END-EXEC', up)
                if em: stxt.tag_add("kw_blue", f"{ln}.{sc}", f"{ln}.{em.end()+off}")
                else:  stxt.tag_add("kw_blue", f"{ln}.{sc}", f"{ln}.{off+len(area)}"); in_exec_sql = True
                continue

            cm = re.search(r'EXEC\s+CICS', up)
            if cm:
                sc = cm.start() + off; em = re.search(r'END-EXEC', up)
                if em: stxt.tag_add("kw_cics", f"{ln}.{sc}", f"{ln}.{em.end()+off}")
                else:  stxt.tag_add("kw_cics", f"{ln}.{sc}", f"{ln}.{off+len(area)}"); in_exec_cics = True
                continue

            pos = 0
            if in_string:
                end_q = area.find("'", pos)
                if end_q == -1:
                    stxt.tag_add("string", f"{ln}.{off}", f"{ln}.{off+len(area)}")
                    continue
                else:
                    stxt.tag_add("string", f"{ln}.{off}", f"{ln}.{off+end_q+1}")
                    in_string = False
                    pos = end_q + 1

            while pos < len(area):
                start_q = area.find("'", pos)
                if start_q == -1: break
                if start_q > 0 and area[start_q-1] not in (' ', '=', '(', '\t'):
                    pos = start_q + 1
                    continue
                end_q = area.find("'", start_q + 1)
                if end_q == -1:
                    rest = area[start_q+1:].rstrip()
                    if rest.endswith('.') and "'" not in rest[:-1]:
                        stxt.tag_add("string", f"{ln}.{off+start_q}", f"{ln}.{off+len(area.rstrip())}")
                        in_string = False
                    else:
                        stxt.tag_add("string", f"{ln}.{off+start_q}", f"{ln}.{off+len(area)}")
                        in_string = True
                    break
                else:
                    stxt.tag_add("string", f"{ln}.{off+start_q}", f"{ln}.{off+end_q+1}")
                    pos = end_q + 1

            for m in re.finditer(r'\.', area):
                s = m.start() + off; stxt.tag_add("dot", f"{ln}.{s}", f"{ln}.{s+1}")

            tag_kw(ln, area, off, kw_red, "kw_red")
            for m in re.finditer(r'\bCOPY\s+\S+', area, re.IGNORECASE):
                stxt.tag_add("kw_blue", f"{ln}.{m.start()+off}", f"{ln}.{m.end()+off}")

        stxt.config(state="disabled" if (not st_obj.is_local and not st_obj.is_editing) else "normal")

    # ── STATO UI ─────────────────────────────────────────────
    def _apply_state(self, connected):
        def en_btn(b, bg): b.config(state="normal", bg=bg, fg=b._orig_fg, cursor="hand2"); b._orig_bg=bg
        def dis_btn(b):    b.config(state="disabled", bg=DIS_BG, fg=DIS_FG, cursor="arrow")
        def en_ent(e, show=None):
            kw=dict(state="normal",bg=BG3,fg=WHITE,insertbackground=WHITE)
            if show is not None: kw["show"]=show
            e.config(**kw)
        def dis_ent(e): e.config(state="disabled",disabledbackground=DIS_BG,disabledforeground=DIS_FG)
        if connected:
            dis_btn(self.btn_conn); en_btn(self.btn_disc, RED)
            for e in (self.ent_host,self.ent_port,self.ent_user,self.ent_pass): dis_ent(e)
            en_ent(self.ent_pds); en_ent(self.ent_srch)
            en_btn(self.btn_libs,AMBER); en_btn(self.btn_list,ACCENT)
            en_btn(self.btn_open_local, "#45475a")
            self.cdot.config(fg=GREEN); self.clbl.config(text="Connesso",fg=GREEN)
            self._status_pill.config(highlightbackground=GREEN)
        else:
            en_btn(self.btn_conn,GREEN); dis_btn(self.btn_disc)
            en_ent(self.ent_host); en_ent(self.ent_port); en_ent(self.ent_user)
            en_ent(self.ent_pass,show="*")
            dis_ent(self.ent_pds); dis_ent(self.ent_srch)
            dis_btn(self.btn_libs); dis_btn(self.btn_list)
            dis_btn(self.btn_open_local)
            self.sb_lb._do_hide()
            self.cdot.config(fg=RED); self.clbl.config(text="Disconnesso",fg=SUBTEXT)
            self._status_pill.config(highlightbackground=SEL_BG)

    # ── LOG ──────────────────────────────────────────────────
    def log(self, msg, lv="INFO"):
        cl={"INFO":SUBTEXT,"OK":GREEN,"ERR":RED,"WARN":AMBER}
        ts=datetime.now().strftime("%H:%M:%S"); line=f"[{ts}] [{lv}] {msg}\n"
        self.ltxt.config(state="normal"); self.ltxt.insert("end",line)
        self.ltxt.tag_add(lv,f"end - {len(line)+1}c","end - 1c")
        self.ltxt.tag_config(lv,foreground=cl.get(lv,SUBTEXT))
        self.ltxt.see("end"); self.ltxt.config(state="disabled")

    def _set_txt(self, w, txt):
        w.config(state="normal"); w.delete("1.0","end"); w.insert("1.0",txt); w.config(state="disabled")

    def _clear_log(self):
        self.ltxt.config(state="normal"); self.ltxt.delete("1.0","end"); self.ltxt.config(state="disabled")

    def _is_session_error(self, exc):
        msg = str(exc).lower()
        session_keywords = [
            "eof", "connection reset", "broken pipe", "timed out", "timeout",
            "421", "425", "426", "not connected", "session", "reconnect", "closed",
            "no data", "forced close", "connection refused", "network", "socket",
            "10054", "10053", "10061",
        ]
        if not msg.strip(): return True
        return any(k in msg for k in session_keywords)

    def _handle_ftp_error(self, exc, context=""):
        if self._is_session_error(exc):
            self.log(f"Sessione FTP scaduta{' durante ' + context if context else ''}.", "WARN")
            self._disconnect()
            self.after(0, self._show_session_expired_popup)
        else:
            msg = self._traduci_errore_ftp(exc)
            self.log(f"Errore FTP{' in ' + context if context else ''}: {exc}", "ERR")
            self.after(0, lambda m=msg: self._centered_msgbox("error", "Errore FTP", m))

    def _show_session_expired_popup(self):
        W, H = 420, 215
        sw = self.winfo_screenwidth(); sh = self.winfo_screenheight()
        win = tk.Toplevel(self); win.title("Sessione scaduta"); win.configure(bg=BG2)
        win.geometry(f"{W}x{H}+{(sw-W)//2}+{(sh-H)//2}")
        win.resizable(False, False); win.grab_set(); win.transient(self); win.lift(); win.focus_force()
        tk.Frame(win, bg=AMBER, height=3).pack(fill="x", side="top")
        body = tk.Frame(win, bg=BG2); body.pack(fill="both", expand=True, padx=24, pady=16)
        top_row = tk.Frame(body, bg=BG2); top_row.pack(fill="x", pady=(0, 8))
        tk.Label(top_row, text="\u26a0", font=("Segoe UI", 22), fg=AMBER, bg=BG2).pack(side="left", padx=(0, 12))
        title_col = tk.Frame(top_row, bg=BG2); title_col.pack(side="left")
        tk.Label(title_col, text="Sessione FTP scaduta", font=("Segoe UI", 12, "bold"), fg=WHITE, bg=BG2).pack(anchor="w")
        tk.Label(title_col, text="La connessione al mainframe e' stata interrotta.",
                 font=("Segoe UI", 9), fg=SUBTEXT, bg=BG2).pack(anchor="w")
        tk.Label(body, text="Tutti i campi e i sorgenti aperti sono stati ripuliti.\nInserisci le credenziali e premi Connetti per riprendere.",
                 font=("Segoe UI", 9), fg="#a6adc8", bg=BG2, justify="left").pack(anchor="w", pady=(0, 14))
        tk.Frame(body, bg=SEL_BG, height=1).pack(fill="x", pady=(0, 10))
        btn_row = tk.Frame(body, bg=BG2); btn_row.pack(fill="x")
        def _ok():
            win.destroy()
            try: self.ent_host.focus_set()
            except Exception: pass
        self._btn(btn_row, "OK \u2014 Torna al login", _ok, AMBER, BG).pack(side="right")

    def _on_lb_scroll(self, lo, hi):
        if not self.ftp or not self.members: self.sb_lb.hide(); return
        self.sb_lb.set(lo, hi)

    def _pop_lb(self):
        try: scroll_pos = self.lb.yview()[0]
        except Exception: scroll_pos = 0.0
        self.lb.delete(0,"end")
        q  = self.v_srch.get().upper()
        fl = [m for m in self.members if q in m["name"]] if q else self.members
        open_names = {s.member for s in self.open_sources}
        for m in fl:
            dn = f"  {m['name']}"
            if m['name'] in open_names: dn += "  \u25cf"
            self.lb.insert("end", dn)
        self.mcnt.config(text=f"{len(fl)} / {len(self.members)} membri")
        if fl:
            self.sb_lb._do_show()
            if not q and scroll_pos > 0.0:
                self.lb.yview_moveto(scroll_pos)
        else:
            self.sb_lb._do_hide()

    def _filter(self, *_): self._pop_lb()

    def _on_sel(self, _=None):
        sel=self.lb.curselection()
        if sel: self.cur_member=self.lb.get(sel[0]).strip().replace("  \u25cf","")

    def _get_sel(self):
        sel=self.lb.curselection()
        if not sel: self._centered_msgbox("warn","Attenzione","Seleziona un membro dalla lista!"); return None
        return self.lb.get(sel[0]).strip().replace("  \u25cf","")

    def _traduci_errore_ftp(self, exc):
        msg = str(exc).lower()
        if any(k in msg for k in ["530", "login", "password", "user", "invalid user", "auth"]):
            return "Credenziali non valide.\n\nVerifica UserID e Password e riprova."
        if any(k in msg for k in ["timed out", "timeout", "etimedout"]):
            return "Connessione scaduta.\n\nL'host non risponde."
        if any(k in msg for k in ["nodename", "name or service", "getaddrinfo", "no such host", "11001", "11004"]):
            return f"Host non trovato: '{self.v_host.get()}'."
        if any(k in msg for k in ["connection refused", "10061", "111"]):
            return f"Connessione rifiutata sulla porta {self.v_port.get()}."
        if any(k in msg for k in ["network unreachable", "no route", "10051"]):
            return "Rete non raggiungibile."
        if any(k in msg for k in ["invalid literal", "port"]):
            return f"Porta non valida: '{self.v_port.get()}'."
        if any(k in msg for k in ["550", "not found", "no such", "ims", "dsn"]):
            return f"Libreria PDS non trovata:\n{self.v_pds.get()}"
        if any(k in msg for k in ["421", "eof", "reset", "broken pipe", "closed"]):
            return "Sessione FTP chiusa dal mainframe."
        return f"Errore FTP:\n{exc}"

    def _valida_campi_connessione(self):
        if not self.v_host.get().strip():
            self._centered_msgbox("warn", "Campo mancante", "Inserisci l'indirizzo Host del mainframe.")
            self.ent_host.focus_set(); return False
        porta = self.v_port.get().strip()
        if not porta:
            self._centered_msgbox("warn", "Campo mancante", "Inserisci il numero di porta (es. 21).")
            self.ent_port.focus_set(); return False
        if not porta.isdigit() or not (1 <= int(porta) <= 65535):
            self._centered_msgbox("warn", "Porta non valida", f"'{porta}' non e' una porta valida.")
            self.ent_port.focus_set(); return False
        if not self.v_user.get().strip():
            self._centered_msgbox("warn", "Campo mancante", "Inserisci UserID.")
            self.ent_user.focus_set(); return False
        if not self.v_pass.get().strip():
            self._centered_msgbox("warn", "Campo mancante", "Inserisci Password.")
            self.ent_pass.focus_set(); return False
        return True

    def _valida_libreria(self):
        if not self.v_pds.get().strip():
            self._centered_msgbox("warn", "Campo mancante", "Inserisci il nome della Libreria PDS.")
            self.ent_pds.focus_set(); return False
        return True

    def _connect(self):
        if not self._valida_campi_connessione(): return
        def do():
            try:
                self.log(f"Connessione a {self.v_host.get()}:{self.v_port.get()} ...")
                self.ftp=do_ftp_connect(self.v_host.get(),self.v_port.get(),self.v_user.get(),self.v_pass.get())
                self.log("Connesso!","OK")
                default_lib = "BLIB00.SOURCE.COBOL"
                if default_lib not in self.libraries:
                    self.libraries.insert(0, default_lib)
                    save_libraries(self.libraries)
                self.after(0, lambda: self.v_pds.set(default_lib))
                self.after(0,lambda: self._apply_state(True))
            except Exception as e:
                msg = self._traduci_errore_ftp(e)
                self.log(f"Errore connessione: {e}","ERR")
                self.after(0,lambda m=msg: self._centered_msgbox("error","Errore di connessione", m))
        threading.Thread(target=do,daemon=True).start()

    def _disconnect(self):
        try:
            if self.ftp: self.ftp.quit()
        except Exception as e:
            self.log(f"Nota disconnessione: {e}","WARN")
        finally:
            self.ftp=None
            self.v_pds.set(""); self.v_srch.set("")
            self.v_user.set(""); self.v_pass.set("")
            self.members=[]; self.lb.delete(0,"end"); self.cur_member=""
            for _, f in self._nb_pages:
                f.place_forget()
                if f is not getattr(self, '_placeholder_frame', None): f.destroy()
            self._nb_pages.clear()
            self.open_sources = []
            self._placeholder_frame = tk.Frame(self.src_nb, bg=BG)
            self._nb_pages.append((None, self._placeholder_frame))
            self._show_placeholder_content()
            self._nb_current = 0
            self._placeholder_frame.place(relx=0, rely=0, relwidth=1, relheight=1)
            self._draw_tabs()
            self.mcnt.config(text="— membri")
            self._update_open_badge()
            self._apply_state(False)
            self.log("Disconnesso.","WARN")

    def _list_members(self):
        if not self.ftp: self._centered_msgbox("warn","Attenzione","Prima connettiti al mainframe!"); return
        if not self._valida_libreria(): return
        def do():
            try:
                pds=self.v_pds.get().strip().upper(); self.log(f"Lista {pds} ...")
                self.members=do_list(self.ftp,pds,self.v_user.get())
                self.after(0,self._pop_lb); self.log(f"{len(self.members)} membri trovati.","OK")
            except ftplib.error_perm as e:
                msg = str(e)
                if "550" in msg or not msg.strip():
                    pds = self.v_pds.get().strip().upper()
                    self.log(f"Libreria PDS non trovata: {pds}", "ERR")
                    errmsg = "Libreria PDS non trovata o non accessibile:\n\n" + pds
                    self.after(0, lambda m=errmsg: self._centered_msgbox("error", "Libreria non trovata", m))
                else:
                    self.after(0, lambda err=e: self._handle_ftp_error(err, "carica lista"))
            except Exception as e:
                self.after(0, lambda err=e: self._handle_ftp_error(err, "carica lista"))
        threading.Thread(target=do,daemon=True).start()

    def _download(self, event=None):
        member = self._get_sel()
        if not member: return
        for i, st_obj in enumerate(self.open_sources):
            if st_obj.member == member:
                self._nb_select(i); self.cur_member = member; return
        if len(self.open_sources) >= MAX_OPEN_SOURCES:
            self._centered_msgbox("error","Limite sorgenti raggiunto",
                f"Hai gia' {MAX_OPEN_SOURCES} sorgenti aperti.")
            return
        def do():
            try:
                self.log(f"Scaricamento {member}...")
                txt  = do_download(self.ftp, self.v_pds.get(), member)
                meta = next((m['meta'] for m in self.members if m['name']==member), {})
                self.after(0, lambda: self._on_download_success(member, txt, meta))
            except Exception as e:
                self.after(0, lambda err=e: self._handle_ftp_error(err, f"download {member}"))
        threading.Thread(target=do, daemon=True).start()

    def _on_download_success(self, member, txt, meta):
        st_obj = SourceTab(member, txt, meta)
        uid = self.v_user.get().strip().upper()
        pds = self.v_pds.get().strip().upper()
        st_obj.is_editable = bool(uid and pds.startswith(uid + "."))
        st_obj.source_lib  = pds
        self.open_sources.append(st_obj)
        frame = self._make_source_tab(st_obj)
        if len(self.open_sources) == 1:
            if self._nb_pages:
                _, pf = self._nb_pages[0]
                pf.place_forget(); self._nb_pages.clear()
        self._nb_add(frame)
        self._nb_select(len(self.open_sources) - 1)
        self._draw_tabs()
        st_obj.stxt.config(state="normal")
        st_obj.stxt.delete("1.0","end")
        st_obj.stxt.insert("1.0", txt)
        if not st_obj.is_local:
            st_obj.stxt.config(state="disabled")
        else:
            st_obj.is_editing = True
            st_obj.stxt.config(bg="#060614", insertbackground=WHITE)
        self._highlight(st_obj)
        self.after(50, lambda s=st_obj: self._update_line_nums(s))
        if st_obj.is_local:
            self.after(60, lambda s=st_obj: self._strip_sequence_numbers(s))
        self.cur_member = member
        self._update_open_badge(); self._pop_lb()
        self.log(f"Membro {member} caricato.","OK")

    def _save_src(self, st_obj=None):
        if st_obj is None: st_obj = self._get_active_source()
        if not st_obj: self._centered_msgbox("warn","Attenzione","Nessun sorgente attivo da salvare!"); return
        local_path = st_obj.meta.get("local_path")
        if local_path:
            txt = st_obj.stxt.get("1.0","end-1c") if st_obj.stxt else st_obj.txt
            try:
                with open(local_path,"w",encoding="utf-8") as f: f.write(txt)
                st_obj.txt = txt
                self.log(f"Salvato: {local_path}","OK")
            except Exception as e:
                self._centered_msgbox("error","Errore salvataggio",f"Impossibile salvare il file:\n{e}")
            return
        p = filedialog.asksaveasfilename(defaultextension=".cbl", initialfile=f"{st_obj.member}.cbl",
            filetypes=[("COBOL","*.cbl"),("Text","*.txt"),("Tutti","*.*")])
        if p:
            with open(p,"w",encoding="utf-8") as f: f.write(st_obj.txt)
            self.log(f"Salvato: {p}","OK")

    def _update_line_nums(self, st_obj: SourceTab):
        if not st_obj._line_num or not st_obj.stxt: return
        n = int(st_obj.stxt.index("end-1c").split(".")[0])
        nums = "\n".join(f"{i:06d}" for i in range(1, n + 1))
        ln = st_obj._line_num
        ln.config(state="normal")
        ln.delete("1.0", "end")
        ln.insert("1.0", nums)
        ln.config(state="disabled")

    def _sync_line_nums(self, st_obj: SourceTab):
        if st_obj._line_num and st_obj.stxt:
            st_obj._line_num.yview_moveto(st_obj.stxt.yview()[0])

    def _strip_sequence_numbers(self, st_obj: SourceTab):
        if not st_obj.stxt: return
        was_disabled = str(st_obj.stxt.cget("state")) == "disabled"
        if was_disabled: st_obj.stxt.config(state="normal")
        lines = st_obj.stxt.get("1.0", "end-1c").split("\n")
        cleaned = []
        changed = False
        for line in lines:
            if len(line) > 72:
                stripped = line[:72]
                cleaned.append(stripped)
                if stripped != line: changed = True
            else:
                cleaned.append(line)
        if changed:
            st_obj.stxt.delete("1.0", "end")
            st_obj.stxt.insert("1.0", "\n".join(cleaned))
            self._highlight(st_obj)
            self._update_line_nums(st_obj)
        if was_disabled: st_obj.stxt.config(state="disabled")

    def _toggle_lock(self, st_obj: SourceTab):
        if not st_obj.is_editing:
            st_obj.is_editing = True
            st_obj.stxt.config(state="normal", bg="#060614", insertbackground=WHITE)
            pill_bg = "#001200"
            if st_obj._lock_btn:
                st_obj._lock_btn.config(bg=pill_bg, highlightbackground=GREEN)
            if st_obj._lock_icon:
                st_obj._lock_icon.config(text="\U0001f513", fg=GREEN, bg=pill_bg)
            if st_obj._lock_text:
                st_obj._lock_text.config(text="MODIFICA", fg=GREEN, bg=pill_bg)
            self._strip_sequence_numbers(st_obj)
            self.log(f"Modifica abilitata per {st_obj.member}", "INFO")
        else:
            new_txt = st_obj.stxt.get("1.0", "end-1c")
            st_obj.txt = new_txt
            st_obj.is_editing = False
            st_obj.stxt.config(state="disabled", bg="black")
            pill_bg = "#1a1200"
            if st_obj._lock_btn:
                st_obj._lock_btn.config(bg=pill_bg, highlightbackground=AMBER)
            if st_obj._lock_icon:
                st_obj._lock_icon.config(text="\U0001f512", fg=AMBER, bg=pill_bg)
            if st_obj._lock_text:
                st_obj._lock_text.config(text="BLOCCATO", fg=AMBER, bg=pill_bg)
            self._highlight(st_obj)
            self._update_line_nums(st_obj)
            self.log(f"Salvataggio {st_obj.member} su mainframe...")
            self._save_mainframe_direct(st_obj, new_txt)

    def _save_mainframe_direct(self, st_obj: SourceTab, txt: str):
        if not self.ftp:
            self._centered_msgbox("error", "Non connesso", "Connessione al mainframe persa."); return
        pds  = self.v_pds.get().strip().upper()
        name = st_obj.member
        def do():
            try:
                try: self.ftp.sendcmd("SITE ISPFSTATS")
                except Exception: pass
                self.ftp.sendcmd("TYPE A")
                content = "\n".join(txt.splitlines()) + "\n"
                buf = io.BytesIO(content.encode("ascii", errors="replace"))
                try:
                    self.ftp.storlines(f"STOR '{pds}({name})'", buf)
                except ftplib.error_reply as e:
                    if not str(e).startswith("200"): raise
                now  = datetime.now().strftime("%Y-%m-%d")
                user = self.v_user.get().strip().upper()
                def _ok():
                    st_obj.meta["changed"] = now; st_obj.meta["user"] = user
                    if st_obj._lbl_changed:
                        try: st_obj._lbl_changed.config(text=f"  {now}")
                        except Exception: pass
                    if st_obj._lbl_user:
                        try: st_obj._lbl_user.config(text=f"  {user}")
                        except Exception: pass
                    self.log(f"\u2713 {name} salvato su {pds}", "OK")
                self.after(0, _ok)
            except Exception as e:
                self.after(0, lambda err=e: (
                    self.log(f"Errore salvataggio {name}: {err}", "ERR"),
                    self._centered_msgbox("error", "Errore salvataggio", f"Impossibile salvare {name}:\n\n{err}")
                ))
        threading.Thread(target=do, daemon=True).start()

    def _rebuild_source_header(self, st_obj: SourceTab):
        _BOLD  = ("Consolas", 15, "bold") if sys.platform=="win32" else ("Menlo", 15, "bold")
        _META  = ("Consolas", 10)         if sys.platform=="win32" else ("Menlo", 10)
        SEP_COL = "#4a4a5e"; FIND_TAG = "search_hi"
        f = st_obj.frame

        tb = tk.Frame(f, bg=BG2, height=46); tb.pack(fill="x"); tb.pack_propagate(False)
        _PY = (9, 9)

        dl_btn = tk.Button(tb, text="\u2b07", font=("Segoe UI",14), fg="#5a5a6a", bg=BG2,
                           activebackground=BG3, activeforeground=ACCENT, relief="flat", bd=0,
                           cursor="hand2", highlightthickness=0,
                           command=lambda s=st_obj: self._save_src(s))
        dl_btn.pack(side="right", padx=(2,8), pady=_PY)
        dl_btn.bind("<Enter>", lambda e: dl_btn.config(fg=ACCENT))
        dl_btn.bind("<Leave>", lambda e: dl_btn.config(fg="#5a5a6a"))

        ul_enabled = st_obj.is_local
        ul_btn = tk.Button(tb, text="\u2b06", font=("Segoe UI",14),
                           fg=GREEN if ul_enabled else "#3a3a4a", bg=BG2,
                           activebackground=BG3, activeforeground=GREEN, relief="flat", bd=0,
                           cursor="hand2" if ul_enabled else "arrow", highlightthickness=0,
                           state="normal" if ul_enabled else "disabled",
                           command=lambda s=st_obj: self._upload_to_pds(s))
        ul_btn.pack(side="right", padx=(2,2), pady=_PY)
        if ul_enabled:
            ul_btn.bind("<Enter>", lambda e: ul_btn.config(fg=GREEN))
            ul_btn.bind("<Leave>", lambda e: ul_btn.config(fg="#5a5a6a"))

        _lock_enabled = st_obj.is_editable and not st_obj.is_local
        is_ed = st_obj.is_editing
        pill_bg     = "#001200" if is_ed else ("#1a1200" if _lock_enabled else "#111118")
        pill_border = GREEN if is_ed else (AMBER if _lock_enabled else "#2a2a3a")
        lock_pill = tk.Frame(tb, bg=pill_bg, highlightthickness=1, highlightbackground=pill_border)
        li = tk.Label(lock_pill, text="\U0001f513" if is_ed else "\U0001f512",
                      font=("Segoe UI",11),
                      fg=(GREEN if is_ed else (AMBER if _lock_enabled else "#353545")),
                      bg=pill_bg, cursor="hand2" if _lock_enabled else "arrow")
        li.pack(side="left", padx=(7,2), pady=3)
        lt = tk.Label(lock_pill, text="MODIFICA" if is_ed else "BLOCCATO",
                      font=("Consolas",8,"bold"),
                      fg=(GREEN if is_ed else (AMBER if _lock_enabled else "#353545")),
                      bg=pill_bg, cursor="hand2" if _lock_enabled else "arrow")
        lt.pack(side="left", padx=(0,8), pady=3)
        lock_pill.pack(side="right", padx=(4,4), pady=_PY)
        st_obj._lock_btn = lock_pill; st_obj._lock_icon = li; st_obj._lock_text = lt
        if _lock_enabled:
            def _en(e):
                lock_pill.config(highlightbackground=WHITE); li.config(fg=WHITE); lt.config(fg=WHITE)
            def _lv(e):
                c = GREEN if st_obj.is_editing else AMBER
                lock_pill.config(highlightbackground=c); li.config(fg=c); lt.config(fg=c)
            for ww in (lock_pill, li, lt):
                ww.bind("<Enter>", _en); ww.bind("<Leave>", _lv)
                ww.bind("<Button-1>", lambda e, s=st_obj: self._toggle_lock(s))

        if self._is_source_lib(st_obj):
            _info_pill_bg     = "#001a1f"
            _info_pill_border = INFO_COL
            info_pill = tk.Frame(tb, bg=_info_pill_bg, highlightthickness=1,
                                 highlightbackground=_info_pill_border, cursor="hand2")
            info_icon_lbl = tk.Label(info_pill, text="ℹ",
                                     font=("Segoe UI", 11),
                                     fg=INFO_COL, bg=_info_pill_bg, cursor="hand2")
            info_icon_lbl.pack(side="left", padx=(7, 2), pady=3)
            info_text_lbl = tk.Label(info_pill, text="INFO",
                                     font=("Consolas", 8, "bold"),
                                     fg=INFO_COL, bg=_info_pill_bg, cursor="hand2")
            info_text_lbl.pack(side="left", padx=(0, 8), pady=3)
            info_pill.pack(side="right", padx=(4, 4), pady=_PY)
            def _info_enter(e, p=info_pill, i=info_icon_lbl, t=info_text_lbl):
                p.config(highlightbackground=WHITE); i.config(fg=WHITE); t.config(fg=WHITE)
            def _info_leave(e, p=info_pill, i=info_icon_lbl, t=info_text_lbl):
                p.config(highlightbackground=INFO_COL); i.config(fg=INFO_COL); t.config(fg=INFO_COL)
            for _w in (info_pill, info_icon_lbl, info_text_lbl):
                _w.bind("<Enter>", _info_enter); _w.bind("<Leave>", _info_leave)
                _w.bind("<Button-1>", lambda e, s=st_obj: self._show_info_popup(s))
            st_obj._info_btn = info_pill

        srch_frame = tk.Frame(tb, bg="#1a1a2a", highlightthickness=1,
                              highlightbackground="#3a3a4a", highlightcolor=ACCENT)
        srch_frame.pack(side="right", padx=(0,6), pady=_PY)
        tk.Label(srch_frame, text="\U0001f50d", font=("Segoe UI",10), fg="#5a5a6a", bg="#1a1a2a").pack(side="left", padx=(6,2))
        srch_entry = tk.Entry(srch_frame, textvariable=self.v_find_global, font=("Consolas",10),
                              fg="#9a9aaa", bg="#1a1a2a", insertbackground="#9a9aaa",
                              relief="flat", bd=0, width=28)
        srch_entry.pack(side="left", pady=5, padx=(0,2))
        _PH = self._FIND_PLACEHOLDER
        if not self.v_find_global.get():
            srch_entry.insert(0, _PH); srch_entry.config(fg="#4a4a5a")
        def _on_fi(e, en=srch_entry):
            if en.get() == _PH: self.v_find_global.set(""); en.config(fg="#9a9aaa")
        def _on_fo(e, en=srch_entry):
            if not self.v_find_global.get():
                en.config(fg="#4a4a5a")
                en.after(1, lambda: en.insert(0, _PH) if not self.v_find_global.get() else None)
        srch_entry.bind("<FocusIn>", _on_fi); srch_entry.bind("<FocusOut>", _on_fo)
        find_count = tk.Label(srch_frame, text="    ", font=("Consolas",9), fg="#5a5a6a", bg="#1a1a2a", width=4, anchor="w")
        find_count.pack(side="left", padx=(0,5))
        self._find_count_labels.append(find_count)
        def _se(e): srch_frame.config(highlightbackground=ACCENT); srch_entry.config(fg="#cdd6f4")
        def _sl(e): srch_frame.config(highlightbackground="#3a3a4a")
        for wg in (srch_frame, srch_entry): wg.bind("<Enter>", _se); wg.bind("<Leave>", _sl)
        srch_entry.bind("<Escape>", lambda e: (self.v_find_global.set(""), st_obj.stxt.focus_set() if st_obj.stxt else None))
        srch_entry.bind("<F5>",     lambda e: (self._find_next(+1) if hasattr(self,"_find_next") else None, "break")[1])
        srch_entry.bind("<Return>", lambda e: (self._find_next(+1) if hasattr(self,"_find_next") else None, "break")[1])
        st_obj._srch_entry = srch_entry

        inner = tk.Frame(tb, bg=BG2); inner.place(relx=0, rely=0.5, anchor="w", x=10)
        tk.Label(inner, text="\U0001f4c4", font=("Segoe UI",13), fg=WHITE, bg=BG2).pack(side="left", padx=(4,6))
        tk.Label(inner, text=st_obj.member, font=_BOLD, fg="#d4d4d4", bg=BG2).pack(side="left")
        tk.Frame(inner, bg=SEP_COL, width=2, height=18).pack(side="left", padx=14)
        tk.Label(inner, text=f"{len(st_obj.txt.splitlines())} righe", font=_META, fg="#7f849c", bg=BG2).pack(side="left")
        for lbl_txt, val_key in [("Creato:", "created"), ("Modifica:", "changed"), ("User:", "user")]:
            tk.Frame(inner, bg=SEP_COL, width=2, height=18).pack(side="left", padx=14)
            tk.Label(inner, text=lbl_txt, font=_META, fg="#6c7086", bg=BG2).pack(side="left")
            tk.Label(inner, text=f"  {st_obj.meta.get(val_key,'-')}", font=_META, fg="#cdd6f4", bg=BG2).pack(side="left")

        tk.Frame(f, bg=SEP_COL, height=1).pack(fill="x")

        src_container = tk.Frame(f, bg="black"); src_container.pack(fill="both", expand=True)
        w = tk.Frame(src_container, bg="black"); w.pack(fill="both", expand=True, padx=1, pady=1)
        st_obj.sb_src = DarkScrollbar(w, hide_when_full=True); st_obj.sb_src.pack(side="right", fill="y")
        ln_txt = tk.Text(w, font=FONT_MONO, fg="#4a5a7a", bg="#0d0d0d",
                         width=7, state="disabled", relief="flat",
                         bd=0, padx=4, pady=0,
                         highlightthickness=0, wrap="none", cursor="arrow",
                         selectbackground="#0d0d0d", selectforeground="#4a5a7a",
                         exportselection=False)
        ln_txt.pack(side="left", fill="y")
        tk.Frame(w, bg="#1e1e2e", width=1).pack(side="left", fill="y")
        st_obj._line_num = ln_txt
        _local_bg    = "#060614" if st_obj.is_local else "black"
        _local_state = "normal"  if st_obj.is_local else "disabled"
        st_obj.stxt = tk.Text(w, font=FONT_MONO, fg="#1EFF0B", bg=_local_bg,
                               insertbackground=WHITE, relief="flat", wrap="none",
                               yscrollcommand=lambda lo,hi,s=st_obj: (s.sb_src.set(lo,hi), self._sync_line_nums(s)),
                               state=_local_state, bd=0, padx=10, pady=0, selectbackground=SEL_BG)
        st_obj.stxt.pack(side="left", fill="both", expand=True)
        st_obj.sb_src.configure(command=lambda *a, s=st_obj: (s.stxt.yview(*a), self._sync_line_nums(s)))
        for tag, col in [("kw_red","#FF1E07"),("kw_blue","#0024FF"),("kw_cics","#0055CC"),
                          ("comment","#57F2EC"),("pre_id","#0024FF"),
                          ("number","#fab387"),("string","#ffffff"),("dot","#f9e2af"),
                          ("col17","#f9e2af"),("eject","#003080")]:
            st_obj.stxt.tag_config(tag, foreground=col)
        st_obj.stxt.tag_raise("kw_blue"); st_obj.stxt.tag_raise("kw_cics")
        st_obj.stxt.tag_config(FIND_TAG, background="#f9e2af", foreground="black")
        st_obj.stxt.config(state="normal"); st_obj.stxt.insert("1.0", st_obj.txt)
        if not st_obj.is_local:
            st_obj.stxt.config(state="disabled")
        self._highlight(st_obj)

        # ── CTRL+CLICK anche nel tab ricostruito ──────────────
        def _on_motion_check_copy_r(e, s=st_obj):
            try:
                idx = s.stxt.index(f"@{e.x},{e.y}")
                word, _, _ = self._get_cobol_word_at(s.stxt, idx)
                if word:
                    result = self._classify_copy_word(s.stxt, word, idx)
                    if result:
                        s.stxt.config(cursor="hand2"); return
                s.stxt.config(cursor="xterm")
            except Exception: pass

        st_obj.stxt.bind("<Control-Button-1>",
                         lambda e, s=st_obj: self._on_ctrl_click(e, s))
        st_obj.stxt.bind("<Motion>", _on_motion_check_copy_r)

    def _open_local_file(self):
        p = filedialog.askopenfilename(title="Apri file sorgente",
            filetypes=[("COBOL / Text", "*.cbl *.cob *.txt"), ("Tutti", "*.*")])
        if not p: return
        try:
            with open(p, "r", encoding="utf-8", errors="replace") as f: txt = f.read()
        except Exception as e:
            self._centered_msgbox("error", "Errore apertura", f"Impossibile leggere il file:\n{e}"); return
        member = os.path.splitext(os.path.basename(p))[0].upper()[:8]
        for i, st in enumerate(self.open_sources):
            if st.member == member and st.meta.get("local_path") == p:
                self._nb_select(i); return
        if len(self.open_sources) >= MAX_OPEN_SOURCES:
            self._centered_msgbox("error", "Limite sorgenti raggiunto",
                f"Hai gia' {MAX_OPEN_SOURCES} sorgenti aperti.")
            return
        meta = {"created": "—", "changed": "—", "user": "locale", "local_path": p}
        self._on_download_success(member, txt, meta)
        self.log(f"File locale aperto: {os.path.basename(p)}", "OK")

    def _upload_to_pds(self, st_obj=None):
        if st_obj is None: st_obj = self._get_active_source()
        if not st_obj:
            self._centered_msgbox("warn", "Attenzione", "Nessun sorgente attivo da caricare."); return
        if not self.ftp:
            self._centered_msgbox("warn", "Non connesso", "Devi essere connesso al mainframe."); return
        pds = self.v_pds.get().strip().upper()
        if not pds:
            self._centered_msgbox("warn", "Libreria mancante", "Seleziona prima una libreria PDS."); return
        uid = self.v_user.get().strip().upper()
        if uid and not pds.startswith(uid + "."):
            self._centered_msgbox("warn", "Libreria non consentita",
                f"Puoi caricare solo su librerie che iniziano con:\n\n  {uid}.<nome libreria>"); return

        W, H = 400, 200; sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        win = tk.Toplevel(self); win.title("Carica su PDS"); win.configure(bg=BG2)
        win.geometry(f"{W}x{H}+{(sw-W)//2}+{(sh-H)//2}")
        win.resizable(False, False); win.grab_set(); win.transient(self); win.lift(); win.focus_force()
        tk.Frame(win, bg=ACCENT, height=3).pack(fill="x")
        body = tk.Frame(win, bg=BG2); body.pack(fill="both", expand=True, padx=20, pady=14)
        tk.Label(body, text="\u2b06  Carica su libreria PDS", font=("Segoe UI", 11, "bold"), fg=WHITE, bg=BG2).pack(anchor="w", pady=(0,10))
        row1 = tk.Frame(body, bg=BG2); row1.pack(fill="x", pady=2)
        tk.Label(row1, text="Libreria:", font=FONT_SM, fg=SUBTEXT, bg=BG2, width=10, anchor="w").pack(side="left")
        tk.Label(row1, text=pds, font=FONT_MONOS, fg=AMBER, bg=BG2).pack(side="left")
        row2 = tk.Frame(body, bg=BG2); row2.pack(fill="x", pady=(6,14))
        tk.Label(row2, text="Membro:", font=FONT_SM, fg=SUBTEXT, bg=BG2, width=10, anchor="w").pack(side="left")
        v_mem = tk.StringVar(value=st_obj.member[:8])
        ent_mem = tk.Entry(row2, textvariable=v_mem, font=FONT_MONOS, fg=AMBER, bg=BG3,
                           insertbackground=WHITE, relief="flat", bd=5, width=12,
                           state="readonly", readonlybackground=BG3)
        ent_mem.pack(side="left")
        tk.Frame(body, bg=SEL_BG, height=1).pack(fill="x", pady=(0,10))
        btn_row = tk.Frame(body, bg=BG2); btn_row.pack(fill="x")

        def do_upload():
            member_name = v_mem.get().strip().upper()[:8]
            if not member_name:
                self._centered_msgbox("warn", "Nome mancante", "Inserisci il nome del membro PDS.", parent=win); return
            win.destroy()
            src_txt = st_obj.txt
            def do():
                try:
                    self.log(f"Carico {member_name} su {pds}({member_name})...")
                    try: self.ftp.sendcmd("SITE ISPFSTATS")
                    except Exception: pass
                    self.ftp.sendcmd("TYPE A")
                    content = "\n".join(src_txt.splitlines()) + "\n"
                    buf = io.BytesIO(content.encode("ascii", errors="replace"))
                    try:
                        self.ftp.storlines(f"STOR '{pds}({member_name})'", buf)
                    except ftplib.error_reply as e:
                        if not str(e).startswith("200"): raise
                    self.after(0, lambda: self.log(f"\u2713 {member_name} caricato su {pds}", "OK"))
                    now = datetime.now().strftime("%Y-%m-%d"); user = self.v_user.get().strip().upper()
                    def _update_meta():
                        st_obj.member = member_name
                        st_obj.meta["created"] = now; st_obj.meta["changed"] = now; st_obj.meta["user"] = user
                        if st_obj.frame:
                            for ww in st_obj.frame.winfo_children(): ww.destroy()
                            self._rebuild_source_header(st_obj)
                        self._draw_tabs()
                    self.after(0, _update_meta)
                    self.after(0, lambda: self._centered_msgbox("info", "Caricamento completato",
                        f"Membro caricato con successo:\n\n{pds}({member_name})"))
                except Exception as e:
                    self.after(0, lambda err=e: self._handle_ftp_error(err, f"upload {member_name}"))
            threading.Thread(target=do, daemon=True).start()

        self._btn(btn_row, "Annulla", win.destroy, "#45475a", WHITE).pack(side="left")
        self._btn(btn_row, "\u2b06  Carica su PDS", do_upload, GREEN, BG).pack(side="right")
        win.bind("<Return>", lambda e: do_upload())

    def _open_lib_manager(self):
        win = self._make_popup("Gestione Librerie", 480, 350)
        tk.Label(win, text="LIBRERIE PDS SALVATE", font=FONT_SM, fg=SUBTEXT, bg=BG2).pack(anchor="w", padx=12, pady=(12,4))
        lf = tk.Frame(win, bg=BG, height=160); lf.pack(fill="x", padx=12); lf.pack_propagate(False)
        sb = DarkScrollbar(lf, hide_when_full=False); sb.pack(side="right", fill="y")
        lb = tk.Listbox(lf, font=FONT_MONOS, fg=WHITE, bg=BG,
                        selectbackground="#2F65CA", selectforeground="#FFFFFF",
                        relief="flat", yscrollcommand=sb.set, activestyle="none", bd=0, highlightthickness=0)
        lb.pack(side="left", fill="both", expand=True); sb.configure(command=lb.yview)
        for lib in self.libraries: lb.insert("end", f"  {lib}")
        tk.Frame(win, bg=SEL_BG, height=1).pack(fill="x", padx=12, pady=(10,0))
        tk.Label(win, text="Nuova libreria:", font=FONT_SM, fg=SUBTEXT, bg=BG2).pack(anchor="w", padx=12, pady=(8,2))
        add_row = tk.Frame(win, bg=BG2); add_row.pack(fill="x", padx=12, pady=(0,10))
        v_new = tk.StringVar()
        tk.Entry(add_row, textvariable=v_new, font=FONT_MONOS, fg=WHITE, bg=BG3,
                 insertbackground=WHITE, relief="flat", bd=6).pack(side="left", fill="x", expand=True, padx=(0,8))

        def add_lib():
            val = v_new.get().strip().upper()
            if not val: return
            if val in self.libraries:
                self._centered_msgbox("info", "Gia' presente", f"La libreria e' gia' in elenco:\n{val}"); return
            self.libraries.append(val); lb.insert("end", f"  {val}")
            save_libraries(self.libraries); v_new.set("")
            self.log(f"Libreria aggiunta: {val}", "OK")

        def del_lib():
            sel = lb.curselection()
            if not sel: return
            val = self.libraries[sel[0]]
            if self._centered_msgbox("yesno", "Conferma eliminazione", f"Sei sicuro di voler eliminare:\n\n{val}?"):
                lb.delete(sel[0]); self.libraries.pop(sel[0])
                save_libraries(self.libraries); self.log(f"Libreria rimossa: {val}", "WARN")

        def use_lib():
            sel = lb.curselection()
            if not sel: return
            self.v_pds.set(self.libraries[sel[0]].strip()); win.destroy()

        self._btn(add_row, "Aggiungi", add_lib, GREEN, BG).pack(side="left")
        lb.bind("<Double-1>", lambda e: use_lib())
        tk.Frame(win, bg=SEL_BG, height=1).pack(fill="x", padx=12, pady=(6,6))
        br = tk.Frame(win, bg=BG2); br.pack(fill="x", padx=12, pady=(0,10))
        self._btn(br, "\u2715  Elimina selezionata", del_lib, RED,    BG).pack(side="left", padx=(0,6))
        self._btn(br, "\u2713  Usa selezionata",     use_lib, ACCENT, BG).pack(side="right")


# Handle del lock di istanza singola: tenuto vivo per tutta la durata del processo.
_SINGLETON_HANDLE = None


def _is_already_running():
    """
    Garantisce una sola istanza dell'applicazione SENZA aprire porte TCP
    in ascolto. Una GUI che mette un socket in LISTEN e' un comportamento
    che gli EDR (es. SentinelOne) classificano spesso come sospetto
    (possibile backdoor/server locale), generando falsi positivi.

    - Windows: named mutex tramite kernel32.CreateMutexW. Il sistema operativo
      lo rilascia automaticamente alla chiusura del processo.
    - Altri OS: lock esclusivo su file in /tmp tramite fcntl.flock.

    Ritorna True se un'altra istanza e' gia' attiva.
    """
    global _SINGLETON_HANDLE
    if sys.platform == "win32":
        import ctypes
        kernel32 = ctypes.windll.kernel32
        _SINGLETON_HANDLE = kernel32.CreateMutexW(None, False,
                                                  "Global\\MainframeClaudeBridge_singleton")
        ERROR_ALREADY_EXISTS = 183
        return kernel32.GetLastError() == ERROR_ALREADY_EXISTS
    else:
        import tempfile, atexit
        lock_path = os.path.join(tempfile.gettempdir(), "mainframe_claude_bridge.lock")
        try:
            import fcntl
            _SINGLETON_HANDLE = open(lock_path, "w")
            fcntl.flock(_SINGLETON_HANDLE, fcntl.LOCK_EX | fcntl.LOCK_NB)
            _SINGLETON_HANDLE.write(str(os.getpid())); _SINGLETON_HANDLE.flush()
            atexit.register(lambda: _SINGLETON_HANDLE.close())
            return False
        except (IOError, OSError):
            return True


if __name__=="__main__":
    if _is_already_running():
        import tkinter as _tk
        _r = _tk.Tk(); _r.withdraw()
        _tk.messagebox.showerror(
            "Applicazione già aperta",
            "Mainframe ↔ Claude Bridge è già in esecuzione.\n\nChiudi la sessione esistente prima di aprirne una nuova."
        )
        _r.destroy()
        sys.exit(0)
    App().mainloop()