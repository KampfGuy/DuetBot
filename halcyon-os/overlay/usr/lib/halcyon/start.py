#!/usr/bin/env python3
"""Halcyon Start - a Windows-style Start menu crossed with a launchpad grid.

Opened from the first dock icon or the Super key. Toggles on re-launch.
"""

import os
import pwd
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import halcyon_ui as hui  # noqa: E402
from halcyon_ui import Gdk, Gio, GLib, Gtk  # noqa: E402

WIDTH, HEIGHT = 660, 600
DEFAULT_PINNED = [
    "halcyon-files.desktop", "org.gnome.Epiphany.desktop",
    "halcyon-jotter.desktop", "xfce4-terminal.desktop",
    "halcyon-gamehub.desktop", "steam.desktop",
    "halcyon-settings.desktop", "halcyon-activity.desktop",
    "org.gnome.Calculator.desktop", "org.xfce.mousepad.desktop",
    "org.gnome.Software.desktop", "halcyon-welcome.desktop",
]
PLANK_LAUNCHERS = os.path.expanduser("~/.config/plank/dock1/launchers")


class Start(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="os.halcyon.Start")
        self.win = None
        self.preload = "--preload" in sys.argv

    def do_startup(self):
        Gtk.Application.do_startup(self)
        hui.init_app("halcyon-start", "Start")

    # ------------------------------------------------------------ toggle
    def do_activate(self):
        if self.preload:
            self.preload = False  # started hidden at login
            return
        if self.win is not None and self.win.get_visible():
            self.win.hide()
            return
        if self.win is None:
            self.build()
        self.settings = hui.load_settings("start", {"pinned": DEFAULT_PINNED})
        self.apps = hui.all_apps()
        self.search.set_text("")
        self.show_pinned()
        hui.place_popup(self.win, WIDTH, HEIGHT, "bottom-center")
        self.win.show_all()
        self.win.present_with_time(Gdk.CURRENT_TIME)
        self.search.grab_focus()

    def build(self):
        self.win = hui.make_popup_window(self, WIDTH, HEIGHT)
        self.win.set_title("Start")
        self.win.set_size_request(WIDTH, HEIGHT)
        self.win.connect("focus-out-event", self.on_focus_out)
        self.win.connect("key-press-event", self.on_key)
        self.win.connect("delete-event", lambda *_: self.win.hide() or True)
        self.menu_open = False

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.set_margin_top(18)
        outer.set_margin_start(22)
        outer.set_margin_end(22)
        outer.set_margin_bottom(12)
        self.win.add(outer)

        self.search = Gtk.SearchEntry(placeholder_text="Type to search apps")
        self.search.connect("search-changed", lambda *_: self.on_search())
        self.search.connect("activate", lambda *_: self.launch_first())
        outer.pack_start(self.search, False, False, 0)

        head = Gtk.Box()
        self.section_label = Gtk.Label(xalign=0)
        self.section_label.get_style_context().add_class("hc-heading")
        head.pack_start(self.section_label, True, True, 0)
        self.toggle_btn = Gtk.Button()
        self.toggle_btn.connect("clicked", lambda *_: self.toggle_all())
        head.pack_end(self.toggle_btn, False, False, 0)
        outer.pack_start(head, False, False, 0)

        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        outer.pack_start(self.scroll, True, True, 0)

        outer.pack_start(Gtk.Separator(), False, False, 0)
        foot = Gtk.Box(spacing=8)
        user = pwd.getpwuid(os.getuid())
        name = user.pw_gecos.split(",")[0] or user.pw_name
        avatar = os.path.expanduser("~/.face")
        if os.path.exists(avatar):
            from gi.repository import GdkPixbuf
            pb = GdkPixbuf.Pixbuf.new_from_file_at_size(avatar, 32, 32)
            img = Gtk.Image.new_from_pixbuf(pb)
        else:
            img = hui.icon_widget("avatar-default", 32)
        foot.pack_start(img, False, False, 0)
        foot.pack_start(Gtk.Label(label=name, xalign=0), True, True, 0)

        for icon, tip, argv in (
                ("folder-symbolic", "Files", ["halcyon-files"]),
                ("emblem-system-symbolic", "Settings", ["halcyon-settings"])):
            b = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
            b.set_tooltip_text(tip)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.connect("clicked", lambda _b, a=argv: self.run_cmd(a))
            foot.pack_start(b, False, False, 0)

        power = Gtk.MenuButton()
        power.set_relief(Gtk.ReliefStyle.NONE)
        power.set_tooltip_text("Power")
        power.add(Gtk.Image.new_from_icon_name("system-shutdown-symbolic",
                                               Gtk.IconSize.BUTTON))
        pmenu = Gtk.Menu()
        for label, argv in (
                ("Lock", ["xflock4"]),
                ("Log Out", ["xfce4-session-logout", "--logout"]),
                ("Sleep", ["xfce4-session-logout", "--suspend"]),
                ("Restart", ["xfce4-session-logout", "--reboot"]),
                ("Shut Down", ["xfce4-session-logout", "--halt"])):
            mi = Gtk.MenuItem(label=label)
            mi.connect("activate", lambda _m, a=argv: self.run_cmd(a))
            pmenu.append(mi)
        pmenu.connect("show", lambda *_: setattr(self, "menu_open", True))
        pmenu.connect("hide", lambda *_: setattr(self, "menu_open", False))
        pmenu.show_all()
        power.set_popup(pmenu)
        foot.pack_end(power, False, False, 0)
        outer.pack_start(foot, False, False, 0)

    # ------------------------------------------------------------ views
    def set_content(self, widget):
        child = self.scroll.get_child()
        if child is not None:
            self.scroll.remove(child)
        self.scroll.add(widget)
        widget.show_all()

    def app_grid(self, apps):
        flow = Gtk.FlowBox()
        flow.set_valign(Gtk.Align.START)
        flow.set_max_children_per_line(6)
        flow.set_min_children_per_line(6)
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(True)
        for app in apps:
            flow.add(self.app_button(app, vertical=True))
        return flow

    def app_button(self, app, vertical):
        btn = Gtk.Button()
        btn.get_style_context().add_class("hc-app-button")
        orient = Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL
        box = Gtk.Box(orientation=orient, spacing=6 if vertical else 12)
        box.pack_start(hui.icon_widget(app.get_icon(), 44 if vertical else 28),
                       False, False, 0)
        lbl = Gtk.Label(label=app.get_display_name(), ellipsize=3,
                        max_width_chars=11 if vertical else 50,
                        xalign=0.5 if vertical else 0)
        lbl.set_justify(Gtk.Justification.CENTER)
        box.pack_start(lbl, False, False, 0)
        btn.add(box)
        btn.set_tooltip_text(app.get_description() or app.get_display_name())
        btn.connect("clicked", lambda *_: self.launch(app))
        btn.connect("button-press-event", self.on_app_button, app)
        return btn

    def pinned_apps(self):
        out = []
        for desktop_id in self.settings["pinned"]:
            try:
                info = Gio.DesktopAppInfo.new(desktop_id)
            except TypeError:
                info = None
            if info is not None:
                out.append(info)
        return out

    def show_pinned(self):
        self.mode = "pinned"
        self.section_label.set_text("Pinned")
        self.toggle_btn.set_label("All apps  ›")
        self.toggle_btn.show()
        self.set_content(self.app_grid(self.pinned_apps()))

    def show_all_apps(self):
        self.mode = "all"
        self.section_label.set_text("All apps")
        self.toggle_btn.set_label("‹  Back")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        letter = None
        for app in self.apps:
            first = app.get_display_name()[:1].upper()
            if not first.isalpha():
                first = "#"
            if first != letter:
                letter = first
                lbl = Gtk.Label(label=letter, xalign=0)
                lbl.get_style_context().add_class("hc-sidebar-title")
                box.pack_start(lbl, False, False, 0)
            box.pack_start(self.app_button(app, vertical=False), False, False, 0)
        self.set_content(box)

    def toggle_all(self):
        if self.mode == "all":
            self.show_pinned()
        else:
            self.show_all_apps()

    def on_search(self):
        q = self.search.get_text().strip().lower()
        if not q:
            self.show_pinned()
            return
        self.mode = "search"
        self.section_label.set_text("Best matches")
        self.toggle_btn.hide()
        matches = [a for a in self.apps
                   if q in a.get_display_name().lower()
                   or q in (a.get_description() or "").lower()
                   or any(q in k.lower() for k in (a.get_keywords() or []))]
        matches.sort(key=lambda a: (not a.get_display_name().lower()
                                    .startswith(q), a.get_display_name()))
        self.matches = matches
        self.set_content(self.app_grid(matches[:24]))

    # ----------------------------------------------------------- actions
    def launch(self, app):
        hui.launch_app(app)
        self.win.hide()

    def launch_first(self):
        if self.mode == "search" and getattr(self, "matches", None):
            self.launch(self.matches[0])

    def run_cmd(self, argv):
        hui.spawn(argv)
        self.win.hide()

    def on_app_button(self, _btn, event, app):
        if event.button != 3:
            return False
        menu = Gtk.Menu()
        app_id = app.get_id()
        pinned = app_id in self.settings["pinned"]
        mi = Gtk.MenuItem(label="Unpin from Start" if pinned else "Pin to Start")
        mi.connect("activate", lambda *_: self.toggle_pin(app_id))
        menu.append(mi)
        mi = Gtk.MenuItem(label="Add to Dock")
        mi.connect("activate", lambda *_: self.add_to_dock(app))
        menu.append(mi)
        menu.connect("show", lambda *_: setattr(self, "menu_open", True))
        menu.connect("hide", lambda *_: setattr(self, "menu_open", False))
        menu.show_all()
        menu.attach_to_widget(self.win, None)
        menu.popup_at_pointer(event)
        return True

    def toggle_pin(self, app_id):
        pins = self.settings["pinned"]
        if app_id in pins:
            pins.remove(app_id)
        else:
            pins.append(app_id)
        hui.save_settings("start", self.settings)
        if self.mode == "pinned":
            self.show_pinned()

    def add_to_dock(self, app):
        path = app.get_filename()
        if not path:
            return
        os.makedirs(PLANK_LAUNCHERS, exist_ok=True)
        name = os.path.splitext(os.path.basename(path))[0] + ".dockitem"
        with open(os.path.join(PLANK_LAUNCHERS, name), "w") as fh:
            fh.write("[PlankDockItemPreferences]\nLauncher=file://%s\n" % path)

    def on_focus_out(self, *_):
        if not self.menu_open:
            GLib.timeout_add(80, self._maybe_hide)
        return False

    def _maybe_hide(self):
        if not self.menu_open and not self.win.is_active():
            self.win.hide()
        return False

    def on_key(self, _w, event):
        if event.keyval == Gdk.KEY_Escape:
            if self.search.get_text():
                self.search.set_text("")
            else:
                self.win.hide()
            return True
        return False


if __name__ == "__main__":
    app = Start()
    app.hold()
    sys.exit(app.run([a for a in sys.argv if a != "--preload"]))
