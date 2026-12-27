"""Tkinter GUI. Tk ships with Python on Windows and macOS (python3-tk on Linux)."""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

from . import core
from .inventory import write_inventory


def open_path(path: str) -> None:
    if sys.platform.startswith("win"):
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        env = dict(os.environ)               # a packaged app must not pass its own libraries on
        if getattr(sys, "frozen", False):
            env.pop("LD_LIBRARY_PATH", None)
            if env.get("LD_LIBRARY_PATH_ORIG"):
                env["LD_LIBRARY_PATH"] = env["LD_LIBRARY_PATH_ORIG"]
        subprocess.Popen(["xdg-open", path], env=env)


def fmt_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{n:.0f} B"
        n /= 1024
    return ""


def enable_high_dpi() -> None:
    """Tell Windows to let us draw at the screen's real resolution. Without this it stretches a
    low-resolution picture of the window, which looks blurry. Must run before the first window."""
    if not sys.platform.startswith("win"):
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


HEADINGS = {"keep": "Keep", "name": "Software", "infolder": "File in folder", "status": "Status",
            "category": "Category", "opensrc": "Open source", "beta": "Beta"}
# Group titles in the order they are shown. A program with several builds goes in the first that fits.
STATUS_GROUPS = (("Error", "Error"), ("Downloading", "Downloading"), ("Update to ", "Update available"),
                 ("Update available", "Update available"), ("Not downloaded yet", "Not downloaded yet"),
                 ("Not checked yet", "Not checked yet"), ("Updated to ", "Updated"), ("Up to date", "Up to date"),
                 ("Update by hand", "Update by hand"), ("Web installer only", "Web installer only"),
                 (core.OTHER_SYSTEM, core.OTHER_SYSTEM), ("Paid", "Paid"))
LEFT_ALONE = "Left alone"


def group_of(col: str, values: tuple) -> tuple:
    """(position, title) of the group a row belongs to when the table is sorted by this column."""
    v = dict(zip(HEADINGS, values))
    text = v[col]
    if col == "keep":
        return {"☑": (0, "Ticked"), "☐": (1, "Not ticked")}.get(text, (2, "No tick box"))
    if col == "status":
        for i, (part, title) in enumerate(STATUS_GROUPS):
            if part in text:
                return i, title
        return len(STATUS_GROUPS), text or "Not ticked"
    if col == "opensrc":
        for i, (start, title) in enumerate((("Yes", "Yes"), ("Mostly", "Mostly"), ("No (free", "No (free)"),
                                            ("No (paid", "No (paid)"))):
            if text.startswith(start):
                return i, title
        return 9, text or "Unknown"
    if col == "beta":
        return (0, "Beta on") if text.startswith("On") else (1, "Beta off") if text.startswith("Off") else (2, "No beta")
    return 0, text or "Other"            # category: alphabetical


class Flow(ttk.Frame):
    """A row of widgets that wraps onto more rows when the window is too narrow."""

    def __init__(self, parent, gap: int = 8):
        super().__init__(parent)
        self.gap, self._items, self._last = gap, [], None
        self.bind("<Configure>", self._layout)

    def add(self, widget):
        self._items.append(widget)
        return widget

    def _layout(self, _=None):
        width, g = self.winfo_width(), self.gap
        x = y = row_h = 0
        rows, row = [], []
        for w in self._items:
            need = w.winfo_reqwidth()
            if row and x + need > width:
                rows.append((y, row_h, row))
                y, x, row_h, row = y + row_h + g // 2, 0, 0, []
            row.append((w, x))
            x += need + g
            row_h = max(row_h, w.winfo_reqheight())
        rows.append((y, row_h, row))
        for ry, rh, items in rows:
            for w, wx in items:
                w.place(x=wx, y=ry + (rh - w.winfo_reqheight()) // 2)
        height = y + row_h
        if height != self._last:
            self._last = height
            self.configure(height=height)


class App(tk.Tk):
    def __init__(self):
        enable_high_dpi()
        super().__init__()
        self._setup_look()
        self.title(f"{core.APP_NAME} {core.APP_VERSION}")
        width = min(self.px(1100), int(self.winfo_screenwidth() * 0.95))
        height = min(self.px(780), int(self.winfo_screenheight() * 0.88))
        self.geometry(f"{width}x{height}")
        self.minsize(min(self.px(560), width), min(self.px(395), height))
        self.cfg = core.load_config()
        self.entries, warnings = core.load_catalog()
        self.by_id = {e.id: e for e in self.entries}
        self.q: queue.Queue = queue.Queue()
        self.results = None          # the window with the last run's results
        self.worker: threading.Thread | None = None
        self.controls = core.Controls()
        self.present: set = set()
        self.files: list = []
        self.subs: list = []
        self.statuses: dict = {}
        self.beta_statuses: dict = {}
        self.cfg.setdefault("beta", [])
        self._build()
        for w in warnings:
            self.log(w)
        self.refresh_scan()
        self.after(100, self._poll)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------------ UI --
    def px(self, n: float) -> int:
        """Design pixels (at 100% scaling) -> real pixels on this screen."""
        return round(n * self.zoom)

    def _setup_look(self):
        self.zoom = max(1.0, self.winfo_fpixels("1i") / 96) if sys.platform != "darwin" else 1.0
        base = tkfont.nametofont("TkDefaultFont")
        if sys.platform.startswith("win"):
            for name in ("TkDefaultFont", "TkTextFont", "TkHeadingFont", "TkMenuFont"):
                tkfont.nametofont(name).configure(family="Segoe UI", size=10)
        self.big_font = tkfont.Font(self, **{**base.actual(), "size": 12, "weight": "bold"})
        tkfont.nametofont("TkHeadingFont").configure(weight="bold")
        style = ttk.Style(self)
        style.configure("Treeview", font="TkDefaultFont", rowheight=base.metrics("linespace") + self.px(8))
        style.configure("Treeview.Heading", font="TkHeadingFont")
        style.configure("TButton", padding=(self.px(6), self.px(2)))
        style.configure("Big.TButton", font=self.big_font, padding=(self.px(16), self.px(5)))

    def _on_resize(self, event):
        if event.widget is not self or (event.width, event.height) == getattr(self, "_size", None):
            return
        self._size = (event.width, event.height)
        # Short window: hide the log to leave room for the table.
        room = event.height / self.zoom >= (660 if event.width / self.zoom >= 700 else 740)
        if room != bool(self.log_frame.winfo_manager()):
            if room:
                self.log_frame.pack(before=self._prog, **self._log_pack)
            else:
                self.log_frame.pack_forget()
        # Quarter-screen window: the settings rows step aside; make it taller to get them back.
        show = event.height / self.zoom >= 540
        if show != bool(self._settings[0][0].winfo_manager()):
            after = self._folder_box
            for w, how in self._settings:
                if show:
                    w.pack(after=after, **how)
                    after = w
                else:
                    w.pack_forget()
        # Very short window: the description goes too (the table matters more).
        if (event.height / self.zoom >= 590) != bool(self.desc_box.winfo_manager()):
            if self.desc_box.winfo_manager():
                self.desc_box.pack_forget()
            else:
                self.desc_box.pack(before=self._mid, side="bottom", fill="x", padx=self.px(14))
        # Not much room: the description becomes one short paragraph.
        self.desc_large = event.height / self.zoom >= 740 and event.width / self.zoom >= 700
        self.desc_label.configure(wraplength=max(self.px(200), event.width - self.px(36 + 220 * self.desc_large)))
        self._show_description()
        # Narrow window: drop the least important columns first instead of cutting them off.
        w = event.width / self.zoom
        cols = ["keep", "name", "infolder", "status"]
        if w >= 1050:
            cols += ["category", "opensrc", "beta"]
        elif w >= 860:
            cols += ["opensrc", "beta"]
        elif w >= 700:
            cols += ["opensrc"]
        elif w < 560:
            cols.remove("infolder")
        self.tree.configure(displaycolumns=cols)
        # Status always gets the room it needs; name and file share what is left.
        fixed = {"keep": 64, "status": 175, "category": 125, "opensrc": 112, "beta": 125}
        left = w - 40 - sum(fixed.get(c, 0) for c in cols)
        fixed["name"] = left * (0.42 if "infolder" in cols else 1)
        fixed["infolder"] = left * 0.58
        for c in cols:
            self.tree.column(c, width=self.px(fixed[c]))

    def _build(self):
        pad = {"padx": self.px(8), "pady": self.px(3)}

        top = ttk.LabelFrame(self, text="Software folder")
        top.pack(fill="x", **pad)
        self.folder_var = tk.StringVar(value=self.cfg["folder"])
        ttk.Entry(top, textvariable=self.folder_var).pack(side="left", fill="x", expand=True, padx=6, pady=6)
        ttk.Button(top, text="Browse...", command=self.browse).pack(side="left", padx=2)
        ttk.Button(top, text="Open folder", command=self.open_folder).pack(side="left", padx=2)
        self.subs_btn = ttk.Button(top, text="More folders...", command=self.choose_subfolders)
        self.subs_btn.pack(side="left", padx=(2, 6))

        plat = ttk.LabelFrame(self, text="Download installers for")
        plat.pack(fill="x", **pad)
        flow = Flow(plat, self.px(8))
        flow.pack(fill="x", padx=self.px(6), pady=self.px(4))
        self.plat_vars = {}
        for key, label in core.PLATFORMS.items():
            v = tk.BooleanVar(value=key in self.cfg.get("platforms", []))
            v.trace_add("write", lambda *_: self._systems_changed())
            flow.add(ttk.Checkbutton(flow, text=label, variable=v))
            self.plat_vars[key] = v

        opts = Flow(self, self.px(20))
        opts.pack(fill="x", **pad)
        self.keep_old_var = tk.BooleanVar(value=not self.cfg.get("delete_old", True))
        self.keep_old_var.trace_add("write", lambda *_: self._keep_old_changed())
        opts.add(ttk.Checkbutton(opts, text="Keep older versions (if off, Update deletes them)",
                                 variable=self.keep_old_var))
        tok = opts.add(ttk.Frame(opts))
        ttk.Label(tok, text="GitHub token (optional):").pack(side="left", padx=(0, self.px(4)))
        self.token_var = tk.StringVar(value=self.cfg.get("github_token", ""))
        ttk.Entry(tok, textvariable=self.token_var, show="*", width=20).pack(side="left")

        mid = ttk.LabelFrame(self, text="Software (ticked programs are kept up to date)")
        mid.pack(fill="both", expand=True, **pad)
        bar = Flow(mid, self.px(12))
        bar.pack(fill="x", padx=self.px(6), pady=(self.px(4), 0))
        self.view_var = tk.StringVar(value="folder")
        bar.add(ttk.Label(bar, text="Show:"))
        bar.add(ttk.Radiobutton(bar, text="In my folder", value="folder", variable=self.view_var,
                                command=self.fill_table))
        bar.add(ttk.Radiobutton(bar, text="All programs I can add", value="all", variable=self.view_var,
                                command=self.fill_table))
        self.count_var = tk.StringVar()
        bar.add(ttk.Label(bar, textvariable=self.count_var))
        self.view_bar = bar
        cols = tuple(HEADINGS)
        self.tree = ttk.Treeview(mid, columns=cols, show="headings", height=4, selectmode="browse")
        for c, w, st in (("keep", 64, False), ("name", 210, True), ("infolder", 245, True), ("status", 220, True),
                         ("category", 110, False), ("opensrc", 112, False), ("beta", 120, False)):
            self.tree.heading(c, text=HEADINGS[c], command=lambda c=c: self.sort_by(c))
            self.tree.column(c, width=self.px(w), minwidth=self.px(50 if c == "keep" else 80), stretch=st,
                             anchor="center" if c == "keep" else "w")
        sb = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        # Scrollbar first, so a wide table can never push it out of the window.
        sb.pack(side="right", fill="y", pady=6, padx=(0, 6))
        self.tree.pack(side="left", fill="both", expand=True, padx=(6, 0), pady=6)
        self.tree.tag_configure("web", foreground="#9a4a00")
        self.tree.tag_configure("paid", foreground="#6a2aa8")
        self.tree.tag_configure("beta", background="#fff6d6")
        self.tree.tag_configure("other", foreground="#555555")
        self.tree.tag_configure("group", background="#dbe5f1", foreground="#12365f", font="TkHeadingFont")
        self.tree.bind("<Button-1>", self._on_tree_click)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<space>", lambda e: self._toggle(self.tree.focus()))

        self.desc_var = tk.StringVar(value="Select a program to see what it does.")
        # What the selected program is: its name, then one fact per line, with its systems beside them.
        self.desc_box = ttk.Frame(self)
        self.desc_box.columnconfigure(0, weight=1)
        self.desc_name = ttk.Label(self.desc_box, font="TkHeadingFont")
        self.desc_label = ttk.Label(self.desc_box, textvariable=self.desc_var, wraplength=self.px(900), justify="left")
        self.desc_label.grid(row=1, column=0, sticky="nw")
        self.desc_systems = ttk.Label(self.desc_box, justify="left")
        self.desc_systems_title = ttk.Label(self.desc_box, text="Available for", font="TkHeadingFont")
        # the same height for almost every program, so that the table doesn't jump while browsing
        self.desc_space = ttk.Frame(self.desc_box, width=1)
        self.desc_large, self.desc_entry = False, None

        actions = Flow(self, self.px(8))
        actions.pack(fill="x", **pad)

        def button(text, command, **kw):
            return actions.add(ttk.Button(actions, text=text, command=command, **kw))

        self.update_btn = button("Update", lambda: self.start(False), style="Big.TButton")
        self.check_btn = button("Check only", lambda: self.start(True))
        self.pause_btn = button("Pause", self.toggle_pause, state="disabled")
        self.cancel_btn = button("Cancel", self.cancel, state="disabled")
        self.beta_btn = button("Get beta version", self.toggle_beta, state="disabled", width=17)
        button("Rescan", self.rescan)
        self.older_btn = button("Find older versions", self.find_older)
        button("Open software list", self.open_list)
        button("Edit custom catalog", self.edit_catalog)

        prog = ttk.Frame(self)
        prog.pack(fill="x", **pad)
        self.file_var = tk.StringVar(value="Idle")
        ttk.Label(prog, textvariable=self.file_var).grid(row=0, column=0, sticky="w")
        self.speed_var = tk.StringVar()
        ttk.Label(prog, textvariable=self.speed_var).grid(row=0, column=1, sticky="e")
        self.file_bar = ttk.Progressbar(prog, mode="determinate", maximum=100)
        self.file_bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=2)
        self.overall_var = tk.StringVar(value="Overall")
        ttk.Label(prog, textvariable=self.overall_var).grid(row=2, column=0, sticky="w")
        self.overall_bar = ttk.Progressbar(prog, mode="determinate", maximum=100)
        self.overall_bar.grid(row=3, column=0, columnspan=2, sticky="ew", pady=2)
        prog.columnconfigure(0, weight=1)

        logf = ttk.Frame(self)
        logf.pack(fill="both", expand=False, **pad)
        self.log_box = tk.Text(logf, height=4, wrap="word", state="disabled", font="TkTextFont",
                               relief="flat", padx=self.px(6), pady=self.px(4))
        lsb = ttk.Scrollbar(logf, command=self.log_box.yview)
        self.log_box.configure(yscrollcommand=lsb.set)
        lsb.pack(side="right", fill="y")
        self.log_box.pack(side="left", fill="both", expand=True)
        # Pack the controls from the bottom up and the table last, so that in a short window
        # the table gives up space and the buttons and progress bars always stay visible.
        for w in (mid, actions, prog, logf):
            w.pack_forget()
        self.log_frame, self._log_pack = logf, dict(side="bottom", fill="x", **pad)
        logf.pack(**self._log_pack)
        prog.pack(side="bottom", fill="x", **pad)
        actions.pack(side="bottom", fill="x", **pad)
        self.desc_box.pack(side="bottom", fill="x", padx=self.px(14))
        mid.pack(fill="both", expand=True, **pad)
        self._prog, self._mid = prog, mid
        self._settings = [(plat, dict(fill="x", **pad)), (opts, dict(fill="x", **pad))]
        self._folder_box = top
        self.bind("<Configure>", self._on_resize)

    # ------------------------------------------------------------- helpers --
    def log(self, msg: str):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", msg + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def save(self):
        self.cfg["folder"] = self.folder_var.get().strip()
        self.cfg["platforms"] = [k for k, v in self.plat_vars.items() if v.get()]
        self.cfg["delete_old"] = not self.keep_old_var.get()
        self.cfg["github_token"] = self.token_var.get().strip()
        core.save_config(self.cfg)

    def is_kept(self, eid: str) -> bool:
        if self.by_id[eid].paid:
            return False
        return (eid in self.cfg["tracked"] or eid in self.present) and eid not in self.cfg["untracked"]

    def _keep_old_changed(self):
        self.save()
        self.log("Older versions will be kept. Use 'Find older versions' to see and delete them."
                 if self.keep_old_var.get() else
                 "Older versions will be deleted on the next Update, once the newest version is in the folder.")

    def chosen(self) -> dict:
        return core.chosen_subfolders(self.cfg, self.entries)

    def choose_subfolders(self):
        self.refresh_scan()
        names = [sf.name for sf in self.subs if not (sf.entry and sf.entry.paid)]
        SubfolderWindow(self, names)

    def find_older(self):
        self.refresh_scan()
        found = core.find_older(self.cfg["folder"], self.entries, self.chosen())
        if not found:
            messagebox.showinfo("Older versions", "No older versions found in this folder.")
            return
        OlderWindow(self, found)

    def _systems_changed(self):
        self.save()
        if not getattr(self, "_running", False):     # earlier results were for other systems
            self.statuses.clear()
            self.beta_statuses.clear()
        self.fill_table()

    def for_ticked_systems(self, e) -> bool:
        ticked = set(self.cfg["platforms"])
        return not e.targets or any(ticked & set(t.platforms) for t in e.targets)

    def rescan(self):
        """Rescan button: look at the folder afresh and forget results of earlier runs."""
        if not getattr(self, "_running", False):
            self.statuses.clear()
            self.beta_statuses.clear()
        self.refresh_scan()

    def refresh_scan(self):
        self.save()
        folder = self.cfg["folder"]
        exists = core.folder_exists(folder)
        self.files = core.scan_all(folder, self.entries, self.chosen()) if exists else []
        self.subs = core.list_subfolders(folder, self.entries, with_size=False)
        self.present = {lf.entry.id for lf in self.files if lf.entry}
        self.fill_table()
        if not exists:
            self.log(f"Folder does not exist yet: {folder} (it will be created on Update)")
            return
        unknown = sum(1 for lf in self.files if not lf.entry)
        self.log(f"[{time.strftime('%H:%M:%S')}] Scanned {folder}: {len(self.files)} file(s), "
                 f"{len(self.files) - unknown} recognised, {unknown} not recognised, "
                 f"{sum(sf.name not in self.chosen() for sf in self.subs)} subfolder(s) left alone"
                 + (f". Also looking after: {', '.join(self.chosen())}." if self.chosen() else "."))

    def sort_by(self, col: str):
        """Click on a heading: sort by it; again: reverse; a third time: back to the standard order."""
        now, reverse = self.sort_state()
        self.cfg["sort"] = [col, False] if col != now else [col, True] if not reverse else ["", False]
        self.save()
        self.fill_table()
        self.tree.yview_moveto(0)

    def sort_state(self) -> tuple:
        try:
            col, reverse = self.cfg["sort"]
        except (KeyError, TypeError, ValueError):
            return "", False
        return (col, bool(reverse)) if col in HEADINGS else ("", False)

    def _arrange(self, rows: list) -> list:
        """Order the (iid, tags, values) rows by the chosen column, with a title row above each group.
        Unknown files and subfolders always stay together at the end."""
        col, reverse = self.sort_state()
        for c, text in HEADINGS.items():
            self.tree.heading(c, text=text + ((" ▼" if reverse else " ▲") if c == col else ""))
        if not col:
            return rows
        programs = [r for r in rows if r[0] in self.by_id]
        rest = [r for r in rows if r[0] not in self.by_id]

        def name(r):
            return r[2][1].casefold()

        def title(text, n):
            return "group:" + text, ("group",), ("", f"{text} ({n})", "", "", "", "", "")

        if col in ("name", "infolder"):         # every value differs: plain A-Z, no groups
            i = list(HEADINGS).index(col)
            filled = sorted((r for r in programs if r[2][i]), key=lambda r: r[2][i].casefold(), reverse=reverse)
            out = filled + sorted((r for r in programs if not r[2][i]), key=name)
        else:
            groups: dict = {}
            for r in sorted(programs, key=lambda r: ("other" in r[1], name(r))):
                pos, text = group_of(col, r[2])
                groups.setdefault(text, (pos, []))[1].append(r)
            out = []
            for text, (_, members) in sorted(groups.items(), key=lambda g: (g[1][0], g[0].casefold()),
                                             reverse=reverse):
                out += [title(text, len(members))] + members
            if rest:
                out.append(title(LEFT_ALONE, len(rest)))
        return out + rest

    def _regroup(self, col: str):
        """A value in this column changed: if the table is grouped by it, move the row to its new group."""
        if self.sort_state()[0] == col:
            self.fill_table()

    def fill_table(self):
        """'In my folder' lists exactly what is there (plus ticked programs still to be downloaded)."""
        names: dict = {}
        for lf in self.files:
            if lf.entry:
                names.setdefault(lf.entry.id, []).append(lf.rel)
        folder_view = self.view_var.get() == "folder"
        selected = self.tree.selection()
        rows = []
        # Programs with nothing for the ticked systems: greyed at the end of the folder view,
        # left out of the list of programs to add.
        for e in sorted(self.entries, key=lambda e: not self.for_ticked_systems(e)):
            fits = self.for_ticked_systems(e)
            if not (e.id in names or self.is_kept(e.id)) if folder_view else not fits:
                continue
            keep, tags = "☑" if self.is_kept(e.id) else "☐", ()
            default = ("Not checked yet" if e.id in names else "Not downloaded yet") if self.is_kept(e.id) else ""
            if e.paid:
                default, tags, keep = "Paid - never updated", ("paid",), "-"
            elif not e.offline:
                default, tags = "Web installer only", ("web",)
            elif not e.targets:
                default, keep = "Update by hand", "-"
            elif not fits:
                default, tags = core.OTHER_SYSTEM, ("other",)
            if e.id in self.cfg["beta"] and e.has_beta:
                tags = tags + ("beta",)
            rows.append((e.id, tags, (keep, e.name, ", ".join(names.get(e.id, [])),
                                      self.statuses.get(e.id) or default, e.category,
                                      e.open_source_text, self.beta_text(e))))
        programs = len(rows)
        if folder_view:
            for lf in self.files:
                if not lf.entry:
                    rows.append(("file:" + lf.rel, ("other",),
                                 ("-", "(not recognised)", lf.rel, LEFT_ALONE, "", "", "")))
            chosen = self.chosen()
            for path in (n for n in chosen if os.path.isabs(n)):
                rows.append(("dir:" + path, (), ("-", "(operating systems folder)", path, "Looked after", "", "", "")))
            for sf in self.subs:
                if sf.name in chosen:
                    systems = ", ".join(label for p, label in core.PLATFORMS.items() if p in chosen[sf.name])
                    rows.append(("dir:" + sf.name, (), ("-", "(your subfolder)", sf.name, systems, "", "", "")))
                    continue
                what = f"{sf.entry.name} (subfolder)" if sf.entry else "(subfolder)"
                rows.append(("dir:" + sf.name, ("other",), ("-", what, sf.name, LEFT_ALONE, "", "", "")))
        # Update the rows in place, so the list doesn't jump back to the top.
        rows = self._arrange(rows)
        wanted = {iid for iid, _, _ in rows}
        self.tree.delete(*(i for i in self.tree.get_children() if i not in wanted))
        for n, (iid, tags, values) in enumerate(rows):
            if self.tree.exists(iid):
                self.tree.item(iid, tags=tags, values=values)
                self.tree.move(iid, "", n)
            else:
                self.tree.insert("", n, iid=iid, tags=tags, values=values)
        keep_sel = [i for i in selected if self.tree.exists(i)]
        if keep_sel:
            self.tree.selection_set(keep_sel)
        self.count_var.set(f"{len(self.files)} files and {len(self.subs)} subfolders in this folder" if folder_view
                           else f"{programs} programs for the ticked systems")
        self.view_bar._layout()
        self._update_beta_button()

    def beta_text(self, e) -> str:
        if not e.has_beta:
            return "-"
        if e.id not in self.cfg["beta"]:
            return "Off (stable only)"
        return "On: " + self.beta_statuses.get(e.id, "stable + beta")

    def _update_beta_button(self):
        sel = self.tree.selection()
        e = self.by_id.get(sel[0]) if sel else None
        running = getattr(self, "_running", False)
        if not e or not e.has_beta:
            self.beta_btn.configure(text="Get beta version" if e is None else "No beta available",
                                    state="disabled")
        elif e.id in self.cfg["beta"]:
            self.beta_btn.configure(text="Stop getting beta", state="disabled" if running else "normal")
        else:
            self.beta_btn.configure(text="Get beta version", state="disabled" if running else "normal")

    def toggle_beta(self):
        sel = self.tree.selection()
        e = self.by_id.get(sel[0]) if sel else None
        if e is None or not e.has_beta:
            return
        betas = set(self.cfg["beta"])
        if e.id in betas:
            betas.discard(e.id)
            self.log(f"{e.name}: back to stable only. The beta copy is removed on the next Update"
                     + ("." if self.cfg.get("delete_old", True) else " (unless 'Keep older versions' is on)."))
        else:
            if not messagebox.askyesno(
                    "Beta version",
                    f"Also download the beta / experimental version of {e.name}?\n\n"
                    "Beta versions get new features first but can be unstable.\n"
                    "The stable version stays in your folder; the beta is saved next to it "
                    "and updated to the newest beta on every Update."):
                return
            betas.add(e.id)
            if not self.is_kept(e.id):
                self._toggle(e.id)
            self.log(f"{e.name}: beta turned on. Press Update to download it.")
        self.cfg["beta"] = sorted(betas)
        self.save()
        self.beta_statuses.pop(e.id, None)
        self.tree.set(e.id, "beta", self.beta_text(e))
        tags = tuple(t for t in self.tree.item(e.id, "tags") if t != "beta")
        self.tree.item(e.id, tags=tags + (("beta",) if e.id in betas else ()))
        self._regroup("beta")
        self._update_beta_button()

    def _toggle(self, eid: str):
        e = self.by_id.get(eid)        # rows for unrecognised files and subfolders have no program
        if e is None or e.paid or (e.offline and not e.targets):
            return
        kept = self.is_kept(eid)
        tr, un = set(self.cfg["tracked"]), set(self.cfg["untracked"])
        if kept:
            tr.discard(eid)
            un.add(eid)
        else:
            tr.add(eid)
            un.discard(eid)
        self.cfg["tracked"], self.cfg["untracked"] = sorted(tr), sorted(un)
        self.tree.set(eid, "keep", "☑" if self.is_kept(eid) else "☐")
        self.save()
        self._regroup("keep")

    def _on_tree_click(self, event):
        if self.tree.identify_row(event.y).startswith("group:"):
            return "break"                      # group titles can't be selected
        if self.tree.identify_region(event.x, event.y) == "cell" and self.tree.identify_column(event.x) == "#1":
            self._toggle(self.tree.identify_row(event.y))

    def _on_select(self, _):
        self._update_beta_button()
        sel = self.tree.selection()
        self.desc_entry = self.by_id.get(sel[0]) if sel else None
        if sel and sel[0].startswith("group:"):     # reached with the arrow keys
            self.desc_var.set("Click a column heading to group by it, again to reverse, "
                              "a third time for the standard order.")
        elif sel and sel[0] not in self.by_id:
            self.desc_var.set(("The app looks after this folder. Use 'More folders...' to change that."
                               if sel[0][4:] in self.chosen() else
                               "This subfolder is never scanned, updated or deleted. Use 'More folders...' if it "
                               "holds installers you want kept up to date.") if sel[0].startswith("dir:") else
                              "The app does not know this file, so it never changes or deletes it. "
                              "Use 'Edit custom catalog' to add it.")
        elif sel:
            pass                                # shown below
        self._show_description()

    def _show_description(self):
        """Fill the area below the table for the selected program."""
        e, large = self.desc_entry, self.desc_large
        parts = (self.desc_name, self.desc_systems_title, self.desc_systems)
        if large:
            line = tkfont.nametofont("TkDefaultFont").metrics("linespace")
            self.desc_space.configure(height=6 * line)
            self.desc_space.grid(row=0, column=2, rowspan=2, sticky="ns")
        else:
            self.desc_space.grid_remove()
        if not e or not large:
            for w in parts:
                w.grid_remove()
        if not e:
            return
        plats = {p for t in e.targets for p in t.platforms}
        plats = [label for p, label in core.PLATFORMS.items() if p in plats]
        facts = [f"Open source: {e.open_source_text}"]
        if self.statuses.get(e.id):
            facts.append(f"Status: {self.statuses[e.id]}")
        if e.has_beta:
            facts.append("Beta: available (button below)")
        if e.note:
            facts.append(f"Note: {e.note}")
        if not large:
            if plats:
                facts.append(f"Available for: {', '.join(plats)}")
            self.desc_var.set(f"{e.name}: {e.description}   " + "   ".join(f.rstrip(".") + "." for f in facts))
            return
        self.desc_name.configure(text=e.name)
        self.desc_name.grid(row=0, column=0, sticky="w")
        self.desc_var.set("\n".join([e.description] + [f"\u2022  {f}" for f in facts]))
        if plats:
            self.desc_systems.configure(text="\n".join(f"\u2022  {p}" for p in plats))
            self.desc_systems_title.grid(row=0, column=1, sticky="w", padx=(self.px(20), 0))
            self.desc_systems.grid(row=1, column=1, sticky="nw", padx=(self.px(20), 0))
        else:
            self.desc_systems_title.grid_remove()
            self.desc_systems.grid_remove()

    def browse(self):
        d = filedialog.askdirectory(initialdir=self.folder_var.get() or os.path.expanduser("~"))
        if d:
            self.folder_var.set(os.path.normpath(d))
            self.refresh_scan()

    def open_folder(self):
        folder = self.folder_var.get()
        if core.folder_exists(folder):
            open_path(folder)

    def open_list(self):
        self.save()
        folder = self.cfg["folder"]
        if not core.folder_exists(folder):
            messagebox.showinfo(core.APP_NAME, "The folder does not exist yet.")
            return
        open_path(write_inventory(folder, self.entries, self.chosen()))

    def edit_catalog(self):
        path = core.ensure_user_catalog()
        messagebox.showinfo(core.APP_NAME, f"Custom catalog:\n{path}\n\nAdd entries in the same format as the "
                                           "built-in catalog (see README), save, then restart the app.")
        open_path(path)

    # --------------------------------------------------------------- runs --
    def start(self, check_only: bool):
        if self.worker and self.worker.is_alive():
            return
        self.save()
        if not self.cfg["platforms"]:
            messagebox.showwarning(core.APP_NAME, "Tick at least one system under 'Download installers for'.")
            return
        folder = self.cfg["folder"]
        if not folder:
            messagebox.showwarning(core.APP_NAME, "Choose a software folder first.")
            return
        self.refresh_scan()
        if not any(self.is_kept(e.id) for e in self.entries):
            messagebox.showinfo(core.APP_NAME, "Nothing is ticked. Choose 'All programs I can add' and tick the software you want.")
            return
        self.controls = core.Controls()
        self._set_running(True)
        self.log(("Checking" if check_only else "Updating") + f" {folder} ...")
        updater = core.Updater(dict(self.cfg), self.entries, lambda *a: self.q.put(a), self.controls)

        def work():
            try:
                summary = updater.run(check_only)
                if not check_only:
                    write_inventory(folder, self.entries, core.chosen_subfolders(updater.cfg, self.entries))
                self.q.put(("done", summary, check_only))
            except Exception as ex:  # report anything unexpected instead of dying silently
                self.q.put(("crash", repr(ex)))

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def toggle_pause(self):
        if self.controls.paused:
            self.controls.resume()
            self.pause_btn.configure(text="Pause")
            self.log("Resumed.")
        else:
            self.controls.pause()
            self.pause_btn.configure(text="Resume")
            self.log("Paused. The partial file is kept; Resume continues where it stopped.")

    def cancel(self):
        self.controls.cancel()
        self.cancel_btn.configure(state="disabled")

    def _set_running(self, running: bool):
        self._running = running
        st = "disabled" if running else "normal"
        self.update_btn.configure(state=st)
        self.check_btn.configure(state=st)
        self.older_btn.configure(state=st)
        self.subs_btn.configure(state=st)
        self.pause_btn.configure(state="normal" if running else "disabled", text="Pause")
        self.cancel_btn.configure(state="normal" if running else "disabled")
        self._update_beta_button()
        if not running:
            self.file_bar.stop()
            self.file_bar.configure(mode="determinate", value=0)
            self.speed_var.set("")
            self.file_var.set("Idle")

    def _poll(self):
        try:
            while True:
                self._handle(*self.q.get_nowait())
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def _handle(self, kind, *args):
        if kind == "log":
            self.log(args[0])
        elif kind == "status":
            eid, text = args
            self.statuses[eid] = text
            if self.desc_entry and self.desc_entry.id == eid:
                self._show_description()
            if self.tree.exists(eid):
                self.tree.set(eid, "status", text)
                self._regroup("status")
        elif kind == "beta_status":
            eid, text = args
            self.beta_statuses[eid] = text
            if self.tree.exists(eid):
                self.tree.set(eid, "beta", self.beta_text(self.by_id[eid]))
                self._regroup("beta")
        elif kind == "file":
            self.file_var.set(f"Downloading {args[0]}")
            self.file_bar.configure(mode="determinate", value=0)
        elif kind == "progress":
            done, total, speed = args
            if total:
                if str(self.file_bar.cget("mode")) != "determinate":
                    self.file_bar.stop()
                    self.file_bar.configure(mode="determinate")
                self.file_bar.configure(value=done * 100 / total)
                eta = f", {int((total - done) / speed // 60)}m {int((total - done) / speed % 60)}s left" if speed > 0 else ""
                self.speed_var.set(f"{fmt_bytes(done)} / {fmt_bytes(total)}  "
                                   f"{fmt_bytes(speed)}/s{eta}" if speed else f"{fmt_bytes(done)} / {fmt_bytes(total)}  (paused)")
            else:
                if str(self.file_bar.cget("mode")) != "indeterminate":
                    self.file_bar.configure(mode="indeterminate")
                    self.file_bar.start(15)
                self.speed_var.set(f"{fmt_bytes(done)}  {fmt_bytes(speed)}/s")
        elif kind == "overall":
            i, n = args
            self.overall_bar.configure(value=(i * 100 / n) if n else 100)
            self.overall_var.set(f"Overall: {i} of {n}")
        elif kind == "crash":
            self._set_running(False)
            self.log(f"Unexpected error: {args[0]}")
            messagebox.showerror(core.APP_NAME, f"Unexpected error:\n{args[0]}")
        elif kind == "done":
            self._set_running(False)
            self._finish(*args)

    def _finish(self, s: core.Summary, check_only: bool):
        self.refresh_scan()
        sections = []           # (heading, explanation, names), most important first
        if check_only:
            sections.append((f"Updates available: {len(s.available)}", "", [f"{lbl}: {v}" for lbl, v in s.available]))
        else:
            sections.append((f"Downloaded: {len(s.downloaded)}", "", [f for _, f in s.downloaded]))
        if s.cancelled:
            sections.append(("Run was cancelled", "", []))
        if s.failed:
            sections.append((f"Failed: {len(s.failed)}", "", [f"{lbl}: {msg}" for lbl, msg in s.failed]))
        sections.append((f"Already up to date: {len(s.up_to_date)}", "", []))
        if not check_only:
            sections.append((f"Old versions deleted: {len(s.deleted)}", "", list(s.deleted)))
        if s.no_beta:
            sections.append((f"No beta newer than stable right now: {len(s.no_beta)}", "", []))
        if s.other_system:
            ticked = ", ".join(core.PLATFORMS[p] for p in self.cfg["platforms"] if p in core.PLATFORMS)
            sections.append((f"Skipped, nothing for {ticked}: {len(s.other_system)}", "", [e.name for e in s.other_system]))
        if s.web_only:
            sections.append((f"Skipped, web installer only: {len(s.web_only)}",
                             "New versions need internet while installing, so these files are left as they are.",
                             [e.name + (f" ({', '.join(files)})" if files else "") for e, files in s.web_only]))
        if s.paid:
            sections.append((f"Paid software left alone: {len(s.paid)}", "", [e.name for e, _ in s.paid]))
        if s.skipped_folders:
            sections.append((f"Subfolders left untouched: {len(s.skipped_folders)}", "", list(s.skipped_folders)))
        self.log("---- " + " | ".join(heading for heading, _, _ in sections))
        if s.web_only:
            self.log("Web-installer-only (skipped): " + ", ".join(e.name for e, _ in s.web_only))
        if self.results and self.results.winfo_exists():
            self.results.destroy()
        self.results = ResultWindow(self, "Check finished" if check_only else "Update finished", sections)

    def _on_close(self):
        if self.worker and self.worker.is_alive():
            if not messagebox.askyesno(core.APP_NAME, "A download is running. Quit anyway?\n"
                                                      "(The partial file is kept and resumes next time.)"):
                return
            self.controls.cancel()
        self.save()
        self.destroy()


class ResultWindow(tk.Toplevel):
    """What a check or an update did: a heading for each group, with one name per line below it."""

    def __init__(self, app: App, title: str, sections: list):
        super().__init__(app)
        px = app.px
        self.title(title)
        self.transient(app)
        base = tkfont.nametofont("TkDefaultFont")
        self.bold = base.copy()             # kept here, or Tk forgets it
        self.bold.configure(weight="bold")
        indent = px(16) + base.measure("\u2022  ")
        # wide enough for the longest line, so that every name stays on one line
        longest = max([self.bold.measure(h) for h, _, _ in sections]
                      + [px(16) + base.measure(note) for _, note, _ in sections]
                      + [indent + base.measure(n) for _, _, names in sections for n in names])
        width = min(max(px(420), longest + px(80)), int(self.winfo_screenwidth() * 0.95))
        height = min(px(560), int(self.winfo_screenheight() * 0.8))
        x = max(0, min(app.winfo_rootx() + px(40), self.winfo_screenwidth() - width - px(20)))
        self.geometry(f"{width}x{height}+{x}+{max(0, app.winfo_rooty() + px(40))}")
        self.minsize(min(px(320), width), min(px(220), height))
        ok = ttk.Button(self, text="OK", command=self.destroy)
        ok.pack(side="bottom", anchor="e", padx=px(12), pady=px(10))
        mid = ttk.Frame(self)
        mid.pack(fill="both", expand=True, padx=px(12), pady=(px(12), 0))
        # long names continue under themselves, not under the bullet
        self.text = tk.Text(mid, wrap="word", font="TkDefaultFont", relief="flat", height=4, width=20,
                            padx=px(10), pady=px(6), cursor="arrow")
        sb = ttk.Scrollbar(mid, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.tag_configure("heading", font=self.bold, spacing1=px(8), spacing3=px(2))
        self.text.tag_configure("note", lmargin1=px(16), lmargin2=px(16), spacing3=px(2))
        self.text.tag_configure("name", lmargin1=px(16), lmargin2=indent, spacing1=px(1), spacing3=px(1))
        for heading, note, names in sections:
            self.text.insert("end", heading + "\n", "heading")
            if note:
                self.text.insert("end", note + "\n", "note")
            for name in names:
                self.text.insert("end", f"\u2022  {name}\n", "name")
        self.text.delete("end-1c")
        self.text.configure(state="disabled")
        for key in ("<Escape>", "<Return>"):
            self.bind(key, lambda _: self.destroy())
        self.bell()
        ok.focus_set()


class SubfolderWindow(tk.Toplevel):
    """The user ticks which systems each subfolder holds. Folders without a tick are left alone."""

    def __init__(self, app: App, names: list):
        super().__init__(app)
        self.app, self.names = app, names
        px = app.px
        saved = app.cfg.get("subfolders") or {}
        # Folders that were never set up get a suggestion from their name; it counts only after Save.
        self.systems = {n: set(saved[n] if n in saved else core.guess_systems(n)) for n in names}
        self.title("More folders")
        self.transient(app)
        width = min(px(1010), int(self.winfo_screenwidth() * 0.95))
        height = min(px(500), int(self.winfo_screenheight() * 0.8))
        self.geometry(f"{width}x{height}+{max(0, app.winfo_rootx() + px(20))}+{max(0, app.winfo_rooty() + px(40))}")
        self.minsize(min(px(560), width), min(px(280), height))
        box = ttk.LabelFrame(self, text="Folder for operating system images (optional, can be anywhere)")
        box.pack(fill="x", padx=px(12), pady=(px(8), 0))
        self.os_var = tk.StringVar(value=app.cfg.get("os_folder") or "")
        ttk.Button(box, text="Clear", command=lambda: self.os_var.set("")).pack(side="right", padx=(2, 6), pady=6)
        ttk.Button(box, text="Browse...", command=self.browse_os).pack(side="right", padx=2)
        ttk.Entry(box, textvariable=self.os_var, state="readonly").pack(side="left", fill="x", expand=True, padx=6)
        intro = ttk.Label(self, text="Tick the systems each subfolder holds. The app then keeps the installers in it up "
                          "to date (and deletes old versions, unless you keep them), and puts new downloads for that "
                          "system there. Files already in another folder stay where they are. "
                          "Subfolders with no tick are left alone." if names else
                          "Your software folder has no other subfolders to choose. (Paid software is never offered.)")
        intro.pack(fill="x", padx=px(12), pady=(px(10), px(6)))
        intro.bind("<Configure>", lambda e: intro.configure(wraplength=max(px(200), e.width)))
        bar = Flow(self, px(8))
        bar.pack(side="bottom", fill="x", padx=px(12), pady=px(10))
        bar.add(ttk.Button(bar, text="Save", command=self.save))
        bar.add(ttk.Button(bar, text="Cancel", command=self.destroy))
        mid = ttk.Frame(self)
        mid.pack(fill="both", expand=True, padx=px(12))
        short = {"macos-arm64": "Mac Apple", "windows-arm64": "Win ARM64",
                 "windows-x64": "Win x64", "raspberry-pi": "Pi image", "os-x64": "Linux OS x64",
                 "os-arm64": "Linux OS ARM"}
        self.tree = ttk.Treeview(mid, columns=("name", *core.PLATFORMS), show="headings", height=4, selectmode="browse")
        self.tree.heading("name", text="Subfolder")
        self.tree.column("name", width=px(200), minwidth=px(120))
        for p, label in core.PLATFORMS.items():
            self.tree.heading(p, text=short.get(p, label))
            self.tree.column(p, width=px(95), minwidth=px(60), anchor="center", stretch=False)
        sb = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        for i in range(len(names)):
            self.tree.insert("", "end", iid=str(i))
            self._show(i)
        self.tree.bind("<Button-1>", self._click)
        self.bind("<Escape>", lambda _: self.destroy())
        self.wait_visibility()
        self.grab_set()

    def _show(self, i: int):
        name = self.names[i]
        self.tree.item(str(i), values=(name, *("☑" if p in self.systems[name] else "☐" for p in core.PLATFORMS)))

    def _click(self, event):
        row, col = self.tree.identify_row(event.y), self.tree.identify_column(event.x)
        if row and self.tree.identify_region(event.x, event.y) == "cell" and col != "#1":
            self.systems[self.names[int(row)]] ^= {list(core.PLATFORMS)[int(col[1:]) - 2]}
            self._show(int(row))

    def browse_os(self):
        start = self.os_var.get() or os.path.dirname(self.app.cfg["folder"])
        d = filedialog.askdirectory(parent=self, title="Folder for operating system images", initialdir=start)
        if d:
            self.os_var.set(os.path.normpath(d))

    def save(self):
        app = self.app
        app.cfg["os_folder"] = self.os_var.get()
        kept = {n: s for n, s in (app.cfg.get("subfolders") or {}).items() if n not in self.names}
        app.cfg["subfolders"] = {**kept, **{n: [p for p in core.PLATFORMS if p in self.systems[n]] for n in self.names}}
        self.destroy()
        # A folder for a system only makes sense if that system is ticked in the main window.
        wanted = {p for n in self.names if n in app.chosen() for p in self.systems[n]}
        app.rescan()
        if app.cfg["os_folder"]:      # images are big, so tick only the kinds that are already there
            wanted |= {p for lf in app.files if lf.target for p in lf.target.platforms if p in core.OS_PLATFORMS}
        for p in core.PLATFORMS:
            if p in wanted and not app.plat_vars[p].get():
                app.plat_vars[p].set(True)
                app.log(f"Also ticked {core.PLATFORMS[p]}, because one of your folders is for it.")
        if app.cfg["os_folder"] and not any(app.plat_vars[p].get() for p in core.OS_PLATFORMS):
            app.log("To download operating systems, tick 'Linux OS images' above, then choose them under "
                    "'All programs I can add'.")


class OlderWindow(tk.Toplevel):
    """Lists older versions in the folder; the user ticks the ones to delete."""

    def __init__(self, app: App, found: list):
        super().__init__(app)
        self.app, self.found, self.ticked = app, found, set()
        px = app.px
        self.title("Older versions")
        self.transient(app)
        width = min(px(940), int(self.winfo_screenwidth() * 0.95))
        height = min(px(480), int(self.winfo_screenheight() * 0.8))
        self.geometry(f"{width}x{height}+{max(0, app.winfo_rootx() + px(20))}+{max(0, app.winfo_rooty() + px(40))}")
        self.minsize(min(px(520), width), min(px(260), height))
        intro = ttk.Label(self, text="A newer version of each of these files is in your folder. "
                                     "Tick the ones you want to delete.")
        intro.pack(fill="x", padx=px(12), pady=(px(10), px(4)))
        bar = Flow(self, px(8))
        bar.pack(side="bottom", fill="x", padx=px(12), pady=px(10))
        self.all_btn = bar.add(ttk.Button(bar, text="Select all", command=self.toggle_all, width=12))
        self.delete_btn = bar.add(ttk.Button(bar, command=self.delete, width=34))
        bar.add(ttk.Button(bar, text="Close", command=self.destroy))
        self.note = ttk.Label(self, text="* The file name has no version number, so its age is judged by the file date.")
        if any(not o.certain for o in found):
            self.note.pack(side="bottom", fill="x", padx=px(12))
        mid = ttk.Frame(self)
        mid.pack(fill="both", expand=True, padx=px(12))
        cols = (("tick", "Delete", 64), ("name", "Software", 170), ("file", "Older file", 255),
                ("version", "Version", 100), ("newer", "Newer file you have", 220), ("size", "Size", 80))
        self.tree = ttk.Treeview(mid, columns=[c for c, _, _ in cols], show="headings", height=4, selectmode="browse")
        for c, text, w in cols:
            self.tree.heading(c, text=text)
            self.tree.column(c, width=px(w), minwidth=px(50), stretch=c in ("name", "file", "newer"),
                             anchor="center" if c == "tick" else "e" if c == "size" else "w")
        sb = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Button-1>", self._click)
        self.tree.bind("<space>", lambda _: self._toggle(self.tree.focus()))
        self.bind("<Escape>", lambda _: self.destroy())
        self.show()
        self.wait_visibility()
        self.grab_set()               # no update can start while files are being chosen
        self.tree.focus_set()

    def show(self):
        self.tree.delete(*self.tree.get_children())
        for i, o in enumerate(self.found):
            self.tree.insert("", "end", iid=str(i), values=(
                "", o.file.entry.name, o.file.rel, (o.version or "unknown") + ("" if o.certain else " *"),
                o.newer.rel, fmt_bytes(o.file.size)))
        self._refresh()

    def _refresh(self):
        for i in range(len(self.found)):
            self.tree.set(str(i), "tick", "☑" if i in self.ticked else "☐")
        size = sum(self.found[i].file.size for i in self.ticked)
        n = len(self.ticked)
        self.delete_btn.configure(text=f"Delete {n} file{'s' * (n != 1)} ({fmt_bytes(size)})" if n else "Delete ticked files",
                                  state="normal" if n else "disabled")
        self.all_btn.configure(text="Select none" if n == len(self.found) else "Select all")

    def _toggle(self, iid: str):
        if iid:
            self.ticked ^= {int(iid)}
            self._refresh()

    def _click(self, event):
        if self.tree.identify_region(event.x, event.y) == "cell":
            self._toggle(self.tree.identify_row(event.y))

    def toggle_all(self):
        self.ticked = set() if len(self.ticked) == len(self.found) else set(range(len(self.found)))
        self._refresh()

    def delete(self):
        chosen = [self.found[i] for i in sorted(self.ticked)]
        if not chosen:
            return
        names = [f"• {o.file.rel}" for o in chosen]
        if len(names) > 15:
            names = names[:15] + [f"...and {len(names) - 15} more"]
        size = fmt_bytes(sum(o.file.size for o in chosen))
        if not messagebox.askyesno("Delete older versions", "Permanently delete "
                                   + ("this file" if len(chosen) == 1 else f"these {len(chosen)} files")
                                   + f" ({size})? They don't go to the Recycle Bin or Trash.\n\n" + "\n".join(names),
                                   icon="warning", default="no", parent=self):
            return
        folder = self.app.cfg["folder"]
        deleted, failed = core.delete_older(folder, self.app.entries, chosen, self.app.chosen())
        for name in deleted:
            self.app.log(f"Deleted older version: {name}")
        for name, why in failed:
            self.app.log(f"Not deleted: {name} ({why})")
        self.app.refresh_scan()
        if deleted and core.file_info(os.path.join(folder, core.LIST_BASENAME + ".html")):
            write_inventory(folder, self.app.entries, self.app.chosen())
        if failed:
            messagebox.showwarning("Older versions", "Some files were not deleted:\n\n"
                                   + "\n".join(f"• {n}: {why}" for n, why in failed), parent=self)
        self.found, self.ticked = core.find_older(folder, self.app.entries, self.app.chosen()), set()
        if self.found:
            self.show()
        else:
            self.destroy()


def self_test(report: str) -> int:
    """`--self-test FILE`: used by the automatic builds to prove that a packaged app really works.
    Opens the window with empty settings, fills the table, makes one HTTPS request, then quits."""
    import platform
    import tempfile
    import traceback
    import urllib.request
    with tempfile.TemporaryDirectory() as tmp:
        core.config_dir = lambda: tmp
        core.DEFAULT_CONFIG["folder"] = tmp
        try:
            app = App()
            app.view_var.set("all")
            app.fill_table()
            app.update()
            rows = len(app.tree.get_children())
            size = f"{app.winfo_width()}x{app.winfo_height()}"
            tk_version = app.tk.call("info", "patchlevel")
            app.destroy()
            with urllib.request.urlopen("https://github.com/", timeout=30) as r:
                status = r.status
            ok = rows > 5 and status == 200
            text = (f"{'OK' if ok else 'FAILED'}: {core.APP_NAME} {core.APP_VERSION} on {core.current_platform()} "
                    f"({platform.platform()}), Python {platform.python_version()}, Tk {tk_version}, "
                    f"window {size}, {rows} programs, HTTPS {status}")
        except Exception:
            ok, text = False, "FAILED\n" + traceback.format_exc()
    with open(report, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    return 0 if ok else 1


def main():
    core.use_system_certificates()
    if len(sys.argv) == 3 and sys.argv[1] == "--self-test":
        sys.exit(self_test(sys.argv[2]))
    App().mainloop()
