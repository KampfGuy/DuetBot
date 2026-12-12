#!/usr/bin/env python3
"""About This Computer."""

import os
import platform
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import halcyon_ui as hui  # noqa: E402
from halcyon_ui import GLib, Gtk  # noqa: E402

VIRT_NAMES = {"oracle": "VirtualBox", "kvm": "KVM / QEMU", "qemu": "QEMU",
              "vmware": "VMware", "microsoft": "Hyper-V", "xen": "Xen"}


def cpu_name():
    try:
        for line in open("/proc/cpuinfo"):
            if line.startswith("model name"):
                return re.sub(r"\s+", " ", line.split(":", 1)[1]).strip()
    except OSError:
        pass
    return platform.processor() or "Unknown"


def memory():
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemTotal"):
                kb = int(line.split()[1])
                return f"{kb / 1024 / 1024:.1f} GB"
    except OSError:
        pass
    return "?"


def graphics():
    out = hui.run(["glxinfo", "-B"])
    m = re.search(r"OpenGL renderer string:\s*(.+)", out)
    if m:
        return m.group(1).strip()
    out = hui.run(["lspci"])
    m = re.search(r"VGA compatible controller:\s*(.+)", out)
    return m.group(1).strip() if m else "Unknown"


def disk():
    try:
        st = os.statvfs("/")
        total = st.f_blocks * st.f_frsize
        free = st.f_bavail * st.f_frsize
        return f"{hui.human_size(free)} available of {hui.human_size(total)}"
    except OSError:
        return "?"


def build_about_widget():
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    box.set_halign(Gtk.Align.CENTER)
    box.set_margin_top(24)
    box.set_margin_bottom(24)
    logo = hui.icon_widget("halcyon-logo", 112)
    box.pack_start(logo, False, False, 0)
    title = Gtk.Label()
    title.set_markup(f"<span size='xx-large' weight='bold'>{hui.OS_NAME}</span>")
    box.pack_start(title, False, False, 0)
    ver = Gtk.Label(label=f"Version {hui.OS_VERSION} “{hui.OS_CODENAME}”")
    ver.get_style_context().add_class("hc-subtle")
    box.pack_start(ver, False, False, 0)

    grid = Gtk.Grid(column_spacing=16, row_spacing=6, margin_top=14)
    virt = hui.virtualization()
    rows = [
        ("Processor", cpu_name()),
        ("Memory", memory()),
        ("Graphics", graphics()),
        ("Storage", disk()),
        ("Kernel", platform.release()),
        ("Computer", VIRT_NAMES.get(virt, virt.title()) + " virtual machine"
         if virt else (hui.run(["cat", "/sys/class/dmi/id/product_name"]).strip()
                       or "This PC")),
        ("Base", "Ubuntu 24.04 LTS"),
    ]
    for i, (k, v) in enumerate(rows):
        kl = Gtk.Label(label=k, xalign=1)
        kl.set_markup(f"<b>{GLib.markup_escape_text(k)}</b>")
        grid.attach(kl, 0, i, 1, 1)
        vl = Gtk.Label(label=v, xalign=0, selectable=True, ellipsize=3,
                       max_width_chars=48)
        grid.attach(vl, 1, i, 1, 1)
    box.pack_start(grid, False, False, 0)

    buttons = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER, margin_top=16)
    more = Gtk.Button(label="System Report…")
    more.connect("clicked", lambda *_: hui.spawn(
        ["xfce4-terminal", "--hold", "-T", "System Report", "-x",
         "sh", "-c", "inxi -Fxz 2>/dev/null || (lscpu; free -h; lsblk; lspci)"]))
    buttons.pack_start(more, False, False, 0)
    upd = Gtk.Button(label="Software Update…")
    upd.connect("clicked", lambda *_: hui.spawn(
        ["gnome-software", "--mode=updates"]))
    buttons.pack_start(upd, False, False, 0)
    box.pack_start(buttons, False, False, 0)
    return box


class AboutApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="os.halcyon.About")

    def do_startup(self):
        Gtk.Application.do_startup(self)
        hui.init_app("halcyon-about", "About This Computer")

    def do_activate(self):
        win = self.get_active_window()
        if win is None:
            win = Gtk.ApplicationWindow(application=self,
                                        title="About This Computer")
            win.set_titlebar(Gtk.HeaderBar(show_close_button=True,
                                           title="About This Computer"))
            win.set_resizable(False)
            win.set_default_size(520, -1)
            win.add(build_about_widget())
        win.show_all()
        win.present()


if __name__ == "__main__":
    sys.exit(AboutApp().run(sys.argv))
