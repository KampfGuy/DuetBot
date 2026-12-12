#!/usr/bin/env python3
"""Beacon - quick search for apps, files, settings and maths.

Bound to Super+Space and Alt+F2. Running it again toggles the window.
"""

import ast
import math
import operator
import os
import sys
import threading
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import halcyon_ui as hui  # noqa: E402
from halcyon_ui import Gdk, Gio, GLib, Gtk  # noqa: E402

WIDTH, HEIGHT = 680, 460
MAX_FILES = 20000

SYSTEM_ACTIONS = [
    ("Lock Screen", "system-lock-screen", ["xflock4"], "lock"),
    ("Log Out", "system-log-out", ["xfce4-session-logout", "--logout"], "logout sign out"),
    ("Restart", "system-reboot", ["xfce4-session-logout", "--reboot"], "reboot restart"),
    ("Shut Down", "system-shutdown", ["xfce4-session-logout", "--halt"], "shutdown power off"),
    ("Sleep", "system-suspend", ["xfce4-session-logout", "--suspend"], "sleep suspend"),
    ("Settings", "preferences-system", ["halcyon-settings"], "settings preferences control panel"),
    ("Task Manager", "utilities-system-monitor", ["halcyon-activity"], "task manager activity monitor processes"),
    ("Empty Trash", "user-trash-full", ["gio", "trash", "--empty"], "trash bin recycle"),
]

_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv, ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}
_FUNCS = {k: getattr(math, k) for k in ("sqrt", "sin", "cos", "tan", "log",
                                        "log10", "exp", "floor", "ceil")}
_FUNCS["abs"] = abs
_FUNCS["round"] = round
_CONSTS = {"pi": math.pi, "e": math.e}


def safe_eval(expr):
    """Evaluate a maths expression without exec'ing arbitrary code."""
    expr = expr.replace("^", "**").replace("×", "*").replace("÷", "/")

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 1000:
                raise ValueError("too large")
            return _OPS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.operand))
        if isinstance(node, ast.Name) and node.id in _CONSTS:
            return _CONSTS[node.id]
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in _FUNCS and len(node.args) == 1):
            return _FUNCS[node.func.id](ev(node.args[0]))
        raise ValueError("unsupported")

    return ev(ast.parse(expr, mode="eval"))


def score(query, text):
    """Simple fuzzy match score: higher is better, 0 means no match."""
    text = text.lower()
    if text.startswith(query):
        return 100 - len(text) * 0.01
    if any(w.startswith(query) for w in text.split()):
        return 80
    if query in text:
        return 60
    # subsequence match (e.g. "gmh" -> "Game Hub")
    pos = 0
    for ch in query:
        pos = text.find(ch, pos)
        if pos < 0:
            return 0
        pos += 1
    return 20


class FileIndex:
    def __init__(self):
        self.paths = []
        self.ready = False
        threading.Thread(target=self._scan, daemon=True).start()

    def _scan(self):
        home = os.path.expanduser("~")
        found = []
        for root, dirs, files in os.walk(home):
            depth = root[len(home):].count(os.sep)
            dirs[:] = [d for d in dirs if not d.startswith(".")
                       and d not in ("node_modules", "__pycache__")
                       and depth < 6]
            for name in dirs + files:
                if not name.startswith("."):
                    found.append(os.path.join(root, name))
            if len(found) > MAX_FILES:
                break
        self.paths = found
        self.ready = True

    def search(self, query, limit=6):
        hits = []
        for p in self.paths:
            s = score(query, os.path.basename(p))
            if s >= 60:
                hits.append((s, p))
        hits.sort(key=lambda h: (-h[0], len(h[1])))
        return [p for _, p in hits[:limit]]


class Beacon(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="os.halcyon.Beacon")
        self.win = None
        self.preload = "--preload" in sys.argv

    def do_startup(self):
        Gtk.Application.do_startup(self)
        hui.init_app("halcyon-beacon", "Beacon")
        self.apps = hui.all_apps()
        self.files = FileIndex()

    def do_activate(self):
        if self.preload:
            self.preload = False  # started hidden at login
            return
        if self.win is not None and self.win.get_visible():
            self.win.hide()
            return
        if self.win is None:
            self.build()
        self.apps = hui.all_apps()
        self.entry.set_text("")
        self.update()
        hui.place_popup(self.win, WIDTH, HEIGHT, "top-center")
        self.win.show_all()
        self.win.present_with_time(Gdk.CURRENT_TIME)
        self.entry.grab_focus()

    def build(self):
        self.win = hui.make_popup_window(self, WIDTH, 80)
        self.win.set_title("Beacon")
        self.win.connect("focus-out-event", lambda *_: self.win.hide())
        self.win.connect("key-press-event", self.on_key)
        self.win.connect("delete-event", lambda *_: self.win.hide() or True)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_margin_top(10)
        box.set_margin_bottom(10)
        box.set_margin_start(10)
        box.set_margin_end(10)
        self.win.add(box)

        self.entry = Gtk.SearchEntry(placeholder_text="Beacon Search")
        self.entry.get_style_context().add_class("hc-big-entry")
        self.entry.connect("search-changed", lambda *_: self.update())
        self.entry.connect("activate", lambda *_: self.activate_selected())
        box.pack_start(self.entry, False, False, 0)

        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_min_content_height(0)
        self.scroll.set_max_content_height(HEIGHT - 90)
        self.scroll.set_propagate_natural_height(True)
        self.results = Gtk.ListBox()
        self.results.get_style_context().add_class("hc-result")
        self.results.set_header_func(self.header)
        self.results.connect("row-activated", lambda _l, r: self.fire(r))
        self.scroll.add(self.results)
        box.pack_start(self.scroll, True, True, 0)

    def header(self, row, before):
        if before is None or before.group != row.group:
            lbl = Gtk.Label(label=row.group, xalign=0)
            lbl.get_style_context().add_class("hc-sidebar-title")
            row.set_header(lbl)
        else:
            row.set_header(None)

    def add_row(self, group, icon, title, subtitle, action):
        row = Gtk.ListBoxRow()
        row.group = group
        row.action = action
        hb = Gtk.Box(spacing=10)
        hb.pack_start(hui.icon_widget(icon, 32), False, False, 0)
        vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        t = Gtk.Label(label=title, xalign=0, ellipsize=3)
        vb.pack_start(t, False, False, 0)
        if subtitle:
            s = Gtk.Label(label=subtitle, xalign=0, ellipsize=1)
            s.get_style_context().add_class("hc-subtle")
            vb.pack_start(s, False, False, 0)
        hb.pack_start(vb, True, True, 0)
        row.add(hb)
        self.results.add(row)

    def update(self):
        for child in self.results.get_children():
            self.results.remove(child)
        q = self.entry.get_text().strip()
        ql = q.lower()
        if not q:
            self.scroll.set_min_content_height(0)
            self.scroll.hide()
            self.win.resize(WIDTH, 80)
            return

        try:
            value = safe_eval(q)
            if isinstance(value, float) and value.is_integer():
                value = int(value)
            if isinstance(value, float):
                value = round(value, 10)
            if str(value) != q:
                self.add_row("Calculator", "accessories-calculator",
                             f"= {value}", "Press Enter to copy",
                             ("copy", str(value)))
        except (ValueError, SyntaxError, ZeroDivisionError, OverflowError,
                TypeError):
            pass

        ranked = []
        for app in self.apps:
            keywords = " ".join(app.get_keywords() or []) \
                if hasattr(app, "get_keywords") else ""
            s = max(score(ql, app.get_display_name()),
                    score(ql, keywords) * 0.5 if keywords else 0)
            if s:
                ranked.append((s, app))
        ranked.sort(key=lambda r: -r[0])
        for _, app in ranked[:7]:
            self.add_row("Applications", app.get_icon(), app.get_display_name(),
                         app.get_description() or "", ("app", app))

        for name, icon, argv, kw in SYSTEM_ACTIONS:
            if score(ql, name) >= 60 or any(k.startswith(ql) for k in kw.split()):
                self.add_row("System", icon, name, "", ("spawn", argv))

        if self.files.ready and len(ql) >= 2:
            for path in self.files.search(ql):
                gfile = Gio.File.new_for_path(path)
                try:
                    icon = gfile.query_info("standard::icon", 0, None).get_icon()
                except GLib.Error:
                    icon = "text-x-generic"
                home = os.path.expanduser("~")
                where = os.path.dirname(path).replace(home, "~", 1)
                self.add_row("Files", icon, os.path.basename(path), where,
                             ("file", path))

        self.add_row("Web", "web-browser", f"Search the web for “{q}”", "",
                     ("web", q))

        self.results.show_all()
        self.scroll.show()
        first = self.results.get_row_at_index(0)
        if first:
            self.results.select_row(first)
        _min, natural = self.results.get_preferred_height()
        self.scroll.set_min_content_height(min(natural, HEIGHT - 90))
        self.win.resize(WIDTH, 80)

    def on_key(self, _w, event):
        key = event.keyval
        if key == Gdk.KEY_Escape:
            self.win.hide()
            return True
        if key in (Gdk.KEY_Down, Gdk.KEY_Up):
            row = self.results.get_selected_row()
            idx = row.get_index() if row else -1
            idx += 1 if key == Gdk.KEY_Down else -1
            nxt = self.results.get_row_at_index(max(0, idx))
            if nxt:
                self.results.select_row(nxt)
                nxt.grab_focus()
                self.entry.grab_focus_without_selecting()
            return True
        return False

    def activate_selected(self):
        row = self.results.get_selected_row()
        if row:
            self.fire(row)

    def fire(self, row):
        kind, data = row.action
        if kind == "app":
            hui.launch_app(data)
        elif kind == "spawn":
            hui.spawn(data)
        elif kind == "file":
            Gio.AppInfo.launch_default_for_uri(
                Gio.File.new_for_path(data).get_uri(), None)
        elif kind == "web":
            url = "https://duckduckgo.com/?q=" + urllib.parse.quote(data)
            Gio.AppInfo.launch_default_for_uri(url, None)
        elif kind == "copy":
            cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            cb.set_text(data, -1)
            cb.store()
        self.win.hide()


if __name__ == "__main__":
    app = Beacon()
    app.hold()  # stay resident so the next shortcut press opens instantly
    sys.exit(app.run([a for a in sys.argv if a != "--preload"]))
