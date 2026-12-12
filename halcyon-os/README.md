# Halcyon OS

A Linux desktop that *feels* like macOS, with a few favourite Windows touches,
Steam gaming ready out of the box, and first-class VirtualBox support.

Halcyon is built on **Ubuntu 24.04 LTS**. It doesn't use or copy any Apple
software or artwork. The Halcyon apps, theme, window controls, wallpapers and
logo are original; app icons come from the open-source Papirus icon set.

## What it feels like

| From macOS (in spirit) | From Windows | Halcyon's own take |
|---|---|---|
| Top bar with a logo menu, the focused app's name, a clock and status icons | **Start menu** (first dock icon or the Super key): pinned apps, A–Z list, power | Coloured "bead" window controls that show glyphs on hover |
| Dock with magnification, running dots, a Trash at the end | **Window snapping**: drag to an edge, or Super+←/→/↑ | Accent colours, light/dark mode applied everywhere at once |
| **Beacon** search on Super+Space: apps, files, maths, system actions | **Activity** = Task Manager: Ctrl+Shift+Esc, *End Task*, a Startup Apps tab | Window buttons can sit left or right: your choice |
| **Control Center** with Wi-Fi/Bluetooth/Dark Mode/Do Not Disturb tiles and sliders | Explorer-style editable address bar in Files | Jotter notes are plain files in Documents/Jotter |
| Centered, rounded windows with soft shadows | Win+E, Win+D, Win+L, Win+I, Win+A, Win+Shift+S, Alt+F4 | Game Hub: one screen that makes Steam work |
| | Double-click `.exe` files to run them with Wine | |

### Halcyon apps (all original, Python + GTK)

| App | What it does |
|---|---|
| **Files** | File manager: favourites sidebar, icon/list views, search, copy/cut/paste, rename, Trash, compress, Get Info, editable address bar |
| **Beacon** | Instant search for apps, files, calculations (`2^10*3`), web search and actions like *Restart* or *Empty Trash* |
| **Start** | Start menu crossed with a launch grid; right-click to pin or add to the dock |
| **Control Center** | Quick toggles and sliders, dropped down from the top bar |
| **Settings** | Appearance, wallpaper, dock, gaming, plus shortcuts to network, sound, displays, printers, users and updates |
| **Activity** | Processes with *End Task*/*Force Quit*, live CPU/memory/network/disk graphs, startup apps |
| **Jotter** | Notes that save as you type |
| **Game Hub** | Checks Steam, 32-bit libraries, Proton, graphics and GameMode; fixes what it can; lists your games with Play buttons |
| **Welcome** | First-run tour: pick a look, learn the shortcuts, set up gaming, install |

Halcyon also includes GNOME Web (browser), Mousepad (text editor), Ristretto
(images), Celluloid (video), Calculator, Archive Manager, Document Viewer,
Disks, and Software (an App Store with Flathub).

## Steam games

* **Steam** is pre-installed, with the license answered at build time and the
  i386 (32-bit) graphics libraries Steam and most games need.
* **Proton** runs Windows games. In **Game Hub**, click *Turn On* under
  "Proton for all Windows games" (quit Steam first), or in Steam use
  *Settings ▸ Compatibility ▸ Enable Steam Play for all other titles*.
* Steam always starts through `halcyon-steam`, which detects the machine:
  * **Real PC:** DXVK/Vulkan is used as usual (full speed). For NVIDIA cards,
    install the driver via *Settings ▸ Software Update ▸ Additional Drivers*.
  * **VirtualBox / any VM:** VMs have no hardware Vulkan, so Halcyon sets
    `PROTON_USE_WINED3D=1` (DirectX → OpenGL, which VirtualBox's 3D
    acceleration can run). It also starts Steam with software UI compositing
    to avoid the "black Steam window" problem in VMs.
* If a game misbehaves, set its Steam *Launch Options* to
  `halcyon-game-run %command%`. This applies the same settings plus GameMode
  and the optional MangoHud overlay (*Settings ▸ Gaming*).

> **Be realistic about VMs:** VirtualBox has no GPU passthrough, so 3D games
> run far slower than on real hardware. Light and older games are playable.
> Modern AAA games need Halcyon installed on a real PC.

## VirtualBox

Halcyon includes the VirtualBox Guest Additions (`virtualbox-guest-utils` and
`virtualbox-guest-x11`), so these work straight away: the screen resizes with
the window, a shared clipboard, drag and drop, and shared folders (users are
added to the `vboxsf` group). The window manager draws its effects without 3D,
so the desktop stays smooth even without acceleration.

### Quick setup

```bash
# Linux / macOS host
./tools/create-virtualbox-vm.sh out/halcyon-os-1.0-amd64.iso
# Windows host (PowerShell)
powershell -ExecutionPolicy Bypass -File tools\create-virtualbox-vm.ps1 -Iso C:\path\halcyon-os-1.0-amd64.iso
```

### Manual setup

| Setting | Value |
|---|---|
| Type / Version | Linux / Ubuntu (64-bit) |
| Memory | 4 GB minimum, **8 GB+** for games |
| CPUs | 2 minimum, **4+** recommended |
| Disk | 25 GB minimum, **60 GB+** for Steam games (VDI, dynamically allocated) |
| Display ▸ Graphics Controller | **VMSVGA** |
| Display ▸ Video Memory | **128 MB** |
| Display ▸ Enable 3D Acceleration | **On** (needed for OpenGL in games) |
| System ▸ EFI | Either works; BIOS is the default |
| General ▸ Advanced ▸ Shared Clipboard / Drag'n'Drop | Bidirectional |

Boot the ISO, choose **Try or Install Halcyon OS**, then double-click
**Install Halcyon OS** on the desktop. If the screen stays black, reboot and
pick **safe graphics** in the boot menu.

## Building the ISO

You need an Ubuntu or Debian machine (a VM is fine) with about 25 GB free and
an internet connection.

```bash
sudo apt install debootstrap squashfs-tools xorriso grub-pc-bin \
     grub-efi-amd64-bin grub-common mtools dosfstools
sudo ./build.sh            # → out/halcyon-os-1.0-amd64.iso (+ .sha256)
```

| Command | Purpose |
|---|---|
| `sudo ./build.sh rootfs` | Build only the root filesystem in `work/chroot` |
| `sudo ./build.sh overlay` | Re-copy `overlay/` into an existing rootfs (seconds; for iterating on apps/themes) |
| `sudo ./build.sh iso` | Pack an existing rootfs into the ISO |
| `sudo ./build.sh clean` | Remove `work/` |

To write the ISO to a USB stick for a real PC, use balenaEtcher, Rufus (DD
mode) or `sudo dd if=out/halcyon-os-1.0-amd64.iso of=/dev/sdX bs=4M status=progress`.
The ISO boots on both BIOS and UEFI machines. Secure Boot must be off, because
Halcyon's boot loader is not signed.

## Layout of this folder

```
build.sh                 builds the ISO (debootstrap → chroot → squashfs → GRUB ISO)
chroot-setup.sh          runs inside the new system: packages, overlay, branding
config/                  build settings, package lists, ISO boot menu
overlay/                 files copied as-is into the system
  usr/lib/halcyon/       the Halcyon apps (Python/GTK 3)
  usr/bin/               launchers: halcyon-files, halcyon-steam, ...
  usr/share/themes/      Halcyon + Halcyon-Dark GTK themes
  usr/share/backgrounds/ wallpapers (SVG, rendered to PNG at build time)
  etc/xdg/xfce4/         top bar, shortcuts, window manager defaults
  etc/dconf/             dock and GTK4 defaults
  etc/calamares/         graphical installer settings and branding
tools/
  gen-xfwm4-theme.py     generates the window-frame themes
  create-virtualbox-vm.* one-command VirtualBox VM setup
```

## Under the hood

Halcyon's shell is made of Xfce's window manager (xfwm4), panel, desktop and
settings daemons, plus Plank for the dock, all configured and themed to fit
together. LightDM with slick-greeter shows the login screen. Casper runs the
live session, and Calamares installs the system. Everything else is a normal
Ubuntu 24.04 system that gets security updates from Ubuntu.

## Keyboard shortcuts

| Keys | Action |
|---|---|
| Super | Start menu |
| Super+Space, Alt+F2, Super+R | Beacon search |
| Super+E | Files |
| Super+I / Super+A | Settings / Control Center |
| Super+L | Lock |
| Super+D | Show desktop |
| Super+← / → / ↑ / ↓ | Snap left / right, maximise, minimise |
| Ctrl+Super+← / → | Previous / next desktop |
| Alt+Tab, Super+Tab | Switch windows |
| Ctrl+Shift+Esc, Ctrl+Alt+Del | Activity (task manager) |
| Print, Super+Shift+S, Super+Shift+4 | Screenshot: screen / area / area |
| Super+T, Ctrl+Alt+T | Terminal |
| Alt+F4 | Close window |
