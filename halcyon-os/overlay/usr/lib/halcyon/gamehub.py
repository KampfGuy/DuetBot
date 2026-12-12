#!/usr/bin/env python3
"""Halcyon Game Hub - checks that Steam + Proton are ready, applies the right
settings for this machine (real GPU or VirtualBox) and lists installed games."""

import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gaming  # noqa: E402
import halcyon_ui as hui  # noqa: E402
from halcyon_ui import Gdk, GLib, Gtk  # noqa: E402

LAUNCH_OPTION = "halcyon-game-run %command%"


class GameHub(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Game Hub")
        self.set_default_size(860, 620)
        self.set_icon_name("applications-games")
        hb = Gtk.HeaderBar(show_close_button=True, title="Game Hub")
        self.set_titlebar(hb)
        refresh = Gtk.Button.new_from_icon_name("view-refresh-symbolic",
                                                Gtk.IconSize.BUTTON)
        refresh.set_tooltip_text("Check again")
        refresh.connect("clicked", lambda *_: self.refresh())
        hb.pack_end(refresh)

        scroll = Gtk.ScrolledWindow()
        self.add(scroll)
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        for side in ("top", "bottom", "start", "end"):
            getattr(self.body, f"set_margin_{side}")(22)
        scroll.add(self.body)
        self.refresh()

    def clear(self):
        for c in self.body.get_children():
            self.body.remove(c)

    def refresh(self):
        self.clear()
        spinner = Gtk.Spinner(active=True)
        self.body.pack_start(spinner, False, False, 40)
        self.body.show_all()

        def probe():
            info = {
                "virt": hui.virtualization(),
                "steam": gaming.steam_installed(),
                "i386": gaming.has_i386(),
                "renderer": gaming.gpu_renderer(),
                "gl": gaming.gl_version(),
                "vulkan": gaming.vulkan_devices(),
                "hw_vulkan": gaming.hardware_vulkan(),
                "proton": gaming.proton_all_enabled(),
                "gamemode": hui.have("gamemoderun"),
                "mangohud": hui.have("mangohud"),
                "wine": hui.have("wine"),
                "games": gaming.installed_games(),
            }
            GLib.idle_add(self.render, info)
        threading.Thread(target=probe, daemon=True).start()

    # ------------------------------------------------------------- render
    def section(self, title):
        lbl = Gtk.Label(xalign=0)
        lbl.set_markup(f"<b>{GLib.markup_escape_text(title)}</b>")
        lbl.get_style_context().add_class("hc-heading")
        self.body.pack_start(lbl, False, False, 4)

    def check_row(self, ok, title, detail, action=None):
        row = Gtk.Box(spacing=12)
        row.get_style_context().add_class("hc-card")
        icon = "emblem-ok-symbolic" if ok is True else \
            ("dialog-warning-symbolic" if ok is None else "dialog-error-symbolic")
        img = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR)
        row.pack_start(img, False, False, 0)
        vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        t = Gtk.Label(label=title, xalign=0)
        vb.pack_start(t, False, False, 0)
        d = Gtk.Label(label=detail, xalign=0, wrap=True, max_width_chars=70)
        d.get_style_context().add_class("hc-subtle")
        vb.pack_start(d, False, False, 0)
        row.pack_start(vb, True, True, 0)
        if action:
            label, cb = action
            b = Gtk.Button(label=label, valign=Gtk.Align.CENTER)
            b.connect("clicked", lambda *_: cb())
            row.pack_end(b, False, False, 0)
        self.body.pack_start(row, False, False, 0)

    def render(self, info):
        self.clear()
        in_vm = bool(info["virt"])

        banner = Gtk.Box(spacing=16)
        banner.pack_start(hui.icon_widget("applications-games", 64),
                          False, False, 0)
        vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        title = Gtk.Label(xalign=0)
        title.set_markup("<span size='x-large' weight='bold'>Play Windows "
                         "and Linux games</span>")
        vb.pack_start(title, False, False, 0)
        sub = Gtk.Label(xalign=0, wrap=True, max_width_chars=70, label=(
            "Steam runs Linux games natively and Windows games through "
            "Proton. Halcyon sets things up for you."))
        sub.get_style_context().add_class("hc-subtle")
        vb.pack_start(sub, False, False, 0)
        banner.pack_start(vb, True, True, 0)
        play = Gtk.Button(label="Open Steam", valign=Gtk.Align.CENTER)
        play.get_style_context().add_class("suggested-action")
        play.connect("clicked", lambda *_: hui.spawn(["halcyon-steam"]))
        play.set_sensitive(info["steam"])
        banner.pack_end(play, False, False, 0)
        self.body.pack_start(banner, False, False, 0)

        self.section("Readiness")
        self.check_row(info["steam"], "Steam",
                       "Installed." if info["steam"] else
                       "Steam isn't installed. Install it from Software or run "
                       "'sudo apt install steam-installer'.")
        self.check_row(info["i386"], "32-bit game libraries",
                       "Enabled (needed by Steam and many games)." if info["i386"]
                       else "Missing - run 'sudo dpkg --add-architecture i386 "
                       "&& sudo apt update && sudo apt install steam-libs-i386'.")
        self.check_row(info["proton"] or None, "Proton for all Windows games",
                       "On - every Windows game can be installed and played."
                       if info["proton"] else
                       "Off - only Valve-verified Windows games show Play. "
                       "Turn this on so every game works.",
                       None if info["proton"] else
                       ("Turn On", self.enable_proton))

        gpu_detail = f"{info['renderer']} · OpenGL {info['gl']}"
        if info["hw_vulkan"]:
            self.check_row(True, "Graphics (Vulkan)",
                           f"{', '.join(info['hw_vulkan'])}. DirectX games run "
                           "through DXVK at full speed.")
        elif in_vm:
            conf = gaming.load_conf()
            vm_gl = conf.get("HALCYON_VM_OPENGL") == "1"
            name = "VirtualBox" if info["virt"] == "oracle" else info["virt"]
            accel = "llvmpipe" not in info["renderer"].lower()
            self.check_row(None, f"Graphics: running inside {name}",
                           gpu_detail + ". VMs have no Vulkan GPU, so Halcyon "
                           "tells Proton to use OpenGL (WineD3D) instead. "
                           + ("3D acceleration is on." if accel else
                              "Turn on 'Enable 3D Acceleration' in the VM's "
                              "Display settings for usable speed.")
                           + " Demanding games need real hardware.",
                           None if vm_gl else ("Use OpenGL", self.enable_vm_gl))
        else:
            self.check_row(False, "Graphics (Vulkan)",
                           gpu_detail + ". No hardware Vulkan driver found. "
                           "For NVIDIA cards install the driver from Settings ▸ "
                           "Software & Updates ▸ Additional Drivers.")
        self.check_row(info["gamemode"] or None, "GameMode",
                       "Boosts CPU priority while you play." if info["gamemode"]
                       else "Not installed (optional).")
        self.check_row(info["wine"] or None, "Wine (run .exe files outside Steam)",
                       "Installed - double-click a Windows program to run it."
                       if info["wine"] else "Not installed (optional).")

        tip = Gtk.Box(spacing=10)
        tip.get_style_context().add_class("hc-card")
        lbl = Gtk.Label(xalign=0, wrap=True, max_width_chars=60)
        lbl.set_markup("<b>Game won't start?</b> In Steam, right-click it ▸ "
                       "Properties ▸ Launch Options and paste:\n"
                       f"<tt>{LAUNCH_OPTION}</tt>")
        tip.pack_start(lbl, True, True, 0)
        copy = Gtk.Button(label="Copy", valign=Gtk.Align.CENTER)
        copy.connect("clicked", lambda *_: Gtk.Clipboard.get(
            Gdk.SELECTION_CLIPBOARD).set_text(LAUNCH_OPTION, -1))
        tip.pack_end(copy, False, False, 0)
        self.body.pack_start(tip, False, False, 0)

        self.section("Your games")
        if not info["games"]:
            empty = Gtk.Label(xalign=0, label="No Steam games installed yet. "
                              "Open Steam, sign in and install something.")
            empty.get_style_context().add_class("hc-subtle")
            self.body.pack_start(empty, False, False, 0)
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE,
                           max_children_per_line=4, column_spacing=10,
                           row_spacing=10, homogeneous=True)
        for game in info["games"]:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            card.get_style_context().add_class("hc-card")
            name = Gtk.Label(label=game["name"], wrap=True, max_width_chars=18,
                             justify=Gtk.Justification.CENTER)
            card.pack_start(hui.icon_widget(f"steam_icon_{game['appid']}", 48),
                            False, False, 0)
            card.pack_start(name, True, True, 0)
            b = Gtk.Button(label="Play")
            b.connect("clicked", lambda _b, a=game["appid"]: hui.spawn(
                ["halcyon-steam", f"steam://rungameid/{a}"]))
            card.pack_start(b, False, False, 0)
            flow.add(card)
        self.body.pack_start(flow, False, False, 0)
        self.body.show_all()
        return False

    # ------------------------------------------------------------ actions
    def enable_proton(self):
        ok, msg = gaming.enable_proton_all()
        dlg = Gtk.MessageDialog(
            transient_for=self, modal=True,
            message_type=Gtk.MessageType.INFO if ok else Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.OK, text="Proton" if ok else "Not yet")
        dlg.format_secondary_text(msg)
        dlg.run()
        dlg.destroy()
        self.refresh()

    def enable_vm_gl(self):
        conf = gaming.load_conf()
        conf["HALCYON_VM_OPENGL"] = "1"
        gaming.save_conf(conf)
        self.refresh()


class GameHubApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="os.halcyon.GameHub")

    def do_startup(self):
        Gtk.Application.do_startup(self)
        hui.init_app("halcyon-gamehub", "Game Hub")

    def do_activate(self):
        win = self.get_active_window() or GameHub(self)
        win.show_all()
        win.present()


if __name__ == "__main__":
    sys.exit(GameHubApp().run(sys.argv))
