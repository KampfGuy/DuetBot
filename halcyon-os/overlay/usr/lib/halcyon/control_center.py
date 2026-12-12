#!/usr/bin/env python3
"""Halcyon Control Center - quick toggles that drop down from the top bar."""

import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import appearance  # noqa: E402
import halcyon_ui as hui  # noqa: E402
from halcyon_ui import Gdk, GLib, Gtk  # noqa: E402

WIDTH, HEIGHT = 340, 420


# ----------------------------------------------------------- system state
def wifi_on():
    return hui.run(["nmcli", "radio", "wifi"]).strip() == "enabled"


def set_wifi(on):
    hui.spawn(["nmcli", "radio", "wifi", "on" if on else "off"])


def wifi_label():
    out = hui.run(["nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi"])
    for line in out.splitlines():
        if line.startswith("yes:"):
            return line[4:] or "Connected"
    wired = hui.run(["nmcli", "-t", "-f", "TYPE,STATE", "dev"])
    if re.search(r"^ethernet:connected", wired, re.M):
        return "Wired"
    return "Off" if not wifi_on() else "Not connected"


def bt_on():
    out = hui.run(["rfkill", "-n", "-o", "TYPE,SOFT"])
    lines = [l.split() for l in out.splitlines() if l.startswith("bluetooth")]
    if not lines:
        return None  # no Bluetooth hardware (common in a VM)
    return any(l[1] == "unblocked" for l in lines)


def set_bt(on):
    hui.spawn(["rfkill", "unblock" if on else "block", "bluetooth"])


def dnd_on():
    return hui.xfconf_get("xfce4-notifyd", "/do-not-disturb") == "true"


def volume():
    out = hui.run(["pactl", "get-sink-volume", "@DEFAULT_SINK@"])
    m = re.search(r"(\d+)%", out)
    return int(m.group(1)) if m else 50


def muted():
    return "yes" in hui.run(["pactl", "get-sink-mute", "@DEFAULT_SINK@"])


def backlight():
    devs = glob.glob("/sys/class/backlight/*")
    if not devs or not hui.have("brightnessctl"):
        return None
    out = hui.run(["brightnessctl", "-m"])
    m = re.search(r",(\d+)%,", out)
    return int(m.group(1)) if m else None


def battery():
    for bat in glob.glob("/sys/class/power_supply/BAT*"):
        try:
            cap = open(os.path.join(bat, "capacity")).read().strip()
            status = open(os.path.join(bat, "status")).read().strip()
            return f"{cap}% · {status}"
        except OSError:
            pass
    return None


class ControlCenter(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="os.halcyon.ControlCenter")
        self.win = None
        self.preload = "--preload" in sys.argv

    def do_startup(self):
        Gtk.Application.do_startup(self)
        hui.init_app("halcyon-control-center", "Control Center")

    def do_activate(self):
        if self.preload:
            self.preload = False  # started hidden at login
            return
        if self.win is not None and self.win.get_visible():
            self.win.hide()
            return
        if self.win is not None:
            self.win.destroy()
        self.build()
        hui.place_popup(self.win, WIDTH, HEIGHT, "top-right")
        self.win.show_all()
        self.win.present_with_time(Gdk.CURRENT_TIME)

    def tile(self, icon, title, subtitle, active, on_click):
        btn = Gtk.Button()
        btn.get_style_context().add_class("hc-tile")
        if active:
            btn.get_style_context().add_class("active")
        box = Gtk.Box(spacing=10)
        box.pack_start(hui.icon_widget(icon, 24), False, False, 0)
        vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        t = Gtk.Label(label=title, xalign=0)
        t.set_markup(f"<b>{GLib.markup_escape_text(title)}</b>")
        vb.pack_start(t, False, False, 0)
        s = Gtk.Label(label=subtitle, xalign=0, ellipsize=3, max_width_chars=12)
        s.get_style_context().add_class("hc-subtle")
        vb.pack_start(s, False, False, 0)
        box.pack_start(vb, True, True, 0)
        btn.add(box)

        def clicked(b):
            ctx = b.get_style_context()
            now = not ctx.has_class("active")
            (ctx.add_class if now else ctx.remove_class)("active")
            on_click(now)
        btn.connect("clicked", clicked)
        return btn

    def slider(self, icon, value, on_change):
        box = Gtk.Box(spacing=8)
        box.get_style_context().add_class("hc-card")
        box.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU),
                       False, False, 0)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        scale.set_draw_value(False)
        scale.set_value(value)
        scale.connect("value-changed", lambda s: on_change(int(s.get_value())))
        box.pack_start(scale, True, True, 0)
        return box

    def build(self):
        self.win = hui.make_popup_window(self, WIDTH, -1)
        self.win.set_title("Control Center")
        self.win.connect("focus-out-event", lambda *_: self.win.hide())
        self.win.connect("key-press-event",
                         lambda _w, e: e.keyval == Gdk.KEY_Escape
                         and (self.win.hide() or True))

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for side in ("top", "bottom", "start", "end"):
            getattr(outer, f"set_margin_{side}")(12)
        self.win.add(outer)

        grid = Gtk.Grid(column_spacing=10, row_spacing=10,
                        column_homogeneous=True)
        cfg = appearance.load()
        grid.attach(self.tile("network-wireless", "Wi-Fi", wifi_label(),
                              wifi_on(), set_wifi), 0, 0, 1, 1)
        bt = bt_on()
        grid.attach(self.tile("bluetooth", "Bluetooth",
                              "Unavailable" if bt is None else
                              ("On" if bt else "Off"),
                              bool(bt), set_bt), 1, 0, 1, 1)

        def dark(on):
            cfg = appearance.load()
            cfg["dark"] = on
            appearance.save(cfg)
            appearance.apply_mode(cfg)
        grid.attach(self.tile("weather-clear-night", "Dark Mode",
                              "On" if cfg["dark"] else "Off", cfg["dark"],
                              dark), 0, 1, 1, 1)
        grid.attach(self.tile("notification-disabled", "Do Not Disturb",
                              "On" if dnd_on() else "Off", dnd_on(),
                              lambda on: hui.xfconf_set(
                                  "xfce4-notifyd", "/do-not-disturb", on)),
                    1, 1, 1, 1)
        outer.pack_start(grid, False, False, 0)

        lbl = Gtk.Label(label="Sound", xalign=0)
        lbl.get_style_context().add_class("hc-sidebar-title")
        lbl.set_margin_start(2)
        outer.pack_start(lbl, False, False, 0)
        outer.pack_start(self.slider(
            "audio-volume-muted-symbolic" if muted() else
            "audio-volume-high-symbolic", volume(),
            lambda v: hui.spawn(["pactl", "set-sink-volume", "@DEFAULT_SINK@",
                                 f"{v}%"])), False, False, 0)

        bl = backlight()
        if bl is not None:
            lbl = Gtk.Label(label="Display", xalign=0)
            lbl.get_style_context().add_class("hc-sidebar-title")
            outer.pack_start(lbl, False, False, 0)
            outer.pack_start(self.slider(
                "display-brightness-symbolic", bl,
                lambda v: hui.spawn(["brightnessctl", "set", f"{max(v, 5)}%"])),
                False, False, 0)

        bat = battery()
        if bat:
            info = Gtk.Label(label="Battery: " + bat, xalign=0)
            info.get_style_context().add_class("hc-subtle")
            outer.pack_start(info, False, False, 0)

        row = Gtk.Box(spacing=8, homogeneous=True)
        for icon, tip, argv in (
                ("applets-screenshooter", "Screenshot",
                 ["xfce4-screenshooter", "-r"]),
                ("preferences-system", "Settings", ["halcyon-settings"]),
                ("system-lock-screen", "Lock", ["xflock4"]),
                ("system-shutdown", "Power…", ["xfce4-session-logout"])):
            b = Gtk.Button()
            b.get_style_context().add_class("hc-tile")
            b.add(hui.icon_widget(icon, 22))
            b.set_tooltip_text(tip)
            b.connect("clicked", lambda _b, a=argv: (self.win.hide(),
                                                     hui.spawn(a)))
            row.pack_start(b, True, True, 0)
        row.set_margin_top(6)
        outer.pack_start(row, False, False, 0)


if __name__ == "__main__":
    app = ControlCenter()
    app.hold()
    sys.exit(app.run([a for a in sys.argv if a != "--preload"]))
