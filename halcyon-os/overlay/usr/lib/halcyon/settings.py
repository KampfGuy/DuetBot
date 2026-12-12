#!/usr/bin/env python3
"""Halcyon Settings - one window for appearance, dock, gaming and system."""

import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import about  # noqa: E402
import appearance  # noqa: E402
import gaming  # noqa: E402
import halcyon_ui as hui  # noqa: E402
from halcyon_ui import Gdk, GLib, Gtk  # noqa: E402

from gi.repository import GdkPixbuf  # noqa: E402

PLANK = appearance.PLANK
CLOCK_PLUGIN = "/plugins/plugin-10"
WALLPAPER_DIRS = ["/usr/share/backgrounds/halcyon", "/usr/share/backgrounds",
                  os.path.expanduser("~/Pictures/Wallpapers")]


def gs_get(key, default=""):
    out = hui.run(["gsettings", "get", PLANK, key]).strip()
    return out.strip("'") if out else default


def gs_set(key, value):
    hui.run(["gsettings", "set", PLANK, key, str(value)])


def page_box():
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    for side in ("top", "bottom", "start", "end"):
        getattr(box, f"set_margin_{side}")(24)
    return box


def heading(text, sub=None):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    lbl = Gtk.Label(label=text, xalign=0)
    lbl.get_style_context().add_class("hc-heading")
    box.pack_start(lbl, False, False, 0)
    if sub:
        s = Gtk.Label(label=sub, xalign=0, wrap=True, max_width_chars=70)
        s.get_style_context().add_class("hc-subtle")
        box.pack_start(s, False, False, 0)
    return box


def card():
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    box.get_style_context().add_class("hc-card")
    return box


def option_row(title, widget, sub=None):
    row = Gtk.Box(spacing=12)
    vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    vb.pack_start(Gtk.Label(label=title, xalign=0), False, False, 0)
    if sub:
        s = Gtk.Label(label=sub, xalign=0, wrap=True, max_width_chars=55)
        s.get_style_context().add_class("hc-subtle")
        vb.pack_start(s, False, False, 0)
    row.pack_start(vb, True, True, 0)
    widget.set_valign(Gtk.Align.CENTER)
    row.pack_end(widget, False, False, 0)
    return row


def switch(active, on_change):
    sw = Gtk.Switch(active=active)
    sw.connect("notify::active", lambda s, _p: on_change(s.get_active()))
    return sw


def tool_page(title, sub, buttons):
    """A page that hands off to a dedicated system tool."""
    box = page_box()
    box.pack_start(heading(title, sub), False, False, 0)
    c = card()
    for label, argv in buttons:
        b = Gtk.Button(label=label, halign=Gtk.Align.START)
        ok = hui.have(argv[0])
        b.set_sensitive(ok)
        if not ok:
            b.set_tooltip_text(f"{argv[0]} is not installed")
        b.connect("clicked", lambda _b, a=argv: hui.spawn(a))
        c.pack_start(b, False, False, 0)
    box.pack_start(c, False, False, 0)
    return box


class SettingsWindow(Gtk.ApplicationWindow):
    PAGES = [
        ("Appearance", "preferences-desktop-theme", "appearance"),
        ("Desktop & Dock", "preferences-desktop", "dock"),
        ("Gaming", "applications-games", "gaming"),
        ("Wi-Fi & Network", "preferences-system-network", "network"),
        ("Bluetooth", "bluetooth", "bluetooth"),
        ("Sound", "preferences-desktop-sound", "sound"),
        ("Displays", "preferences-desktop-display", "displays"),
        ("Keyboard", "preferences-desktop-keyboard", "keyboard"),
        ("Mouse & Touchpad", "preferences-desktop-peripherals", "mouse"),
        ("Power", "preferences-system-power", "power"),
        ("Printers", "printer", "printers"),
        ("Default Apps", "preferences-desktop-default-applications", "defaults"),
        ("Users", "system-users", "users"),
        ("Software Update", "system-software-update", "updates"),
        ("About", "dialog-information", "about"),
    ]

    def __init__(self, app):
        super().__init__(application=app, title="Settings")
        self.set_default_size(940, 640)
        self.set_icon_name("preferences-system")
        hb = Gtk.HeaderBar(show_close_button=True, title="Settings")
        self.set_titlebar(hb)
        self.built = {}

        paned = Gtk.Box()
        self.add(paned)
        side = Gtk.ScrolledWindow()
        side.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        side.set_size_request(230, -1)
        side.get_style_context().add_class("hc-sidebar")
        self.sidebar = Gtk.ListBox()
        self.sidebar.get_style_context().add_class("hc-sidebar")
        self.sidebar.set_margin_top(8)
        for label, icon, key in self.PAGES:
            row = Gtk.ListBoxRow()
            row.key = key
            b = Gtk.Box(spacing=10)
            b.pack_start(hui.icon_widget(icon, 22), False, False, 0)
            b.pack_start(Gtk.Label(label=label, xalign=0), True, True, 0)
            row.add(b)
            self.sidebar.add(row)
        self.sidebar.connect("row-selected", self.on_row)
        side.add(self.sidebar)
        paned.pack_start(side, False, False, 0)
        paned.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL),
                         False, False, 0)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        paned.pack_start(self.stack, True, True, 0)

    def open_page(self, key):
        for row in self.sidebar.get_children():
            if row.key == key:
                self.sidebar.select_row(row)
                return
        self.sidebar.select_row(self.sidebar.get_row_at_index(0))

    def on_row(self, _lb, row):
        if row is None:
            return
        key = row.key
        if key not in self.built:
            page = getattr(self, "page_" + key)()
            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroll.add(page)
            scroll.show_all()
            self.stack.add_named(scroll, key)
            self.built[key] = scroll
        self.stack.set_visible_child_name(key)

    # ------------------------------------------------------- appearance
    def page_appearance(self):
        cfg = appearance.load()
        box = page_box()
        box.pack_start(heading("Appearance",
                               "Choose how Halcyon looks."), False, False, 0)

        c = card()
        modes = Gtk.Box(spacing=16, halign=Gtk.Align.START)
        light = Gtk.RadioButton.new_with_label(None, "Light")
        dark = Gtk.RadioButton.new_with_label_from_widget(light, "Dark")
        dark.set_active(cfg["dark"])
        for btn, value in ((light, False), (dark, True)):
            btn.connect("toggled", lambda b, v=value: b.get_active()
                        and self.set_mode(v))
            modes.pack_start(btn, False, False, 0)
        c.pack_start(option_row("Mode", modes), False, False, 0)

        swatches = Gtk.Box(spacing=8)
        self.swatch_buttons = []
        for name, color in appearance.ACCENTS.items():
            b = Gtk.Button()
            b.set_tooltip_text(name)
            b.get_style_context().add_class("hc-swatch")
            prov = Gtk.CssProvider()
            prov.load_from_data(
                f"button {{ background: {color}; }}".encode())
            b.get_style_context().add_provider(
                prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
            if color.lower() == cfg["accent"].lower():
                b.get_style_context().add_class("selected")
            b.connect("clicked", self.set_accent, color)
            self.swatch_buttons.append(b)
            swatches.pack_start(b, False, False, 0)
        c.pack_start(option_row("Accent colour", swatches), False, False, 0)

        combo = Gtk.ComboBoxText()
        combo.append("left", "Left, as circles (Halcyon)")
        combo.append("right", "Right (Windows style)")
        combo.set_active_id(cfg["buttons"])
        combo.connect("changed", lambda cb: appearance.main(
            ["buttons", cb.get_active_id()]))
        c.pack_start(option_row("Window buttons", combo,
                                "Where close, minimise and maximise sit."),
                     False, False, 0)
        box.pack_start(c, False, False, 0)

        box.pack_start(heading("Wallpaper"), False, False, 6)
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE,
                           max_children_per_line=4, row_spacing=10,
                           column_spacing=10)
        # One entry per picture: prefer the pre-rendered PNG over its SVG.
        chosen = {}
        for d in WALLPAPER_DIRS:
            for path in sorted(glob.glob(os.path.join(d, "*"))):
                stem, ext = os.path.splitext(path)
                ext = ext.lower()
                if ext not in (".png", ".jpg", ".jpeg", ".svg", ".webp"):
                    continue
                if stem not in chosen or chosen[stem].endswith(".svg"):
                    chosen[stem] = path
        for path in chosen.values():
                try:
                    pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 160, 100,
                                                                 False)
                except GLib.Error:
                    continue
                b = Gtk.Button()
                b.set_relief(Gtk.ReliefStyle.NONE)
                b.add(Gtk.Image.new_from_pixbuf(pb))
                b.set_tooltip_text(os.path.basename(path))
                b.connect("clicked", lambda _b, p=path:
                          appearance.main(["wallpaper", p]))
                flow.add(b)
        box.pack_start(flow, False, False, 0)
        choose = Gtk.Button(label="Choose a Picture…", halign=Gtk.Align.START)
        choose.connect("clicked", self.choose_wallpaper)
        box.pack_start(choose, False, False, 0)
        return box

    def set_mode(self, dark):
        appearance.main(["dark" if dark else "light"])

    def set_accent(self, button, color):
        for b in self.swatch_buttons:
            b.get_style_context().remove_class("selected")
        button.get_style_context().add_class("selected")
        GLib.idle_add(lambda: appearance.main(["accent", color]) and False)

    def choose_wallpaper(self, *_):
        dlg = Gtk.FileChooserNative.new("Choose a wallpaper", self,
                                        Gtk.FileChooserAction.OPEN, None, None)
        flt = Gtk.FileFilter()
        flt.set_name("Images")
        flt.add_mime_type("image/*")
        dlg.add_filter(flt)
        if dlg.run() == Gtk.ResponseType.ACCEPT:
            appearance.main(["wallpaper", dlg.get_filename()])

    # ------------------------------------------------------------- dock
    def page_dock(self):
        box = page_box()
        box.pack_start(heading("Desktop & Dock"), False, False, 0)
        c = card()

        size = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 32, 96, 4)
        size.set_size_request(220, -1)
        try:
            size.set_value(int(gs_get("icon-size", "48")))
        except ValueError:
            size.set_value(48)
        size.connect("value-changed",
                     lambda s: gs_set("icon-size", int(s.get_value())))
        c.pack_start(option_row("Dock size", size), False, False, 0)

        c.pack_start(option_row("Magnification", switch(
            gs_get("zoom-enabled") == "true",
            lambda on: gs_set("zoom-enabled", "true" if on else "false"))),
            False, False, 0)

        hide = Gtk.ComboBoxText()
        for key, label in (("none", "Never"),
                           ("dodge-maximized", "When a window is maximised"),
                           ("intelligent", "When a window overlaps it"),
                           ("auto", "Always (show on hover)")):
            hide.append(key, label)
        hide.set_active_id(gs_get("hide-mode", "dodge-maximized"))
        hide.connect("changed", lambda cb: gs_set("hide-mode",
                                                  cb.get_active_id()))
        c.pack_start(option_row("Hide the dock", hide), False, False, 0)

        pos = Gtk.ComboBoxText()
        for key in ("bottom", "left", "right"):
            pos.append(key, key.title())
        pos.set_active_id(gs_get("position", "bottom"))
        pos.connect("changed", lambda cb: gs_set("position", cb.get_active_id()))
        c.pack_start(option_row("Position on screen", pos), False, False, 0)
        box.pack_start(c, False, False, 0)

        c2 = card()
        fmt = hui.xfconf_get("xfce4-panel", CLOCK_PLUGIN + "/digital-time-format",
                             "")
        c2.pack_start(option_row("24-hour clock", switch(
            "%H" in (fmt or ""),
            lambda on: hui.xfconf_set(
                "xfce4-panel", CLOCK_PLUGIN + "/digital-time-format",
                "%a %-d %b  %H:%M" if on else "%a %-d %b  %-I:%M %p"))),
            False, False, 0)
        c2.pack_start(option_row(
            "Snap windows to screen edges", switch(
                hui.xfconf_get("xfwm4", "/general/tile_on_move", "true") == "true",
                lambda on: hui.xfconf_set("xfwm4", "/general/tile_on_move", on)),
            "Drag a window to the left/right edge for half screen, or the top "
            "to maximise. Super+Arrow keys do the same."), False, False, 0)
        c2.pack_start(option_row("Show icons on the desktop", switch(
            hui.xfconf_get("xfce4-desktop", "/desktop-icons/style", "2") != "0",
            lambda on: hui.xfconf_set("xfce4-desktop", "/desktop-icons/style",
                                      2 if on else 0))), False, False, 0)
        box.pack_start(c2, False, False, 0)

        keys = card()
        lbl = Gtk.Label(xalign=0, wrap=True)
        lbl.set_markup(
            "<b>Keyboard shortcuts</b>\n"
            "Super – Start menu     Super+Space – Beacon search\n"
            "Super+E – Files     Super+I – Settings     Super+L – Lock\n"
            "Super+D – Show desktop     Super+←/→/↑ – Snap window\n"
            "Alt+Tab – Switch windows     Ctrl+Shift+Esc – Activity\n"
            "Super+Shift+S – Screenshot of an area     Alt+F4 – Close")
        keys.pack_start(lbl, False, False, 0)
        b = Gtk.Button(label="Edit Shortcuts…", halign=Gtk.Align.START)
        b.connect("clicked", lambda *_: hui.spawn(["xfce4-keyboard-settings"]))
        keys.pack_start(b, False, False, 0)
        box.pack_start(keys, False, False, 0)
        return box

    # ----------------------------------------------------------- gaming
    def page_gaming(self):
        conf = gaming.load_conf()
        box = page_box()
        box.pack_start(heading("Gaming", "Steam and Proton run Windows games. "
                               "Open Game Hub for a full readiness check."),
                       False, False, 0)
        c = card()

        def setter(key):
            def apply(on):
                conf[key] = "1" if on else "0"
                gaming.save_conf(conf)
            return apply

        virt = hui.virtualization()
        c.pack_start(option_row(
            "Use OpenGL for Windows games in a virtual machine",
            switch(conf["HALCYON_VM_OPENGL"] == "1", setter("HALCYON_VM_OPENGL")),
            "Recommended in VirtualBox, which has no Vulkan GPU. "
            + (f"This computer is a {virt} VM." if virt else
               "This computer is not a VM, so this has no effect.")),
            False, False, 0)
        c.pack_start(option_row(
            "GameMode", switch(conf["HALCYON_GAMEMODE"] == "1",
                               setter("HALCYON_GAMEMODE")),
            "Raise performance while a game runs (via halcyon-game-run)."),
            False, False, 0)
        c.pack_start(option_row(
            "Performance overlay (MangoHud)",
            switch(conf["HALCYON_MANGOHUD"] == "1", setter("HALCYON_MANGOHUD")),
            "Shows FPS, CPU and GPU load in games."), False, False, 0)
        box.pack_start(c, False, False, 0)
        hint = Gtk.Label(xalign=0, wrap=True, label=(
            "Changes apply the next time you open Steam."))
        hint.get_style_context().add_class("hc-subtle")
        box.pack_start(hint, False, False, 0)
        b = Gtk.Button(label="Open Game Hub", halign=Gtk.Align.START)
        b.get_style_context().add_class("suggested-action")
        b.connect("clicked", lambda *_: hui.spawn(["halcyon-gamehub"]))
        box.pack_start(b, False, False, 0)
        return box

    # ----------------------------------------------------- system tools
    def page_network(self):
        return tool_page("Wi-Fi & Network", "Connect to networks, VPNs and "
                         "configure proxies.",
                         [("Network Connections…", ["nm-connection-editor"])])

    def page_bluetooth(self):
        return tool_page("Bluetooth", "Pair headphones, mice, keyboards and "
                         "controllers.",
                         [("Bluetooth Devices…", ["blueman-manager"])])

    def page_sound(self):
        return tool_page("Sound", "Choose output and input devices and set "
                         "levels per app.",
                         [("Sound Settings…", ["pavucontrol"])])

    def page_displays(self):
        res = hui.run(["sh", "-c", "xrandr | grep '\\*' | awk '{print $1}'"])
        sub = "Resolution, scaling and arrangement of monitors."
        if res.strip():
            sub += f" Current: {', '.join(res.split())}."
        if hui.is_virtualbox():
            sub += (" In VirtualBox the screen resizes with the window "
                    "(Guest Additions are pre-installed).")
        return tool_page("Displays", sub,
                         [("Display Settings…", ["xfce4-display-settings"])])

    def page_keyboard(self):
        return tool_page("Keyboard", "Layouts, repeat rate and shortcuts.",
                         [("Keyboard Settings…", ["xfce4-keyboard-settings"])])

    def page_mouse(self):
        return tool_page("Mouse & Touchpad", "Pointer speed, natural scrolling "
                         "and tap-to-click.",
                         [("Mouse Settings…", ["xfce4-mouse-settings"])])

    def page_power(self):
        return tool_page("Power", "Sleep, screen blanking, lid and battery "
                         "behaviour.",
                         [("Power Settings…", ["xfce4-power-manager-settings"])])

    def page_printers(self):
        return tool_page("Printers", "Add and manage printers.",
                         [("Printers…", ["system-config-printer"])])

    def page_defaults(self):
        return tool_page("Default Apps", "Pick which apps open web links, "
                         "e-mail and files.",
                         [("Default Applications…", ["xfce4-mime-settings"])])

    def page_users(self):
        return tool_page("Users", "Change your picture, name and password.",
                         [("About Me…", ["mugshot"]),
                          ("Change Password…", ["xfce4-terminal", "-T",
                                                "Change Password", "-x",
                                                "passwd"])])

    def page_updates(self):
        return tool_page("Software Update", "Keep Halcyon and your apps up "
                         "to date.",
                         [("Check for Updates…", ["gnome-software",
                                                  "--mode=updates"]),
                          ("Additional Drivers…", ["software-properties-gtk",
                                                   "--open-tab=4"])])

    def page_about(self):
        return about.build_about_widget()


class SettingsApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="os.halcyon.Settings",
                         flags=hui.Gio.ApplicationFlags.HANDLES_COMMAND_LINE)

    def do_startup(self):
        Gtk.Application.do_startup(self)
        hui.init_app("halcyon-settings", "Settings")

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        win = self.get_active_window() or SettingsWindow(self)
        win.show_all()
        win.open_page(args[0] if args else "appearance")
        win.present()
        return 0


if __name__ == "__main__":
    sys.exit(SettingsApp().run(sys.argv))
