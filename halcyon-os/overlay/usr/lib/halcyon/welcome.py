#!/usr/bin/env python3
"""Welcome to Halcyon - first-run tour, look picker, gaming setup, installer."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import appearance  # noqa: E402
import halcyon_ui as hui  # noqa: E402
from halcyon_ui import GLib, Gtk  # noqa: E402

FLAG = os.path.join(hui.CONFIG_DIR, "welcome-done")
AUTOSTART = "--autostart" in sys.argv


def page(icon, title, text):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                  valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
    box.pack_start(hui.icon_widget(icon, 96), False, False, 0)
    t = Gtk.Label()
    t.set_markup(f"<span size='xx-large' weight='bold'>"
                 f"{GLib.markup_escape_text(title)}</span>")
    box.pack_start(t, False, False, 0)
    s = Gtk.Label(label=text, wrap=True, max_width_chars=58,
                  justify=Gtk.Justification.CENTER)
    s.get_style_context().add_class("hc-subtle")
    box.pack_start(s, False, False, 0)
    return box


class Welcome(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Welcome")
        self.set_default_size(720, 470)
        self.set_resizable(False)
        self.set_position(Gtk.WindowPosition.CENTER)
        hb = Gtk.HeaderBar(show_close_button=True)
        self.set_titlebar(hb)
        self.stack = Gtk.Stack(
            transition_type=Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.pack_start(self.stack, True, True, 0)
        self.add(outer)

        live = hui.is_live_session()
        self.pages = []

        p = page("halcyon-logo", f"Welcome to {hui.OS_NAME}",
                 "A calm, familiar desktop: the dock and top bar you'd expect "
                 "from a Mac, a Start menu and window snapping from Windows, "
                 "and Steam for your games.")
        self.add_page(p)

        p = page("preferences-desktop-theme", "Pick your look",
                 "You can change this any time in Settings ▸ Appearance.")
        row = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER)
        for label, dark in (("Light", False), ("Dark", True)):
            b = Gtk.Button(label=label)
            b.set_size_request(120, 40)
            b.connect("clicked", lambda _b, d=dark: appearance.main(
                ["dark" if d else "light"]))
            row.pack_start(b, False, False, 0)
        p.pack_start(row, False, False, 8)
        btns = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        for label, side in (("Window buttons on the left", "left"),
                            ("Window buttons on the right", "right")):
            b = Gtk.Button(label=label)
            b.connect("clicked", lambda _b, s=side: appearance.main(
                ["buttons", s]))
            btns.pack_start(b, False, False, 0)
        p.pack_start(btns, False, False, 0)
        self.add_page(p)

        p = page("input-keyboard", "Get around quickly",
                 "Super opens Start · Super+Space opens Beacon search\n"
                 "Drag a window to a screen edge to snap it · Super+Arrows "
                 "do the same\nAlt+Tab switches apps · Ctrl+Shift+Esc opens "
                 "Activity")
        self.add_page(p)

        p = page("applications-games", "Ready to play",
                 "Steam comes pre-installed with Proton, so most Windows games "
                 "run too. Game Hub checks your graphics and turns on the "
                 "right settings for this computer"
                 + (" - including VirtualBox." if hui.virtualization() else "."))
        b = Gtk.Button(label="Open Game Hub", halign=Gtk.Align.CENTER)
        b.connect("clicked", lambda *_: hui.spawn(["halcyon-gamehub"]))
        p.pack_start(b, False, False, 8)
        self.add_page(p)

        if live:
            p = page("system-software-install", "Try it, then install",
                     "You're running Halcyon from the installation media. "
                     "Nothing is saved until you install it to a disk.")
            b = Gtk.Button(label=f"Install {hui.OS_NAME}…",
                           halign=Gtk.Align.CENTER)
            b.get_style_context().add_class("suggested-action")
            b.connect("clicked", lambda *_: hui.spawn(["halcyon-install"]))
            p.pack_start(b, False, False, 8)
            self.add_page(p)
        else:
            self.add_page(page("emblem-ok", "You're all set",
                               "Enjoy Halcyon. Find this tour again in Start "
                               "▸ All apps ▸ Welcome."))

        nav = Gtk.Box(spacing=8)
        for side in ("top", "bottom", "start", "end"):
            getattr(nav, f"set_margin_{side}")(14)
        self.show_again = Gtk.CheckButton(label="Show at startup",
                                          active=not os.path.exists(FLAG))
        self.show_again.connect("toggled", self.on_show_again)
        nav.pack_start(self.show_again, False, False, 0)
        self.dots = Gtk.Label()
        nav.set_center_widget(self.dots)
        self.next_btn = Gtk.Button(label="Continue")
        self.next_btn.get_style_context().add_class("suggested-action")
        self.next_btn.connect("clicked", lambda *_: self.step(1))
        nav.pack_end(self.next_btn, False, False, 0)
        self.back_btn = Gtk.Button(label="Back")
        self.back_btn.connect("clicked", lambda *_: self.step(-1))
        nav.pack_end(self.back_btn, False, False, 0)
        outer.pack_end(nav, False, False, 0)
        self.index = 0
        self.update_nav()

    def add_page(self, widget):
        name = f"p{len(self.pages)}"
        self.stack.add_named(widget, name)
        self.pages.append(name)

    def step(self, delta):
        if self.index + delta >= len(self.pages):
            self.mark_done(True)
            self.close()
            return
        self.index = max(0, self.index + delta)
        self.stack.set_visible_child_name(self.pages[self.index])
        self.update_nav()

    def update_nav(self):
        self.dots.set_text("  ".join("●" if i == self.index else "○"
                                     for i in range(len(self.pages))))
        self.back_btn.set_sensitive(self.index > 0)
        last = self.index == len(self.pages) - 1
        self.next_btn.set_label("Get Started" if last else "Continue")

    def on_show_again(self, btn):
        self.mark_done(not btn.get_active())

    @staticmethod
    def mark_done(done):
        os.makedirs(hui.CONFIG_DIR, exist_ok=True)
        if done:
            open(FLAG, "w").close()
        elif os.path.exists(FLAG):
            os.remove(FLAG)


class WelcomeApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="os.halcyon.Welcome")

    def do_startup(self):
        Gtk.Application.do_startup(self)
        hui.init_app("halcyon-welcome", "Welcome")

    def do_activate(self):
        if AUTOSTART and os.path.exists(FLAG) \
                and not hui.is_live_session():
            self.quit()
            return
        win = self.get_active_window() or Welcome(self)
        win.show_all()
        win.present()


if __name__ == "__main__":
    sys.exit(WelcomeApp().run([a for a in sys.argv if a != "--autostart"]))
