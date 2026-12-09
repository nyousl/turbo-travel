# -*- coding: utf-8 -*-
"""Turbo Travel - detecta as DLCs instaladas e descompacta tudo sozinho, sem travar a janela."""
import multiprocessing as mp
import os
import queue
import shutil
import subprocess
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from auto import detect, pipeline
from auto.i18n import LANGUAGES, current, set_language, t

CHECK_ON, CHECK_OFF = "\u2611", "\u2610"


def fmt_gb(n):
    return "{:.2f} GB".format(n / 1e9)


def fmt_time(seconds):
    seconds = int(seconds)
    return "{:d}:{:02d}:{:02d}".format(seconds // 3600, seconds % 3600 // 60, seconds % 60)


def stage_parts(stage):
    """'stage:nome|a|b' -> ('nome', ['a', 'b']); outro texto -> (None, [])."""
    if not stage.startswith("stage:"):
        return None, []
    name, *args = stage[6:].split("|")
    return name, args


def stage_fraction(stage):
    """Quanto de um arquivo ja foi feito, pela etapa (estimativa)."""
    name, args = stage_parts(stage)
    if name == "index":
        return 0.03
    if name == "data":
        return 0.15
    if name == "decompress":
        return 0.55
    if name == "write":
        try:
            return 0.7 + 0.25 * (int(args[0]) / max(1, int(args[1])))
        except (IndexError, ValueError):
            return 0.8
    if name == "check":
        return 0.97
    return 0.0


def stage_text(stage):
    """Texto da etapa no idioma da janela."""
    name, args = stage_parts(stage)
    if name == "index":
        return t("stage.index", n=args[0] if args else "?")
    if name == "write":
        return t("stage.write", i=args[0] if args else "?", n=args[1] if len(args) > 1 else "?")
    if name in ("data", "decompress", "check"):
        return t("stage." + name)
    return stage


def pack_name(p):
    """Nome do pacote para mostrar (jogo base e grupos extras sao traduzidos)."""
    return t("pack." + p.code) if p.code in ("BG", "OUT", "BIN") else p.name


def game_running():
    try:
        out = subprocess.run(["tasklist"], capture_output=True, text=True, creationflags=0x08000000).stdout.lower()
    except OSError:
        return False
    return "ts3.exe" in out or "ts3w.exe" in out


class App:
    def __init__(self, top):
        self.top = top
        top.title(t("app.title"))
        top.minsize(820, 640)
        self.ui_q = queue.Queue()          # mensagens das threads de leitura
        self.packs = []                    # PackInfo da instalacao escolhida
        self.selected = set()
        self.proc = None                   # processo de conversao
        self.mp_q = self.cancel = self.phase = None
        self.started = 0.0
        self.cancel_at = 0.0
        self.current_path = None
        self.mode = None
        self.installs = []

        self.frm = None
        self.log_text = ""
        self._build()
        self.detect_installs()
        top.protocol("WM_DELETE_WINDOW", self.on_close)
        top.after(150, self.poll)

    # ------------------------------------------------------------ janela
    def _build(self):
        pad = {"padx": 8, "pady": 4}
        frm = self.frm = ttk.Frame(self.top)
        frm.pack(fill="both", expand=True, padx=6, pady=6)

        langrow = ttk.Frame(frm)
        langrow.pack(fill="x", padx=8)
        self.lang_box = ttk.Combobox(langrow, values=list(LANGUAGES.values()), state="readonly", width=12)
        self.lang_box.set(LANGUAGES[current()])
        self.lang_box.pack(side="right")
        self.lang_box.bind("<<ComboboxSelected>>", self.on_language)
        ttk.Label(langrow, text=t("lang.label")).pack(side="right", padx=6)

        row = ttk.Frame(frm)
        row.pack(fill="x", **pad)
        ttk.Label(row, text=t("install.label")).pack(side="left")
        self.root_var = tk.StringVar()
        self.combo = ttk.Combobox(row, textvariable=self.root_var, width=60)
        self.combo.pack(side="left", padx=6, fill="x", expand=True)
        self.combo.bind("<<ComboboxSelected>>", lambda e: self.scan())
        self.combo.bind("<Return>", lambda e: self.scan())
        ttk.Button(row, text=t("btn.browse"), command=self.browse).pack(side="left")
        ttk.Button(row, text=t("btn.redetect"), command=self.detect_installs).pack(side="left", padx=4)

        cols = ("sel", "pack", "files", "size", "state")
        self.tree = ttk.Treeview(frm, columns=cols, show="headings", height=14, selectmode="none")
        for c, head, w, a in (("sel", "", 36, "center"), ("pack", t("col.pack"), 250, "w"), ("files", t("col.todo"), 90, "center"),
                           ("size", t("col.size"), 90, "e"), ("state", t("col.state"), 220, "w")):
            self.tree.heading(c, text=head)
            self.tree.column(c, width=w, anchor=a)
        self.tree.pack(fill="both", expand=True, **pad)
        self.tree.bind("<Button-1>", self.on_tree_click)

        opts = ttk.Frame(frm)
        opts.pack(fill="x", **pad)
        ttk.Label(opts, text=t("cores.label")).pack(side="left")
        self.cores = tk.IntVar(value=max(1, (os.cpu_count() or 2) - 2))
        ttk.Scale(opts, from_=1, to=os.cpu_count() or 2, variable=self.cores, command=lambda v: self.cores.set(round(float(v)))
                  ).pack(side="left", padx=6)
        self.cores_lbl = ttk.Label(opts, textvariable=self.cores, width=3)
        self.cores_lbl.pack(side="left")
        self.backup = tk.BooleanVar(value=True)
        ttk.Checkbutton(opts, text=t("backup.check"), variable=self.backup,
                        command=self.update_totals).pack(side="left", padx=16)
        box = ttk.LabelFrame(frm, text=t("disk.box"))
        box.pack(fill="x", **pad)
        self.info = ttk.Label(box, text="", anchor="w", justify="left")
        self.info.pack(fill="x", padx=8, pady=4)

        btns = ttk.Frame(frm)
        btns.pack(fill="x", **pad)
        self.btn_start = ttk.Button(btns, text=t("btn.start"), command=self.start)
        self.btn_start.pack(side="left")
        self.btn_cancel = ttk.Button(btns, text=t("btn.cancel"), command=self.request_cancel, state="disabled")
        self.btn_cancel.pack(side="left", padx=6)
        self.btn_restore = ttk.Button(btns, text=t("btn.restore"), command=self.restore)
        self.btn_restore.pack(side="right")

        self.bar = ttk.Progressbar(frm, maximum=1000)
        self.bar.pack(fill="x", **pad)
        self.pct = ttk.Label(frm, text="", anchor="w", font=("Segoe UI", 11, "bold"))
        self.pct.pack(fill="x", padx=8)
        self.status = ttk.Label(frm, text=t("status.ready"), anchor="w")
        self.status.pack(fill="x", padx=8)
        self.log_box = ScrolledText(frm, height=9, state="disabled", font=("Consolas", 9))
        self.log_box.pack(fill="both", expand=True, **pad)
        if self.log_text:
            self.log_box.configure(state="normal")
            self.log_box.insert("end", self.log_text)
            self.log_box.see("end")
            self.log_box.configure(state="disabled")
        if self.proc:
            self.lang_box.config(state="disabled")
            self.btn_start.config(state="disabled")
            self.btn_restore.config(state="disabled")
            self.btn_cancel.config(state="normal")

    def on_language(self, _event=None):
        if self.proc:
            return
        chosen = self.lang_box.get()
        code = next((c for c, name in LANGUAGES.items() if name == chosen), None)
        if not code or code == current():
            return
        set_language(code)
        self.top.title(t("app.title"))
        self.frm.destroy()
        root = self.root_var.get() if hasattr(self, "root_var") else ""
        self._build()
        self.root_var.set(root)
        self.combo["values"] = self.installs
        self.refresh_tree()
        self.status.config(text=t("status.ready"))

    def log(self, text):
        self.log_box.configure(state="normal")
        line = time.strftime("[%H:%M:%S] ") + text + "\n"
        self.log_text += line
        self.log_box.insert("end", line)
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    # ------------------------------------------------------------ deteccao
    def detect_installs(self):
        self.status.config(text=t("status.searching"))

        def job():
            self.ui_q.put(("installs", detect.find_installs()))
        threading.Thread(target=job, daemon=True).start()

    def browse(self):
        d = filedialog.askdirectory(title=t("browse.title"))
        if d:
            self.root_var.set(os.path.normpath(d))
            self.scan()

    def scan(self):
        root = self.root_var.get().strip()
        if not root or not os.path.isdir(root):
            return
        self.packs, self.selected = [], set()
        self.refresh_tree()
        self.status.config(text=t("status.reading", root=root))
        self.btn_start.config(state="disabled")

        def job():
            packs = detect.scan_install(root)
            self.ui_q.put(("packs", root, packs))
        threading.Thread(target=job, daemon=True).start()

    def refresh_tree(self):
        self.tree.delete(*self.tree.get_children())
        for p in self.packs:
            mark = CHECK_ON if p.code in self.selected else CHECK_OFF
            self.tree.insert("", "end", iid=p.code, values=(mark, "{} - {}".format(p.code, pack_name(p)),
                                                            t("tree.count", n=len(p.pending), m=len(p.files)),
                                                            fmt_gb(p.total_size), p.state))
        self.update_totals()

    def on_tree_click(self, event):
        """Todos os pacotes ficam sempre marcados: converter tudo. Clicar nao desmarca."""
        return "break"

    def chosen_files(self):
        files = [f for p in self.packs if p.code in self.selected for f in p.pending]
        return sorted(files, key=lambda f: f.size)          # menores primeiro: erro aparece cedo e a estimativa melhora

    def space_numbers(self):
        files = self.chosen_files()
        before = sum(f.size for f in files)
        after = sum(f.uncompressed_total for f in files)
        biggest = max((f.uncompressed_total for f in files), default=0)
        return files, before, after, biggest

    def update_totals(self):
        files, before, after, biggest = self.space_numbers()
        root = self.root_var.get().strip()
        free = shutil.disk_usage(root).free if root and os.path.isdir(root) else 0
        margin = 2e9
        total_now = sum(p.total_size for p in self.packs)
        total_after = total_now - before + after
        need_backup = after + margin                  # originais ficam guardados + novos
        need_nobackup = biggest + margin              # so o maior arquivo de cada vez
        need = need_backup if self.backup.get() else need_nobackup
        lines = [
            t("space.now", now=fmt_gb(total_now), after=fmt_gb(total_after)),
            t("space.free", free=fmt_gb(free)),
            t("space.need", need=fmt_gb(need),
              note=t("space.note_backup") if self.backup.get() else t("space.note_nobackup")),
            t("space.compare", a=fmt_gb(need_nobackup), b=fmt_gb(need_backup)),
            t("space.selected", n=len(files), size=fmt_gb(before)),
        ]
        self.info.config(text="\n".join(lines), foreground="#b00020" if need > free else "")
        self.btn_start.config(state="normal" if files and not self.proc else "disabled")

    # ------------------------------------------------------------ conversao
    def start(self):
        files = self.chosen_files()
        root = self.root_var.get().strip()
        if not files or self.proc:
            return
        if game_running():
            messagebox.showwarning(t("msg.game_open.title"), t("msg.game_open.convert"))
            return
        _, _, after, biggest = self.space_numbers()
        need = after if self.backup.get() else biggest
        if need + 2e9 > shutil.disk_usage(root).free:
            messagebox.showerror(t("msg.low_space.title"), t("msg.low_space.text"))
            return
        if not messagebox.askyesno(t("msg.confirm.title"), t(
                "msg.confirm.text", n=len(files), size=fmt_gb(sum(f.size for f in files)),
                note=t("msg.confirm.backup") if self.backup.get() else t("msg.confirm.nobackup"))):
            return
        cfg = {"root": root, "mode": "convert", "cores": int(self.cores.get()), "backup": bool(self.backup.get()),
               "files": [{"path": f.path, "size": f.size} for f in files]}
        self.launch(cfg, "convert")

    def restore(self):
        """Janela para escolher quais pacotes voltam ao original (ou todos)."""
        root = self.root_var.get().strip()
        if self.proc or not root:
            return
        groups = pipeline.restorable(root)
        if not groups:
            messagebox.showinfo(t("restore.title"), t("restore.none"))
            return
        if game_running():
            messagebox.showwarning(t("msg.game_open.title"), t("msg.game_open.restore"))
            return
        names = {p.code: pack_name(p) for p in self.packs}
        names.update({"OUT": t("pack.OUT"), "BIN": t("pack.BIN")})
        order = sorted(groups, key=lambda c: (c in ("OUT", "BIN"), c != "BG", c))

        dlg = tk.Toplevel(self.top)
        dlg.title(t("restore.title"))
        dlg.transient(self.top)
        dlg.grab_set()
        ttk.Label(dlg, text=t("restore.prompt"), justify="left").pack(padx=12, pady=(12, 6), anchor="w")
        box = tk.Listbox(dlg, selectmode="extended", width=62, height=min(16, len(order)), exportselection=False)
        for code in order:
            ents = groups[code]
            size = sum(os.path.getsize(e["backup"]) for e in ents if os.path.exists(e["backup"]))
            box.insert("end", t("restore.entry", code=code, name=names.get(code, code), n=len(ents), size=fmt_gb(size)))
        box.pack(padx=12, pady=4)
        row = ttk.Frame(dlg)
        row.pack(fill="x", padx=12, pady=(2, 4))
        ttk.Button(row, text=t("restore.all"), command=lambda: box.select_set(0, "end")).pack(side="left")
        ttk.Button(row, text=t("restore.clear"), command=lambda: box.select_clear(0, "end")).pack(side="left", padx=6)

        def go():
            chosen = [order[k] for k in box.curselection()]
            if not chosen:
                messagebox.showinfo(t("restore.title"), t("restore.pick_one"), parent=dlg)
                return
            dlg.destroy()
            self.log(t("restore.log", packs=", ".join(chosen)))
            self.launch({"root": root, "mode": "restore", "packs": chosen}, "restore")

        row2 = ttk.Frame(dlg)
        row2.pack(fill="x", padx=12, pady=(4, 12))
        ttk.Button(row2, text=t("restore.go"), command=go).pack(side="left")
        ttk.Button(row2, text=t("restore.cancel"), command=dlg.destroy).pack(side="left", padx=6)

    def launch(self, cfg, mode):
        self.mode = mode
        self.mp_q, self.cancel, self.phase = mp.Queue(), mp.Event(), mp.Value("i", 0)
        self.proc = mp.Process(target=pipeline.run_worker, args=(cfg, self.mp_q, self.cancel, self.phase))
        self.proc.start()
        self.started, self.cancel_at, self.current_path = time.time(), 0.0, None
        self.sizes = {f["path"]: f["size"] for f in cfg.get("files", [])}
        self.total_bytes = sum(self.sizes.values()) or 1
        self.base = 0.0
        self.cur_w = 0.0
        self.overall = 0.0
        self.file_info = ""
        self.bar["value"] = 0
        self.btn_start.config(state="disabled")
        self.btn_restore.config(state="disabled")
        self.btn_cancel.config(state="normal")
        self.lang_box.config(state="disabled")
        self.log(t("log.started_restore") if mode == "restore" else t("log.started_convert"))

    def request_cancel(self):
        if self.proc and not self.cancel.is_set():
            self.cancel.set()
            self.cancel_at = time.time()
            self.status.config(text=t("status.cancelling"))
            self.log(t("log.cancelling"))

    def kill_worker(self):
        if self.proc and self.proc.is_alive():
            subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"], capture_output=True,
                           creationflags=0x08000000)
        if self.current_path:
            pipeline.cleanup_partial(self.current_path)

    def finish(self, summary=None, error=None):
        self.proc = None
        self.btn_cancel.config(state="disabled")
        self.btn_restore.config(state="normal")
        self.lang_box.config(state="readonly")
        if summary and not summary.get("cancelled") and summary.get("mode") != "restore":
            self.overall = 1.0
            self.bar["value"] = 1000
            self.pct.config(text=t("progress.done", t=fmt_time(time.time() - self.started)))
        elif summary and summary.get("cancelled"):
            self.pct.config(text=t("progress.cancelled"))
        if error:
            self.status.config(text=t("status.error", e=error))
            self.log(t("log.error", e=error))
            messagebox.showerror(t("msg.error.title"), error)
        elif summary and summary.get("mode") == "restore":
            self.status.config(text=t("status.restore_done"))
            self.log(t("log.restore_done", n=summary["restored"]))
        elif summary:
            msg = t("summary", ok=summary["ok"], failed=len(summary["failed"]),
                    cancelled=t("summary.cancelled") if summary["cancelled"] else "")
            self.status.config(text=msg)
            self.log(msg)
            for name, why in summary["failed"]:
                self.log("  - {}: {}".format(name, why))
        self.scan()

    # ------------------------------------------------------------ laco da janela
    def poll(self):
        try:
            while True:
                m = self.ui_q.get_nowait()
                if m[0] == "installs":
                    self.installs = m[1]
                    self.combo["values"] = m[1]
                    if m[1] and not self.root_var.get():
                        self.root_var.set(m[1][0])
                    self.status.config(text=t("status.found_installs", n=len(m[1])) if m[1]
                                       else t("status.no_installs"))
                    self.scan()
                elif m[0] == "packs" and m[1] == self.root_var.get().strip():
                    self.packs = m[2]
                    self.selected = {p.code for p in self.packs}
                    self.refresh_tree()
                    self.status.config(text=t("status.found_packs", n=len(self.packs)))
        except queue.Empty:
            pass

        if self.proc:
            try:
                while True:
                    m = self.mp_q.get_nowait()
                    kind = m[0]
                    if kind == "file_start":
                        _, i, n, name, path, frac = m
                        self.current_path = path
                        self.base = frac
                        self.cur_w = self.sizes.get(path, 0) / self.total_bytes
                        self.set_overall(frac)
                        self.file_info = t("file.info", i=i, n=n, name=name)
                        self.status.config(text=self.file_info)
                    elif kind == "stage":
                        self.file_info = t("file.info", i=m[1], n=m[2], name=m[3])
                        self.set_overall(self.base + self.cur_w * stage_fraction(m[4]))
                        self.status.config(text="{} - {}".format(self.file_info, stage_text(m[4])))
                    elif kind == "status":
                        self.status.config(text=m[1])
                    elif kind == "progress":
                        self.base = m[1]
                        self.set_overall(m[1])
                    elif kind == "log":
                        self.log(m[1])
                    elif kind == "done":
                        self.proc.join(timeout=5)
                        self.finish(summary=m[1])
                        break
                    elif kind == "fatal":
                        self.proc.join(timeout=5)
                        self.finish(error=m[1])
                        break
            except queue.Empty:
                pass
            if self.proc:
                if self.cancel.is_set() and self.phase.value == 0 and time.time() - self.cancel_at > 0.5 and self.proc.is_alive():
                    self.kill_worker()
                    self.proc.join(timeout=5)
                    self.finish(summary={"ok": 0, "failed": [], "cancelled": True, "mode": self.mode})
                elif not self.proc.is_alive() and self.mp_q.empty():
                    self.finish(error=t("err.process_died"))
                else:
                    self.status_time()
        self.top.after(150, self.poll)

    def set_overall(self, frac):
        self.overall = max(self.overall, min(1.0, frac))      # nunca volta para tras
        self.bar["value"] = self.overall * 1000

    def status_time(self):
        el = time.time() - self.started
        if self.mode == "restore":
            self.pct.config(text=t("progress.restoring", t=fmt_time(el)))
            return
        f = self.overall
        if f > 0.02:
            eta = t("progress.eta", t=fmt_time(el * (1 - f) / f))
        else:
            eta = t("progress.eta_calc")
        self.pct.config(text=t("progress.line", pct=f * 100, el=fmt_time(el), eta=eta))

    def on_close(self):
        if self.proc:
            if not messagebox.askyesno(t("msg.exit.title"), t("msg.exit.text")):
                return
            self.cancel.set()
            time.sleep(0.6)
            if self.phase.value == 0:
                self.kill_worker()
            else:
                self.proc.join(timeout=120)
        self.top.destroy()


def main():
    top = tk.Tk()
    App(top)
    top.mainloop()
