#!/usr/bin/env python3
"""halcyon-appearance: switch light/dark mode, accent colour, wallpaper and
window-button placement across GTK, xfwm4, the top bar and the dock.

Usage:
  halcyon-appearance light | dark | toggle
  halcyon-appearance accent '#3478f6'
  halcyon-appearance wallpaper /path/to/image
  halcyon-appearance buttons left | right
  halcyon-appearance apply          # re-apply saved settings (run at login)
  halcyon-appearance status
"""

import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import halcyon_ui as hui  # noqa: E402

DEFAULTS = {
    "dark": False,
    "accent": "#3478f6",
    "wallpaper": "/usr/share/backgrounds/halcyon/tidal.png",
    "wallpaper_dark": "/usr/share/backgrounds/halcyon/dusk.png",
    "follow_mode_wallpaper": True,
    "buttons": "left",
}
ACCENTS = {
    "Blue": "#3478f6", "Violet": "#8e5cf7", "Pink": "#e8508a",
    "Coral": "#f0643c", "Amber": "#e8a317", "Green": "#3aa856",
    "Teal": "#1aa6b0", "Graphite": "#7b7f87",
}
PLANK = "net.launchpad.plank.dock.settings:/net/launchpad/plank/docks/dock1/"
GTK_CSS = os.path.expanduser("~/.config/gtk-3.0/gtk.css")
MARK_BEGIN = "/* halcyon-accent-begin */"
MARK_END = "/* halcyon-accent-end */"


def load():
    return hui.load_settings("appearance", DEFAULTS)


def save(cfg):
    hui.save_settings("appearance", cfg)


def gsettings(schema, key, value):
    hui.run(["gsettings", "set", schema, key, value])


def apply_mode(cfg):
    dark = cfg["dark"]
    theme = "Halcyon-Dark" if dark else "Halcyon"
    hui.xfconf_set("xsettings", "/Net/ThemeName", theme)
    hui.xfconf_set("xfwm4", "/general/theme", theme)
    hui.xfconf_set("xfce4-panel", "/panels/dark-mode", dark)
    hui.xfconf_set("xfce4-notifyd", "/theme", theme)
    gsettings(PLANK, "theme", theme)
    # GTK4 / libadwaita apps (Software, Web, Calculator) follow this key.
    gsettings("org.gnome.desktop.interface", "color-scheme",
              "prefer-dark" if dark else "default")
    gsettings("org.gnome.desktop.interface", "gtk-theme", theme)
    rgba = (0.11, 0.11, 0.13, 0.78) if dark else (0.97, 0.97, 0.98, 0.72)
    hui.run(["xfconf-query", "-c", "xfce4-panel", "-p",
             "/panels/panel-1/background-rgba", "-n",
             "-t", "double", "-t", "double", "-t", "double", "-t", "double",
             "-s", str(rgba[0]), "-s", str(rgba[1]), "-s", str(rgba[2]),
             "-s", str(rgba[3])])
    if cfg.get("follow_mode_wallpaper", True):
        apply_wallpaper(cfg["wallpaper_dark"] if dark else cfg["wallpaper"])


def apply_accent(cfg, reload_theme=True):
    color = cfg["accent"]
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        return
    os.makedirs(os.path.dirname(GTK_CSS), exist_ok=True)
    try:
        with open(GTK_CSS, encoding="utf-8") as fh:
            css = fh.read()
    except OSError:
        css = ""
    css = re.sub(re.escape(MARK_BEGIN) + ".*?" + re.escape(MARK_END) + "\n?",
                 "", css, flags=re.S)
    block = (f"{MARK_BEGIN}\n@define-color halcyon_accent {color};\n"
             f"@define-color theme_selected_bg_color {color};\n{MARK_END}\n")
    with open(GTK_CSS, "w", encoding="utf-8") as fh:
        fh.write(block + css)
    if reload_theme:
        # GTK re-reads gtk.css when the theme name changes; bounce it.
        theme = "Halcyon-Dark" if cfg["dark"] else "Halcyon"
        hui.xfconf_set("xsettings", "/Net/ThemeName", "Adwaita")
        time.sleep(0.3)
        hui.xfconf_set("xsettings", "/Net/ThemeName", theme)


def monitor_names():
    names = set()
    out = hui.run(["xrandr", "--listactivemonitors"])
    for line in out.splitlines()[1:]:
        parts = line.split()
        if parts:
            names.add(parts[-1])
    props = hui.run(["xfconf-query", "-c", "xfce4-desktop", "-l"])
    for prop in props.splitlines():
        m = re.match(r"/backdrop/screen0/monitor([^/]+)/workspace0/last-image",
                     prop)
        if m:
            names.add(m.group(1))
    return names or {"0", "Virtual-1", "Virtual1"}


def apply_wallpaper(path):
    if not os.path.exists(path):
        return
    for mon in monitor_names():
        base = f"/backdrop/screen0/monitor{mon}/workspace0"
        hui.xfconf_set("xfce4-desktop", base + "/last-image", path)
        # 5 = zoomed (fill the screen, keep aspect ratio)
        hui.xfconf_set("xfce4-desktop", base + "/image-style", 5)


def apply_buttons(cfg):
    if cfg["buttons"] == "right":
        wm, gtk = "O|HMC", "menu:minimize,maximize,close"
    else:
        wm, gtk = "CHM|", "close,minimize,maximize:menu"
    hui.xfconf_set("xfwm4", "/general/button_layout", wm)
    hui.xfconf_set("xsettings", "/Gtk/DecorationLayout", gtk)
    gsettings("org.gnome.desktop.wm.preferences", "button-layout", gtk)


def apply_all(cfg):
    apply_mode(cfg)
    apply_accent(cfg, reload_theme=False)
    apply_buttons(cfg)
    if not cfg.get("follow_mode_wallpaper", True):
        apply_wallpaper(cfg["wallpaper"])


def main(argv):
    cfg = load()
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    cmd = argv[0]
    if cmd in ("light", "dark", "toggle"):
        cfg["dark"] = (not cfg["dark"]) if cmd == "toggle" else cmd == "dark"
        save(cfg)
        apply_mode(cfg)
    elif cmd == "accent" and len(argv) > 1:
        cfg["accent"] = ACCENTS.get(argv[1].capitalize(), argv[1])
        save(cfg)
        apply_accent(cfg)
    elif cmd == "wallpaper" and len(argv) > 1:
        path = os.path.abspath(argv[1])
        cfg["wallpaper"] = path
        cfg["follow_mode_wallpaper"] = False
        save(cfg)
        apply_wallpaper(path)
    elif cmd == "buttons" and len(argv) > 1 and argv[1] in ("left", "right"):
        cfg["buttons"] = argv[1]
        save(cfg)
        apply_buttons(cfg)
    elif cmd == "apply":
        apply_all(cfg)
    elif cmd == "status":
        for k, v in cfg.items():
            print(f"{k}: {v}")
    else:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
