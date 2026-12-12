#!/usr/bin/env python3
"""Jotter - quick notes that save themselves.

Notes are plain-text Markdown files in ~/Documents/Jotter, so other apps and
backups can see them. The first line of a note is its title.
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import halcyon_ui as hui  # noqa: E402
from halcyon_ui import GLib, Gtk  # noqa: E402
from gi.repository import Pango  # noqa: E402


def notes_dir():
    docs = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOCUMENTS) \
        or os.path.expanduser("~/Documents")
    path = os.path.join(docs, "Jotter")
    os.makedirs(path, exist_ok=True)
    return path


class Note:
    def __init__(self, path):
        self.path = path
        try:
            with open(path, encoding="utf-8") as fh:
                self.text = fh.read()
        except OSError:
            self.text = ""
        self.mtime = os.path.getmtime(path) if os.path.exists(path) else time.time()

    @property
    def title(self):
        for line in self.text.splitlines():
            line = line.strip().lstrip("#").strip()
            if line:
                return line[:60]
        return "New Note"

    @property
    def preview(self):
        lines = [l.strip() for l in self.text.splitlines() if l.strip()]
        return lines[1][:70] if len(lines) > 1 else "No additional text"

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(self.text)
        os.replace(tmp, self.path)
        self.mtime = time.time()


class JotterWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Jotter")
        self.set_default_size(920, 600)
        self.set_icon_name("accessories-text-editor")
        self.notes = []
        self.current = None
        self.save_timer = None
        self.loading = False

        hb = Gtk.HeaderBar(show_close_button=True, title="Jotter")
        self.set_titlebar(hb)
        new = Gtk.Button.new_from_icon_name("document-new-symbolic",
                                            Gtk.IconSize.BUTTON)
        new.set_tooltip_text("New note (Ctrl+N)")
        new.connect("clicked", lambda *_: self.new_note())
        hb.pack_start(new)
        delete = Gtk.Button.new_from_icon_name("user-trash-symbolic",
                                               Gtk.IconSize.BUTTON)
        delete.set_tooltip_text("Move note to Trash")
        delete.connect("clicked", lambda *_: self.delete_note())
        hb.pack_start(delete)
        self.search = Gtk.SearchEntry(placeholder_text="Search notes")
        self.search.connect("search-changed", lambda *_: self.fill_list())
        hb.pack_end(self.search)

        paned = Gtk.Paned()
        paned.set_position(280)
        self.add(paned)

        side = Gtk.ScrolledWindow()
        side.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        side.get_style_context().add_class("hc-sidebar")
        self.listbox = Gtk.ListBox()
        self.listbox.get_style_context().add_class("hc-sidebar")
        self.listbox.connect("row-selected", self.on_select)
        side.add(self.listbox)
        paned.pack1(side, False, False)

        editor_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.date_label = Gtk.Label()
        self.date_label.get_style_context().add_class("hc-subtle")
        self.date_label.set_margin_top(10)
        editor_box.pack_start(self.date_label, False, False, 0)
        scroll = Gtk.ScrolledWindow()
        self.view = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR)
        for side_name in ("left", "right"):
            getattr(self.view, f"set_{side_name}_margin")(36)
        self.view.set_top_margin(16)
        self.view.set_bottom_margin(24)
        self.view.set_pixels_below_lines(4)
        self.buffer = self.view.get_buffer()
        self.title_tag = self.buffer.create_tag(
            "title", weight=Pango.Weight.BOLD, scale=1.6)
        self.buffer.connect("changed", self.on_changed)
        scroll.add(self.view)
        editor_box.pack_start(scroll, True, True, 0)
        paned.pack2(editor_box, True, False)

        accel = Gtk.AccelGroup()
        self.add_accel_group(accel)
        key, mod = Gtk.accelerator_parse("<Primary>n")
        accel.connect(key, mod, 0, lambda *_: self.new_note() or True)
        key, mod = Gtk.accelerator_parse("<Primary>f")
        accel.connect(key, mod, 0, lambda *_: self.search.grab_focus() or True)

        self.connect("delete-event", lambda *_: self.flush() or False)
        self.load_notes()

    # -------------------------------------------------------------- data
    def load_notes(self):
        d = notes_dir()
        self.notes = [Note(os.path.join(d, f)) for f in os.listdir(d)
                      if f.endswith((".md", ".txt"))]
        if not self.notes:
            n = Note(os.path.join(d, "Welcome.md"))
            n.text = ("Welcome to Jotter\n\nEverything you type is saved "
                      "automatically.\nThe first line becomes the title.\n\n"
                      "Notes live in Documents ▸ Jotter as plain text files.")
            n.save()
            self.notes.append(n)
        self.fill_list()

    def sorted_notes(self):
        return sorted(self.notes, key=lambda n: -n.mtime)

    def fill_list(self, select=None):
        q = self.search.get_text().strip().lower()
        select = select or self.current
        for c in self.listbox.get_children():
            self.listbox.remove(c)
        target_row = None
        for note in self.sorted_notes():
            if q and q not in note.text.lower():
                continue
            row = Gtk.ListBoxRow()
            row.note = note
            vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            t = Gtk.Label(xalign=0, ellipsize=3)
            t.set_markup(f"<b>{GLib.markup_escape_text(note.title)}</b>")
            vb.pack_start(t, False, False, 0)
            when = time.strftime("%d/%m/%Y", time.localtime(note.mtime))
            p = Gtk.Label(label=f"{when}  {note.preview}", xalign=0, ellipsize=3)
            p.get_style_context().add_class("hc-subtle")
            vb.pack_start(p, False, False, 0)
            row.add(vb)
            self.listbox.add(row)
            if note is select:
                target_row = row
        self.listbox.show_all()
        if target_row is None:
            target_row = self.listbox.get_row_at_index(0)
        if target_row is not None:
            self.listbox.select_row(target_row)

    def on_select(self, _lb, row):
        if row is None or row.note is self.current:
            return
        self.flush()
        self.current = row.note
        self.loading = True
        self.buffer.set_text(self.current.text)
        self.loading = False
        self.style_title()
        self.date_label.set_text(time.strftime(
            "%d %B %Y at %H:%M", time.localtime(self.current.mtime)))

    def style_title(self):
        start, end = self.buffer.get_bounds()
        self.buffer.remove_tag(self.title_tag, start, end)
        line_end = self.buffer.get_start_iter()
        line_end.forward_to_line_end()
        self.buffer.apply_tag(self.title_tag, self.buffer.get_start_iter(),
                              line_end)

    def on_changed(self, _buf):
        self.style_title()
        if self.loading or self.current is None:
            return
        start, end = self.buffer.get_bounds()
        self.current.text = self.buffer.get_text(start, end, True)
        if self.save_timer:
            GLib.source_remove(self.save_timer)
        self.save_timer = GLib.timeout_add(700, self.flush)

    def flush(self):
        if self.save_timer:
            GLib.source_remove(self.save_timer)
            self.save_timer = None
            if self.current is not None:
                self.current.save()
                self.refresh_row()
        return False

    def refresh_row(self):
        row = self.listbox.get_selected_row()
        if row is not None and row.note is self.current:
            vb = row.get_child()
            title, preview = vb.get_children()
            title.set_markup(f"<b>{GLib.markup_escape_text(self.current.title)}</b>")
            when = time.strftime("%d/%m/%Y", time.localtime(self.current.mtime))
            preview.set_text(f"{when}  {self.current.preview}")

    def new_note(self):
        self.flush()
        path = os.path.join(notes_dir(), time.strftime("Note %Y-%m-%d %H%M%S.md"))
        note = Note(path)
        note.text = ""
        note.save()
        self.notes.append(note)
        self.search.set_text("")
        self.current = None
        self.fill_list(select=note)
        self.view.grab_focus()

    def delete_note(self):
        if self.current is None:
            return
        note = self.current
        try:
            hui.Gio.File.new_for_path(note.path).trash(None)
        except GLib.Error:
            os.remove(note.path)
        self.notes.remove(note)
        self.current = None
        self.save_timer = None
        self.fill_list()
        if not self.notes:
            self.loading = True
            self.buffer.set_text("")
            self.loading = False


class JotterApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="os.halcyon.Jotter")

    def do_startup(self):
        Gtk.Application.do_startup(self)
        hui.init_app("halcyon-jotter", "Jotter")

    def do_activate(self):
        win = self.get_active_window() or JotterWindow(self)
        win.show_all()
        win.present()


if __name__ == "__main__":
    sys.exit(JotterApp().run(sys.argv))
