#!/usr/bin/env python3
"""Halcyon Activity - processes, live performance graphs and startup apps.

Opens with Ctrl+Shift+Esc, like the Windows Task Manager.
"""

import collections
import configparser
import glob
import os
import signal
import sys

import psutil

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import halcyon_ui as hui  # noqa: E402
from halcyon_ui import GLib, Gtk  # noqa: E402
from gi.repository import GObject  # noqa: E402

HISTORY = 60
INTERVAL_MS = 1500


class Graph(Gtk.DrawingArea):
    """Scrolling line graph of the last HISTORY samples (0..max_value)."""

    def __init__(self, rgb, max_value=100.0, height=150):
        super().__init__()
        self.rgb = rgb
        self.max_value = max_value
        self.auto_scale = max_value is None
        self.data = collections.deque([0.0] * HISTORY, maxlen=HISTORY)
        self.set_size_request(-1, height)
        self.connect("draw", self.on_draw)

    def push(self, value):
        self.data.append(value)
        self.queue_draw()

    def on_draw(self, widget, cr):
        w = widget.get_allocated_width()
        h = widget.get_allocated_height()
        r, g, b = self.rgb
        top = max(self.data) * 1.2 if self.auto_scale else self.max_value
        top = top or 1.0
        cr.set_source_rgba(r, g, b, 0.06)
        cr.rectangle(0, 0, w, h)
        cr.fill()
        cr.set_source_rgba(0.5, 0.5, 0.5, 0.18)
        cr.set_line_width(1)
        for i in range(1, 4):
            cr.move_to(0, h * i / 4)
            cr.line_to(w, h * i / 4)
        cr.stroke()
        step = w / (HISTORY - 1)
        pts = [(i * step, h - min(v / top, 1.0) * (h - 2))
               for i, v in enumerate(self.data)]
        cr.move_to(0, h)
        for x, y in pts:
            cr.line_to(x, y)
        cr.line_to(w, h)
        cr.close_path()
        cr.set_source_rgba(r, g, b, 0.25)
        cr.fill()
        cr.move_to(*pts[0])
        for x, y in pts[1:]:
            cr.line_to(x, y)
        cr.set_source_rgba(r, g, b, 1)
        cr.set_line_width(2)
        cr.stroke()
        cr.set_source_rgba(r, g, b, 0.6)
        cr.rectangle(0.5, 0.5, w - 1, h - 1)
        cr.set_line_width(1)
        cr.stroke()
        return False


class ActivityWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Activity")
        self.set_default_size(900, 600)
        self.set_icon_name("utilities-system-monitor")
        hb = Gtk.HeaderBar(show_close_button=True)
        self.set_titlebar(hb)
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        switcher = Gtk.StackSwitcher(stack=self.stack)
        hb.set_custom_title(switcher)

        self.search = Gtk.SearchEntry(placeholder_text="Filter processes")
        self.search.connect("search-changed", lambda *_: self.pfilter.refilter())
        hb.pack_end(self.search)

        self.add(self.stack)
        self.stack.add_titled(self.build_processes(), "processes", "Processes")
        self.stack.add_titled(self.build_performance(), "performance",
                              "Performance")
        self.stack.add_titled(self.build_startup(), "startup", "Startup Apps")
        self.stack.connect("notify::visible-child-name",
                           lambda *_: self.search.set_visible(
                               self.stack.get_visible_child_name() == "processes"))

        psutil.cpu_percent(percpu=False)
        self.last_net = psutil.net_io_counters()
        self.last_disk = psutil.disk_io_counters()
        self.tick()
        self.timer = GLib.timeout_add(INTERVAL_MS, self.tick)
        self.connect("destroy", lambda *_: GLib.source_remove(self.timer))

    # -------------------------------------------------------- processes
    def build_processes(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        # pid, name, cpu, mem bytes, user, icon
        self.pstore = Gtk.ListStore(int, str, float, GObject.TYPE_INT64, str, str)
        self.pfilter = self.pstore.filter_new()
        self.pfilter.set_visible_func(self._pvisible)
        sort = Gtk.TreeModelSort(model=self.pfilter)
        sort.set_sort_column_id(2, Gtk.SortType.DESCENDING)
        self.tree = Gtk.TreeView(model=sort)
        self.tree.set_search_column(1)

        col = Gtk.TreeViewColumn("Name")
        pix = Gtk.CellRendererPixbuf()
        txt = Gtk.CellRendererText(ellipsize=3)
        col.pack_start(pix, False)
        col.pack_start(txt, True)
        col.add_attribute(pix, "icon-name", 5)
        col.add_attribute(txt, "text", 1)
        col.set_expand(True)
        col.set_sort_column_id(1)
        self.tree.append_column(col)

        def num_col(title, idx, fmt):
            r = Gtk.CellRendererText(xalign=1)
            c = Gtk.TreeViewColumn(title, r)
            c.set_cell_data_func(r, lambda _c, cell, m, it, _d:
                                 cell.set_property("text", fmt(m[it][idx])))
            c.set_sort_column_id(idx)
            c.set_min_width(90)
            self.tree.append_column(c)
        num_col("CPU", 2, lambda v: f"{v:.1f} %")
        num_col("Memory", 3, hui.human_size)
        num_col("PID", 0, str)
        r = Gtk.CellRendererText()
        c = Gtk.TreeViewColumn("User", r, text=4)
        c.set_sort_column_id(4)
        self.tree.append_column(c)

        scroll = Gtk.ScrolledWindow()
        scroll.add(self.tree)
        box.pack_start(scroll, True, True, 0)

        bar = Gtk.Box(spacing=8)
        for side in ("top", "bottom", "start", "end"):
            getattr(bar, f"set_margin_{side}")(8)
        self.summary = Gtk.Label(xalign=0)
        self.summary.get_style_context().add_class("hc-subtle")
        bar.pack_start(self.summary, True, True, 0)
        kill = Gtk.Button(label="Force Quit")
        kill.connect("clicked", lambda *_: self.signal_selected(signal.SIGKILL))
        bar.pack_end(kill, False, False, 0)
        end = Gtk.Button(label="End Task")
        end.get_style_context().add_class("destructive-action")
        end.connect("clicked", lambda *_: self.signal_selected(signal.SIGTERM))
        bar.pack_end(end, False, False, 0)
        box.pack_end(bar, False, False, 0)
        self.proc_cache = {}
        return box

    def _pvisible(self, model, it, _d):
        q = self.search.get_text().strip().lower()
        return not q or q in model[it][1].lower() or q == str(model[it][0])

    def signal_selected(self, sig):
        model, it = self.tree.get_selection().get_selected()
        if it is None:
            return
        pid, name = model[it][0], model[it][1]
        if sig == signal.SIGKILL:
            dlg = Gtk.MessageDialog(transient_for=self, modal=True,
                                    message_type=Gtk.MessageType.WARNING,
                                    buttons=Gtk.ButtonsType.OK_CANCEL,
                                    text=f"Force quit “{name}”?")
            dlg.format_secondary_text("Unsaved work in this app will be lost.")
            ok = dlg.run() == Gtk.ResponseType.OK
            dlg.destroy()
            if not ok:
                return
        try:
            os.kill(pid, sig)
        except OSError as err:
            hui.show_error(self, "Couldn't end the task", err.strerror or str(err))

    def refresh_processes(self):
        seen = {}
        me = os.getuid()
        for proc in psutil.process_iter(["pid", "name", "username",
                                         "memory_info", "uids"]):
            info = proc.info
            pid = info["pid"]
            cached = self.proc_cache.get(pid)
            if cached is None:
                cached = proc
                cached.cpu_percent(None)
            try:
                cpu = cached.cpu_percent(None) / psutil.cpu_count()
            except psutil.Error:
                continue
            mem = info["memory_info"].rss if info["memory_info"] else 0
            icon = "application-x-executable" if info["uids"] and \
                info["uids"].real == me else "system-run"
            seen[pid] = (cached, info["name"] or "?", cpu, mem,
                         info["username"] or "", icon)
        self.proc_cache = {pid: v[0] for pid, v in seen.items()}

        it = self.pstore.get_iter_first()
        while it is not None:
            pid = self.pstore[it][0]
            if pid in seen:
                _, name, cpu, mem, user, icon = seen.pop(pid)
                self.pstore.set(it, [2, 3], [cpu, mem])
                it = self.pstore.iter_next(it)
            else:
                if not self.pstore.remove(it):
                    it = None
        for pid, (_, name, cpu, mem, user, icon) in seen.items():
            self.pstore.append([pid, name, cpu, mem, user, icon])
        self.summary.set_text(f"{len(self.pstore)} processes")

    # ------------------------------------------------------ performance
    def build_performance(self):
        grid = Gtk.Grid(column_spacing=18, row_spacing=10, column_homogeneous=True)
        for side in ("top", "bottom", "start", "end"):
            getattr(grid, f"set_margin_{side}")(18)
        self.graphs = {}
        self.labels = {}
        specs = [("cpu", "CPU", (0.20, 0.47, 0.96), 100.0),
                 ("mem", "Memory", (0.56, 0.36, 0.97), 100.0),
                 ("net", "Network", (0.23, 0.66, 0.34), None),
                 ("disk", "Disk", (0.94, 0.39, 0.24), None)]
        for i, (key, title, rgb, mx) in enumerate(specs):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            head = Gtk.Box()
            t = Gtk.Label(xalign=0)
            t.set_markup(f"<b>{title}</b>")
            head.pack_start(t, True, True, 0)
            val = Gtk.Label(xalign=1)
            val.get_style_context().add_class("hc-subtle")
            head.pack_end(val, False, False, 0)
            box.pack_start(head, False, False, 0)
            g = Graph(rgb, mx)
            box.pack_start(g, True, True, 0)
            grid.attach(box, i % 2, i // 2, 1, 1)
            self.graphs[key] = g
            self.labels[key] = val
        cpu = Gtk.Label(xalign=0, label=f"{psutil.cpu_count(logical=False) or '?'}"
                        f" cores, {psutil.cpu_count()} threads")
        cpu.get_style_context().add_class("hc-subtle")
        grid.attach(cpu, 0, 2, 2, 1)
        return grid

    def refresh_performance(self):
        cpu = psutil.cpu_percent(None)
        self.graphs["cpu"].push(cpu)
        self.labels["cpu"].set_text(f"{cpu:.0f} %")
        vm = psutil.virtual_memory()
        self.graphs["mem"].push(vm.percent)
        self.labels["mem"].set_text(f"{hui.human_size(vm.used)} of "
                                    f"{hui.human_size(vm.total)}")
        secs = INTERVAL_MS / 1000
        net = psutil.net_io_counters()
        rate = (net.bytes_recv + net.bytes_sent - self.last_net.bytes_recv
                - self.last_net.bytes_sent) / secs
        self.last_net = net
        self.graphs["net"].push(rate)
        self.labels["net"].set_text(f"{hui.human_size(rate)}/s")
        disk = psutil.disk_io_counters()
        if disk and self.last_disk:
            drate = (disk.read_bytes + disk.write_bytes - self.last_disk.read_bytes
                     - self.last_disk.write_bytes) / secs
            self.last_disk = disk
            self.graphs["disk"].push(drate)
            self.labels["disk"].set_text(f"{hui.human_size(drate)}/s")

    def tick(self):
        if self.stack.get_visible_child_name() == "processes":
            self.refresh_processes()
        self.refresh_performance()
        return True

    # ---------------------------------------------------------- startup
    def build_startup(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{side}")(18)
        hint = Gtk.Label(xalign=0, label="Apps that start when you log in.")
        hint.get_style_context().add_class("hc-subtle")
        box.pack_start(hint, False, False, 0)
        lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        lb.get_style_context().add_class("frame")
        user_dir = os.path.join(GLib.get_user_config_dir(), "autostart")
        entries = {}
        for d in reversed([user_dir] + [os.path.join(x, "autostart")
                                        for x in GLib.get_system_config_dirs()]):
            for path in glob.glob(os.path.join(d, "*.desktop")):
                entries[os.path.basename(path)] = path
        for fname, path in sorted(entries.items()):
            cp = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                cp.read(path, encoding="utf-8")
                sec = cp["Desktop Entry"]
            except (configparser.Error, KeyError, UnicodeDecodeError):
                continue
            only = sec.get("OnlyShowIn", "")
            if only and "XFCE" not in only:
                continue
            hidden = sec.get("Hidden", "false").lower() == "true"
            row = Gtk.Box(spacing=10, margin=8)
            row.pack_start(hui.icon_widget(sec.get("Icon", "system-run"), 24),
                           False, False, 0)
            vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            vb.pack_start(Gtk.Label(label=sec.get("Name", fname), xalign=0),
                          False, False, 0)
            sub = Gtk.Label(label=sec.get("Comment", ""), xalign=0, ellipsize=3)
            sub.get_style_context().add_class("hc-subtle")
            vb.pack_start(sub, False, False, 0)
            row.pack_start(vb, True, True, 0)
            sw = Gtk.Switch(active=not hidden, valign=Gtk.Align.CENTER)
            sw.connect("notify::active", self.on_startup_toggle, fname, path,
                       user_dir)
            row.pack_end(sw, False, False, 0)
            lb.add(row)
        scroll = Gtk.ScrolledWindow()
        scroll.add(lb)
        box.pack_start(scroll, True, True, 0)
        return box

    @staticmethod
    def on_startup_toggle(sw, _p, fname, path, user_dir):
        os.makedirs(user_dir, exist_ok=True)
        target = os.path.join(user_dir, fname)
        try:
            text = open(path, encoding="utf-8").read()
        except OSError:
            return
        lines = [l for l in text.splitlines() if not l.startswith("Hidden=")]
        out = []
        for line in lines:
            out.append(line)
            if line.strip() == "[Desktop Entry]":
                out.append("Hidden=" + ("false" if sw.get_active() else "true"))
        with open(target, "w", encoding="utf-8") as fh:
            fh.write("\n".join(out) + "\n")


class ActivityApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="os.halcyon.Activity")

    def do_startup(self):
        Gtk.Application.do_startup(self)
        hui.init_app("halcyon-activity", "Activity")

    def do_activate(self):
        win = self.get_active_window() or ActivityWindow(self)
        win.show_all()
        win.present()


if __name__ == "__main__":
    sys.exit(ActivityApp().run(sys.argv))
