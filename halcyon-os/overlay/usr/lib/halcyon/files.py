#!/usr/bin/env python3
"""Halcyon Files - a file manager with a Finder-style sidebar and an
Explorer-style editable address bar."""

import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import halcyon_ui as hui  # noqa: E402
from halcyon_ui import Gdk, Gio, GLib, Gtk  # noqa: E402
from gi.repository import GObject  # noqa: E402

ATTRS = ("standard::name,standard::display-name,standard::type,"
         "standard::icon,standard::size,standard::is-hidden,"
         "standard::content-type,time::modified,standard::target-uri")

COL_ICON, COL_NAME, COL_URI, COL_ISDIR, COL_SIZE, COL_MTIME, COL_KIND, \
    COL_SMALL, COL_HIDDEN = range(9)

clipboard = {"uris": [], "cut": False}


def xdg_dir(kind, fallback):
    path = GLib.get_user_special_dir(kind)
    return path or os.path.expanduser(fallback)


class FilesWindow(Gtk.ApplicationWindow):
    def __init__(self, app, start_uri=None):
        super().__init__(application=app, title="Files")
        self.set_default_size(1040, 640)
        self.set_icon_name("system-file-manager")
        self.history = []
        self.future = []
        self.current = None
        self.monitor = None
        self.refresh_pending = False
        self.show_hidden = False
        self.icon_theme = Gtk.IconTheme.get_default()

        self._build_header()
        self._build_body()
        self._build_actions()
        self.navigate(start_uri or Gio.File.new_for_path(
            os.path.expanduser("~")).get_uri(), remember=False)

    # ------------------------------------------------------------- layout
    def _build_header(self):
        hb = Gtk.HeaderBar(show_close_button=True)
        self.set_titlebar(hb)

        nav = Gtk.Box(spacing=0)
        nav.get_style_context().add_class("linked")
        self.back_btn = Gtk.Button.new_from_icon_name("go-previous-symbolic",
                                                      Gtk.IconSize.BUTTON)
        self.fwd_btn = Gtk.Button.new_from_icon_name("go-next-symbolic",
                                                     Gtk.IconSize.BUTTON)
        self.back_btn.set_tooltip_text("Back (Alt+Left)")
        self.fwd_btn.set_tooltip_text("Forward (Alt+Right)")
        self.back_btn.connect("clicked", lambda *_: self.go_back())
        self.fwd_btn.connect("clicked", lambda *_: self.go_forward())
        nav.add(self.back_btn)
        nav.add(self.fwd_btn)
        hb.pack_start(nav)

        up = Gtk.Button.new_from_icon_name("go-up-symbolic",
                                           Gtk.IconSize.BUTTON)
        up.set_tooltip_text("Enclosing folder")
        up.connect("clicked", lambda *_: self.go_up())
        hb.pack_start(up)

        # Explorer-style address bar: shows the path, editable on click.
        self.address = Gtk.Entry()
        self.address.set_width_chars(46)
        self.address.set_icon_from_icon_name(Gtk.EntryIconPosition.PRIMARY,
                                             "folder-symbolic")
        self.address.connect("activate", self.on_address)
        hb.set_custom_title(self.address)

        menu_btn = Gtk.MenuButton()
        menu_btn.add(Gtk.Image.new_from_icon_name("open-menu-symbolic",
                                                  Gtk.IconSize.BUTTON))
        menu = Gio.Menu()
        menu.append("New Window", "win.new-window")
        menu.append("New Folder", "win.new-folder")
        menu.append("Paste", "win.paste")
        menu.append("Open Terminal Here", "win.terminal")
        menu.append("Show Hidden Files", "win.hidden")
        menu.append("Empty Trash", "win.empty-trash")
        menu_btn.set_menu_model(menu)
        hb.pack_end(menu_btn)

        self.search = Gtk.SearchEntry(placeholder_text="Search")
        self.search.set_width_chars(16)
        self.search.connect("search-changed", lambda *_: self.filter.refilter())
        hb.pack_end(self.search)

        views = Gtk.Box()
        views.get_style_context().add_class("linked")
        self.grid_btn = Gtk.RadioButton()
        self.grid_btn.set_mode(False)
        self.grid_btn.add(Gtk.Image.new_from_icon_name(
            "view-grid-symbolic", Gtk.IconSize.BUTTON))
        self.list_btn = Gtk.RadioButton(group=self.grid_btn)
        self.list_btn.set_mode(False)
        self.list_btn.add(Gtk.Image.new_from_icon_name(
            "view-list-symbolic", Gtk.IconSize.BUTTON))
        self.grid_btn.connect("toggled", self.on_view_toggled)
        views.add(self.grid_btn)
        views.add(self.list_btn)
        hb.pack_end(views)

    def _build_body(self):
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_position(210)
        self.add(paned)

        # Sidebar
        side_scroll = Gtk.ScrolledWindow()
        side_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.sidebar = Gtk.ListBox()
        self.sidebar.get_style_context().add_class("hc-sidebar")
        self.sidebar.set_header_func(self._sidebar_header)
        self.sidebar.connect("row-activated", self.on_sidebar)
        side_scroll.add(self.sidebar)
        side_scroll.get_style_context().add_class("hc-sidebar")
        paned.pack1(side_scroll, False, False)
        self.volume_monitor = Gio.VolumeMonitor.get()
        for sig in ("mount-added", "mount-removed", "mount-changed"):
            self.volume_monitor.connect(sig, lambda *_: self.fill_sidebar())
        self.fill_sidebar()

        # Content
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        paned.pack2(right, True, False)

        self.store = Gtk.ListStore(object, str, str, bool, GObject.TYPE_INT64,
                                   GObject.TYPE_INT64, str, object, bool)
        self.filter = self.store.filter_new()
        self.filter.set_visible_func(self._visible)
        self.sorted = Gtk.TreeModelSort(model=self.filter)
        self.sorted.set_default_sort_func(self._sort_default)

        self.stack = Gtk.Stack()
        right.pack_start(self.stack, True, True, 0)

        icon_scroll = Gtk.ScrolledWindow()
        self.iconview = Gtk.IconView(model=self.sorted)
        self.iconview.set_pixbuf_column(COL_ICON)
        self.iconview.set_text_column(COL_NAME)
        self.iconview.set_item_width(96)
        self.iconview.set_selection_mode(Gtk.SelectionMode.MULTIPLE)
        self.iconview.connect("item-activated",
                              lambda v, p: self.open_path(p))
        self.iconview.connect("button-press-event", self.on_button)
        self.iconview.connect("selection-changed", lambda *_: self.update_status())
        icon_scroll.add(self.iconview)
        self.stack.add_named(icon_scroll, "grid")

        list_scroll = Gtk.ScrolledWindow()
        self.treeview = Gtk.TreeView(model=self.sorted)
        self.treeview.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        col = Gtk.TreeViewColumn("Name")
        pix = Gtk.CellRendererPixbuf()
        txt = Gtk.CellRendererText(ellipsize=3)
        col.pack_start(pix, False)
        col.pack_start(txt, True)
        col.add_attribute(pix, "pixbuf", COL_SMALL)
        col.add_attribute(txt, "text", COL_NAME)
        col.set_expand(True)
        col.set_sort_column_id(COL_NAME)
        self.treeview.append_column(col)
        for title, cid, fn in (("Date Modified", COL_MTIME, self._fmt_time),
                               ("Size", COL_SIZE, self._fmt_size),
                               ("Kind", COL_KIND, None)):
            r = Gtk.CellRendererText()
            c = Gtk.TreeViewColumn(title, r)
            if fn:
                c.set_cell_data_func(r, fn)
            else:
                c.add_attribute(r, "text", cid)
            c.set_sort_column_id(cid)
            c.set_resizable(True)
            self.treeview.append_column(c)
        self.treeview.connect("row-activated",
                              lambda v, p, c: self.open_path(p))
        self.treeview.connect("button-press-event", self.on_button)
        self.treeview.get_selection().connect("changed",
                                              lambda *_: self.update_status())
        list_scroll.add(self.treeview)
        self.stack.add_named(list_scroll, "list")

        self.status = Gtk.Label(xalign=0)
        self.status.get_style_context().add_class("hc-subtle")
        self.status.set_margin_start(12)
        self.status.set_margin_top(4)
        self.status.set_margin_bottom(4)
        right.pack_end(self.status, False, False, 0)
        right.pack_end(Gtk.Separator(), False, False, 0)

    def _build_actions(self):
        def add(name, cb, accels=()):
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", lambda *_: cb())
            self.add_action(act)
            if accels:
                self.get_application().set_accels_for_action("win." + name,
                                                             list(accels))
        add("new-window", lambda: FilesWindow(self.get_application(),
                                              self.current.get_uri()).show_all(),
            ["<Primary>n"])
        add("new-folder", self.new_folder, ["<Primary><Shift>n"])
        add("copy", lambda: self.copy(False), ["<Primary>c"])
        add("cut", lambda: self.copy(True), ["<Primary>x"])
        add("paste", self.paste, ["<Primary>v"])
        add("trash", self.trash_selected, ["Delete"])
        add("rename", self.rename_selected, ["F2"])
        add("back", self.go_back, ["<Alt>Left", "BackSpace"])
        add("forward", self.go_forward, ["<Alt>Right"])
        add("up", self.go_up, ["<Alt>Up"])
        add("address", self.address.grab_focus, ["<Primary>l"])
        add("find", self.search.grab_focus, ["<Primary>f"])
        add("reload", self.reload, ["F5", "<Primary>r"])
        add("select-all", self.select_all, ["<Primary>a"])
        add("terminal", self.open_terminal)
        add("empty-trash", self.empty_trash)
        hidden = Gio.SimpleAction.new_stateful("hidden", None,
                                               GLib.Variant.new_boolean(False))
        hidden.connect("change-state", self.on_hidden)
        self.add_action(hidden)
        self.get_application().set_accels_for_action("win.hidden",
                                                      ["<Primary>h"])

    # ------------------------------------------------------------ sidebar
    def fill_sidebar(self):
        for child in self.sidebar.get_children():
            self.sidebar.remove(child)
        home = os.path.expanduser("~")
        places = [
            ("Favorites", "user-home", "Home", home),
            ("Favorites", "user-desktop",
             "Desktop", xdg_dir(GLib.UserDirectory.DIRECTORY_DESKTOP, "~/Desktop")),
            ("Favorites", "folder-documents",
             "Documents", xdg_dir(GLib.UserDirectory.DIRECTORY_DOCUMENTS, "~/Documents")),
            ("Favorites", "folder-download",
             "Downloads", xdg_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD, "~/Downloads")),
            ("Favorites", "folder-pictures",
             "Pictures", xdg_dir(GLib.UserDirectory.DIRECTORY_PICTURES, "~/Pictures")),
            ("Favorites", "folder-music",
             "Music", xdg_dir(GLib.UserDirectory.DIRECTORY_MUSIC, "~/Music")),
            ("Favorites", "folder-videos",
             "Videos", xdg_dir(GLib.UserDirectory.DIRECTORY_VIDEOS, "~/Movies")),
            ("Favorites", "folder-games", "Games",
             os.path.join(home, ".local/share/Steam/steamapps/common")),
            ("Locations", "computer", "This Computer", "/"),
        ]
        for mount in self.volume_monitor.get_mounts():
            if mount.is_shadowed():
                continue
            root = mount.get_root()
            path = root.get_path() or root.get_uri()
            places.append(("Locations", "drive-harddisk", mount.get_name(),
                           path))
        places.append(("Locations", "user-trash", "Trash", "trash:///"))
        for section, icon, name, target in places:
            if "://" not in target and not os.path.isdir(target):
                continue
            row = Gtk.ListBoxRow()
            box = Gtk.Box(spacing=8)
            img = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU)
            box.pack_start(img, False, False, 0)
            box.pack_start(Gtk.Label(label=name, xalign=0), True, True, 0)
            row.add(box)
            row.section = section
            row.target = target if "://" in target else \
                Gio.File.new_for_path(target).get_uri()
            self.sidebar.add(row)
        self.sidebar.show_all()

    def _sidebar_header(self, row, before):
        if before is None or before.section != row.section:
            lbl = Gtk.Label(label=row.section, xalign=0)
            lbl.get_style_context().add_class("hc-sidebar-title")
            row.set_header(lbl)
        else:
            row.set_header(None)

    def on_sidebar(self, _box, row):
        self.navigate(row.target)

    # --------------------------------------------------------- navigation
    def navigate(self, uri, remember=True):
        gfile = Gio.File.new_for_uri(uri) if "://" in uri else \
            Gio.File.new_for_path(os.path.expanduser(uri))
        try:
            info = gfile.query_info("standard::type", 0, None)
        except GLib.Error as err:
            hui.show_error(self, "Can't open location", err.message)
            return
        if info.get_file_type() != Gio.FileType.DIRECTORY:
            self.open_file(gfile)
            return
        if remember and self.current is not None:
            self.history.append(self.current.get_uri())
            self.future.clear()
        self.current = gfile
        self.search.set_text("")
        self.load()
        if self.monitor:
            self.monitor.cancel()
        try:
            self.monitor = gfile.monitor_directory(Gio.FileMonitorFlags.NONE,
                                                   None)
            self.monitor.connect("changed", self.on_dir_changed)
        except GLib.Error:
            self.monitor = None

    def on_dir_changed(self, *_):
        if not self.refresh_pending:
            self.refresh_pending = True
            GLib.timeout_add(300, self._delayed_reload)

    def _delayed_reload(self):
        self.refresh_pending = False
        self.reload()
        return False

    def reload(self):
        if self.current is not None:
            self.load()

    def go_back(self):
        if self.history:
            self.future.append(self.current.get_uri())
            self.navigate(self.history.pop(), remember=False)

    def go_forward(self):
        if self.future:
            self.history.append(self.current.get_uri())
            self.navigate(self.future.pop(), remember=False)

    def go_up(self):
        parent = self.current.get_parent() if self.current else None
        if parent is not None:
            self.navigate(parent.get_uri())

    def on_address(self, entry):
        text = entry.get_text().strip()
        if text:
            self.navigate(text)

    def load(self):
        self.store.clear()
        try:
            enum = self.current.enumerate_children(ATTRS, 0, None)
        except GLib.Error as err:
            hui.show_error(self, "Can't read folder", err.message)
            return
        for info in enum:
            uri = info.get_attribute_string("standard::target-uri") or \
                self.current.get_child(info.get_name()).get_uri()
            is_dir = info.get_file_type() == Gio.FileType.DIRECTORY
            mtime = info.get_attribute_uint64("time::modified")
            ctype = info.get_content_type() or ""
            kind = "Folder" if is_dir else Gio.content_type_get_description(ctype)
            self.store.append([
                self._pixbuf(info.get_icon(), 48), info.get_display_name(),
                uri, is_dir, info.get_size(), mtime, kind,
                self._pixbuf(info.get_icon(), 16),
                info.get_is_hidden() or info.get_name().startswith(".")])
        self.sorted.set_sort_column_id(-1, Gtk.SortType.ASCENDING)
        title = self.current.get_parse_name()
        self.address.set_text(title)
        if self.current.get_uri() == "trash:///":
            self.set_title("Trash")
        else:
            self.set_title(self.current.get_basename() or title)
        self.back_btn.set_sensitive(bool(self.history))
        self.fwd_btn.set_sensitive(bool(self.future))
        self.update_status()

    def _pixbuf(self, gicon, size):
        if gicon is None:
            return None
        info = self.icon_theme.lookup_by_gicon(gicon, size,
                                               Gtk.IconLookupFlags.FORCE_SIZE)
        if info is None:
            info = self.icon_theme.lookup_icon("text-x-generic", size,
                                               Gtk.IconLookupFlags.FORCE_SIZE)
        try:
            return info.load_icon() if info else None
        except GLib.Error:
            return None

    def _visible(self, model, it, _data):
        if not self.show_hidden and model[it][COL_HIDDEN]:
            return False
        query = self.search.get_text().strip().lower()
        return not query or query in model[it][COL_NAME].lower()

    @staticmethod
    def _sort_default(model, a, b, _data):
        ra, rb = model[a], model[b]
        if ra[COL_ISDIR] != rb[COL_ISDIR]:
            return -1 if ra[COL_ISDIR] else 1
        na, nb = ra[COL_NAME].lower(), rb[COL_NAME].lower()
        return (na > nb) - (na < nb)

    @staticmethod
    def _fmt_time(_col, cell, model, it, _data):
        t = model[it][COL_MTIME]
        cell.set_property("text", time.strftime("%d %b %Y, %H:%M",
                                                time.localtime(t)) if t else "")

    @staticmethod
    def _fmt_size(_col, cell, model, it, _data):
        row = model[it]
        cell.set_property("text", "--" if row[COL_ISDIR]
                          else hui.human_size(row[COL_SIZE]))

    def update_status(self):
        count = len(self.sorted)
        sel = len(self.selected_uris())
        text = f"{count} items"
        if sel:
            text = f"{sel} of {count} selected"
        path = self.current.get_path() if self.current else None
        if path:
            try:
                st = os.statvfs(path)
                text += f", {hui.human_size(st.f_bavail * st.f_frsize)} available"
            except OSError:
                pass
        self.status.set_text(text)

    # ----------------------------------------------------------- opening
    def open_path(self, tree_path):
        row = self.sorted[tree_path]
        if row[COL_ISDIR]:
            self.navigate(row[COL_URI])
        else:
            self.open_file(Gio.File.new_for_uri(row[COL_URI]))

    def open_file(self, gfile):
        try:
            Gio.AppInfo.launch_default_for_uri(gfile.get_uri(), None)
        except GLib.Error:
            self.open_with(gfile)

    def open_with(self, gfile):
        dlg = Gtk.AppChooserDialog.new(self, Gtk.DialogFlags.MODAL, gfile)
        if dlg.run() == Gtk.ResponseType.OK:
            info = dlg.get_app_info()
            if info:
                info.launch_uris([gfile.get_uri()], None)
        dlg.destroy()

    # --------------------------------------------------------- selection
    def active_view(self):
        return self.iconview if self.stack.get_visible_child_name() == "grid" \
            else self.treeview

    def selected_uris(self):
        if self.stack.get_visible_child_name() == "grid":
            paths = self.iconview.get_selected_items()
        else:
            _, paths = self.treeview.get_selection().get_selected_rows()
        return [self.sorted[p][COL_URI] for p in paths]

    def select_all(self):
        if self.stack.get_visible_child_name() == "grid":
            self.iconview.select_all()
        else:
            self.treeview.get_selection().select_all()

    def on_view_toggled(self, btn):
        self.stack.set_visible_child_name("grid" if btn.get_active() else "list")

    def on_hidden(self, action, value):
        action.set_state(value)
        self.show_hidden = value.get_boolean()
        self.filter.refilter()
        self.update_status()

    def on_button(self, view, event):
        if event.button != 3:
            return False
        if view is self.iconview:
            path = view.get_path_at_pos(int(event.x), int(event.y))
            if path is not None and not view.path_is_selected(path):
                view.unselect_all()
                view.select_path(path)
            elif path is None:
                view.unselect_all()
        else:
            hit = view.get_path_at_pos(int(event.x), int(event.y))
            sel = view.get_selection()
            if hit and not sel.path_is_selected(hit[0]):
                sel.unselect_all()
                sel.select_path(hit[0])
            elif hit is None:
                sel.unselect_all()
        self.popup_menu(event)
        return True

    def popup_menu(self, event):
        menu = Gtk.Menu()
        uris = self.selected_uris()

        def item(label, cb, sensitive=True):
            mi = Gtk.MenuItem(label=label)
            mi.set_sensitive(sensitive)
            mi.connect("activate", lambda *_: cb())
            menu.append(mi)

        if uris:
            first = Gio.File.new_for_uri(uris[0])
            item("Open", lambda: [self.navigate(u) for u in uris[:1]])
            item("Open With…", lambda: self.open_with(first))
            menu.append(Gtk.SeparatorMenuItem())
            item("Copy", lambda: self.copy(False))
            item("Cut", lambda: self.copy(True))
            item("Rename…", self.rename_selected, len(uris) == 1)
            item("Copy Path", lambda: Gtk.Clipboard.get(
                Gdk.SELECTION_CLIPBOARD).set_text(
                    "\n".join(Gio.File.new_for_uri(u).get_parse_name()
                              for u in uris), -1))
            item("Compress", lambda: self.compress(uris))
            menu.append(Gtk.SeparatorMenuItem())
            item("Move to Trash", self.trash_selected)
            item("Get Info", lambda: self.properties(first))
        else:
            item("New Folder", self.new_folder)
            item("New Text Document", self.new_document)
            item("Paste", self.paste, bool(clipboard["uris"]))
            menu.append(Gtk.SeparatorMenuItem())
            item("Open Terminal Here", self.open_terminal)
            item("Get Info", lambda: self.properties(self.current))
        menu.show_all()
        menu.attach_to_widget(self, None)
        menu.popup_at_pointer(event)

    # ---------------------------------------------------------- actions
    def copy(self, cut):
        uris = self.selected_uris()
        if uris:
            clipboard["uris"] = uris
            clipboard["cut"] = cut
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(
                "\n".join(uris), -1)

    def paste(self):
        dest = self.current.get_path()
        if not clipboard["uris"] or not dest:
            return
        sources = [Gio.File.new_for_uri(u).get_path() for u in clipboard["uris"]]
        sources = [s for s in sources if s]
        cmd = ["mv", "-n", "--"] if clipboard["cut"] else \
            ["cp", "-a", "--backup=numbered", "--"]
        self.run_job(cmd + sources + [dest])
        if clipboard["cut"]:
            clipboard["uris"] = []

    def run_job(self, argv):
        try:
            proc = subprocess.Popen(argv, stderr=subprocess.PIPE, text=True)
        except OSError as err:
            hui.show_error(self, "Operation failed", str(err))
            return

        def poll():
            if proc.poll() is None:
                return True
            if proc.returncode != 0:
                hui.show_error(self, "Operation failed",
                               proc.stderr.read().strip())
            self.reload()
            return False
        GLib.timeout_add(200, poll)

    def compress(self, uris):
        paths = [Gio.File.new_for_uri(u).get_path() for u in uris]
        paths = [p for p in paths if p]
        if not paths:
            return
        base = os.path.basename(paths[0]) if len(paths) == 1 else "Archive"
        target = os.path.join(self.current.get_path(), base + ".zip")
        n = 2
        while os.path.exists(target):
            target = os.path.join(self.current.get_path(), f"{base} {n}.zip")
            n += 1
        names = [os.path.relpath(p, self.current.get_path()) for p in paths]
        self.run_job(["sh", "-c", 'cd "$1" && shift && zip -qr "$@"', "sh",
                      self.current.get_path(), target] + names)

    def trash_selected(self):
        uris = self.selected_uris()
        in_trash = self.current.get_uri().startswith("trash:")
        for uri in uris:
            gfile = Gio.File.new_for_uri(uri)
            try:
                if in_trash:
                    gfile.delete(None)
                else:
                    gfile.trash(None)
            except GLib.Error as err:
                hui.show_error(self, "Couldn't move to Trash", err.message)
                break
        self.reload()

    def empty_trash(self):
        dlg = Gtk.MessageDialog(transient_for=self, modal=True,
                                message_type=Gtk.MessageType.QUESTION,
                                buttons=Gtk.ButtonsType.OK_CANCEL,
                                text="Empty the Trash?")
        dlg.format_secondary_text("Items in the Trash will be deleted "
                                  "permanently.")
        ok = dlg.run() == Gtk.ResponseType.OK
        dlg.destroy()
        if ok:
            hui.run(["gio", "trash", "--empty"], timeout=120)
            self.reload()

    def ask_name(self, title, initial):
        dlg = Gtk.Dialog(title=title, transient_for=self, modal=True)
        dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL,
                        "OK", Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.OK)
        entry = Gtk.Entry(text=initial, activates_default=True)
        box = dlg.get_content_area()
        box.set_margin_start(14)
        box.set_margin_end(14)
        box.set_margin_top(14)
        box.set_spacing(8)
        box.add(Gtk.Label(label=title, xalign=0))
        box.add(entry)
        dlg.show_all()
        stem = initial.rsplit(".", 1)[0] if "." in initial[1:] else initial
        entry.select_region(0, len(stem))
        resp = dlg.run()
        name = entry.get_text().strip()
        dlg.destroy()
        return name if resp == Gtk.ResponseType.OK and name else None

    def _unique_child(self, base):
        name, n = base, 2
        while self.current.get_child(name).query_exists(None):
            name = f"{base} {n}"
            n += 1
        return name

    def new_folder(self):
        name = self.ask_name("New Folder", self._unique_child("untitled folder"))
        if name:
            try:
                self.current.get_child(name).make_directory(None)
            except GLib.Error as err:
                hui.show_error(self, "Couldn't create folder", err.message)
            self.reload()

    def new_document(self):
        name = self.ask_name("New Text Document",
                             self._unique_child("Untitled.txt"))
        if name:
            try:
                self.current.get_child(name).create(Gio.FileCreateFlags.NONE,
                                                    None).close(None)
            except GLib.Error as err:
                hui.show_error(self, "Couldn't create document", err.message)
            self.reload()

    def rename_selected(self):
        uris = self.selected_uris()
        if len(uris) != 1:
            return
        gfile = Gio.File.new_for_uri(uris[0])
        try:
            old = gfile.query_info("standard::display-name", 0,
                                   None).get_display_name()
        except GLib.Error:
            old = gfile.get_basename()
        name = self.ask_name("Rename", old)
        if name and name != old:
            try:
                gfile.set_display_name(name, None)
            except GLib.Error as err:
                hui.show_error(self, "Couldn't rename", err.message)
            self.reload()

    def open_terminal(self):
        path = self.current.get_path() or os.path.expanduser("~")
        for term in ("xfce4-terminal", "x-terminal-emulator"):
            if hui.have(term):
                subprocess.Popen([term], cwd=path, start_new_session=True)
                return

    def properties(self, gfile):
        try:
            info = gfile.query_info("*", 0, None)
        except GLib.Error as err:
            hui.show_error(self, "No information", err.message)
            return
        dlg = Gtk.Dialog(title=f"{info.get_display_name()} Info",
                         transient_for=self)
        dlg.add_button("Close", Gtk.ResponseType.CLOSE)
        grid = Gtk.Grid(column_spacing=14, row_spacing=6, margin=16)
        img = hui.icon_widget(info.get_icon(), 64)
        grid.attach(img, 0, 0, 2, 1)
        size = info.get_size()
        if info.get_file_type() == Gio.FileType.DIRECTORY and gfile.get_path():
            out = hui.run(["du", "-sb", gfile.get_path()], timeout=10)
            if out:
                size = int(out.split()[0])
        mtime = info.get_attribute_uint64("time::modified")
        rows = [
            ("Name", info.get_display_name()),
            ("Kind", Gio.content_type_get_description(
                info.get_content_type() or "")),
            ("Size", hui.human_size(size)),
            ("Where", gfile.get_parent().get_parse_name()
             if gfile.get_parent() else "/"),
            ("Modified", time.strftime("%A, %d %B %Y %H:%M",
                                       time.localtime(mtime)) if mtime else "—"),
            ("Owner", info.get_attribute_string("owner::user") or "—"),
        ]
        for i, (k, v) in enumerate(rows, start=1):
            kl = Gtk.Label(label=k + ":", xalign=1)
            kl.get_style_context().add_class("hc-subtle")
            grid.attach(kl, 0, i, 1, 1)
            grid.attach(Gtk.Label(label=v, xalign=0, selectable=True,
                                  wrap=True, max_width_chars=40), 1, i, 1, 1)
        dlg.get_content_area().add(grid)
        dlg.show_all()
        dlg.run()
        dlg.destroy()


class FilesApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="os.halcyon.Files",
                         flags=Gio.ApplicationFlags.HANDLES_OPEN)

    def do_startup(self):
        Gtk.Application.do_startup(self)
        hui.init_app("halcyon-files", "Files")

    def do_activate(self):
        FilesWindow(self).show_all()

    def do_open(self, files, _n, _hint):
        for f in files:
            FilesWindow(self, f.get_uri()).show_all()


if __name__ == "__main__":
    sys.exit(FilesApp().run(sys.argv))
