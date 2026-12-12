"""Shared helpers for Halcyon OS desktop apps (GTK 3)."""

import json
import os
import shutil
import subprocess

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

OS_NAME = "Halcyon OS"
OS_VERSION = "1.0"
OS_CODENAME = "Driftwood"

CONFIG_DIR = os.path.join(GLib.get_user_config_dir(), "halcyon")
DATA_DIR = os.path.join(GLib.get_user_data_dir(), "halcyon")

# Extra styling shared by every Halcyon app. The theme (Halcyon / Halcyon-Dark)
# does most of the work; this adds app-specific classes.
APP_CSS = b"""
.hc-sidebar { background-color: alpha(@theme_fg_color, 0.04); }
.hc-sidebar row { border-radius: 7px; margin: 1px 8px; padding: 5px 8px; }
.hc-sidebar-title { font-size: 0.78em; font-weight: 700; opacity: 0.55;
                    margin: 12px 18px 4px 18px; }
.hc-big-entry { font-size: 1.6em; padding: 10px 14px; border-radius: 12px; }
.hc-popup { border-radius: 16px; }
.hc-tile { border-radius: 14px; padding: 10px;
           background-color: alpha(@theme_fg_color, 0.06); }
.hc-tile.active { background-color: @halcyon_accent; color: white; }
.hc-heading { font-size: 1.5em; font-weight: 700; }
.hc-subtle { opacity: 0.65; }
.hc-card { border-radius: 12px; padding: 14px;
           background-color: alpha(@theme_fg_color, 0.05); }
.hc-app-button { border-radius: 12px; padding: 8px; background: none;
                 border: none; box-shadow: none; }
.hc-app-button:hover { background-color: alpha(@theme_fg_color, 0.08); }
.hc-swatch { border-radius: 99px; min-width: 26px; min-height: 26px;
             padding: 0; border: 2px solid transparent; }
.hc-swatch.selected { border-color: @theme_fg_color; }
.hc-result row { border-radius: 9px; padding: 6px 10px; margin: 1px 6px; }
.hc-result row:selected { background-color: @halcyon_accent; color: white; }
"""

_css_loaded = False


def load_css():
    global _css_loaded
    if _css_loaded:
        return
    provider = Gtk.CssProvider()
    # The accent colour normally comes from the Halcyon theme; define a
    # fallback so the apps still render on other themes.
    fallback = Gtk.CssProvider()
    fallback.load_from_data(b"@define-color halcyon_accent #3478f6;")
    screen = Gdk.Screen.get_default()
    Gtk.StyleContext.add_provider_for_screen(
        screen, fallback, Gtk.STYLE_PROVIDER_PRIORITY_FALLBACK)
    provider.load_from_data(APP_CSS)
    Gtk.StyleContext.add_provider_for_screen(
        screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    _css_loaded = True


def init_app(prgname, display_name):
    GLib.set_prgname(prgname)
    GLib.set_application_name(display_name)
    # WM_CLASS must match StartupWMClass in the .desktop file so the dock
    # and the top bar recognise the window.
    Gdk.set_program_class(prgname)
    load_css()


# ---------------------------------------------------------------- settings

def _settings_path(name):
    return os.path.join(CONFIG_DIR, name + ".json")


def load_settings(name, defaults=None):
    data = dict(defaults or {})
    try:
        with open(_settings_path(name), encoding="utf-8") as fh:
            data.update(json.load(fh))
    except (OSError, ValueError):
        pass
    return data


def save_settings(name, data):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = _settings_path(name) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    os.replace(tmp, _settings_path(name))


# ------------------------------------------------------------ system bits

def have(cmd):
    return shutil.which(cmd) is not None


def spawn(argv):
    """Start a program detached from this app."""
    try:
        subprocess.Popen(argv, start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def run(argv, timeout=5):
    """Run a command and return stdout ('' on any failure)."""
    try:
        return subprocess.run(argv, capture_output=True, text=True,
                              timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def virtualization():
    """Return e.g. 'oracle' (VirtualBox), 'kvm', or '' for bare metal."""
    out = run(["systemd-detect-virt", "--vm"]).strip()
    return "" if out in ("", "none") else out


def is_virtualbox():
    return virtualization() == "oracle"


def is_live_session():
    try:
        with open("/proc/cmdline", encoding="utf-8") as fh:
            return "boot=casper" in fh.read()
    except OSError:
        return False


def xfconf_get(channel, prop, default=None):
    out = run(["xfconf-query", "-c", channel, "-p", prop])
    return out.strip() if out else default


def xfconf_set(channel, prop, value):
    if isinstance(value, bool):
        vtype, value = "bool", "true" if value else "false"
    elif isinstance(value, int):
        vtype, value = "int", str(value)
    else:
        vtype, value = "string", str(value)
    run(["xfconf-query", "-c", channel, "-p", prop, "-n", "-t", vtype,
         "-s", value])


def launch_app(app_info):
    try:
        app_info.launch([], Gdk.Display.get_default().get_app_launch_context())
        return True
    except GLib.Error:
        return False


def launch_desktop_id(desktop_id):
    try:
        info = Gio.DesktopAppInfo.new(desktop_id)
    except TypeError:
        info = None
    if info is None:
        return False
    return launch_app(info)


def all_apps():
    apps = [a for a in Gio.AppInfo.get_all() if a.should_show()]
    apps.sort(key=lambda a: a.get_display_name().lower())
    return apps


def icon_widget(gicon_or_name, size):
    if isinstance(gicon_or_name, str):
        img = Gtk.Image.new_from_icon_name(gicon_or_name, Gtk.IconSize.DIALOG)
    elif gicon_or_name is not None:
        img = Gtk.Image.new_from_gicon(gicon_or_name, Gtk.IconSize.DIALOG)
    else:
        img = Gtk.Image.new_from_icon_name("application-x-executable",
                                           Gtk.IconSize.DIALOG)
    img.set_pixel_size(size)
    return img


def place_popup(window, width, height, where):
    """Position an undecorated popup on the monitor under the pointer.

    where: 'top-center', 'top-right', 'bottom-center'
    """
    display = Gdk.Display.get_default()
    seat = display.get_default_seat()
    _, px, py = seat.get_pointer().get_position()
    monitor = display.get_monitor_at_point(px, py) or display.get_monitor(0)
    geo = monitor.get_workarea()
    if where == "top-right":
        x = geo.x + geo.width - width - 8
        y = geo.y + 6
    elif where == "bottom-center":
        x = geo.x + (geo.width - width) // 2
        y = geo.y + geo.height - height - 96  # sit above the dock
    else:  # top-center
        x = geo.x + (geo.width - width) // 2
        y = geo.y + int(geo.height * 0.18)
    window.move(max(geo.x, x), max(geo.y, y))


def make_popup_window(app, width, height):
    """An undecorated, translucent-friendly popup that closes on focus loss."""
    win = Gtk.ApplicationWindow(application=app)
    win.set_decorated(False)
    win.set_skip_taskbar_hint(True)
    win.set_skip_pager_hint(True)
    win.set_keep_above(True)
    win.set_type_hint(Gdk.WindowTypeHint.DIALOG)
    win.set_default_size(width, height)
    win.get_style_context().add_class("hc-popup")
    screen = win.get_screen()
    visual = screen.get_rgba_visual()
    if visual is not None and screen.is_composited():
        win.set_visual(visual)
    return win


def show_error(parent, title, text):
    dlg = Gtk.MessageDialog(transient_for=parent, modal=True,
                            message_type=Gtk.MessageType.ERROR,
                            buttons=Gtk.ButtonsType.OK, text=title)
    dlg.format_secondary_text(text)
    dlg.run()
    dlg.destroy()


def human_size(num):
    for unit in ("bytes", "KB", "MB", "GB", "TB"):
        if abs(num) < 1000 or unit == "TB":
            if unit == "bytes":
                return f"{int(num)} {unit}"
            return f"{num:.1f} {unit}"
        num /= 1000.0
    return f"{num:.1f} TB"
