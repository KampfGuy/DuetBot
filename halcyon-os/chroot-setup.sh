#!/bin/bash
# Runs INSIDE the target root filesystem (via chroot) during ./build.sh.
# Installs packages, applies the Halcyon overlay and branding.
set -euo pipefail

B=/tmp/halcyon-build
. "$B/config/build.conf"
export DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8 LANG=C.UTF-8
APT="apt-get -y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold"

log() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }

# Never start services inside the chroot.
printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d
chmod +x /usr/sbin/policy-rc.d

log "APT sources"
cat > /etc/apt/sources.list <<EOF
deb $MIRROR $SUITE main restricted universe multiverse
deb $MIRROR $SUITE-updates main restricted universe multiverse
deb $MIRROR $SUITE-backports main restricted universe multiverse
deb $SECURITY_MIRROR $SUITE-security main restricted universe multiverse
EOF
# Halcyon ships no snaps: keep snapd out (Firefox/Chromium debs pull it in).
cat > /etc/apt/preferences.d/no-snapd <<'EOF'
Package: snapd
Pin: release *
Pin-Priority: -10
EOF
dpkg --add-architecture i386
apt-get update

log "Base system"
echo "halcyon" > /etc/hostname
printf '127.0.0.1 localhost\n127.0.1.1 halcyon\n::1 localhost ip6-localhost ip6-loopback\n' > /etc/hosts
$APT install locales tzdata debconf-utils
sed -i 's/^# *en_US.UTF-8/en_US.UTF-8/' /etc/locale.gen
locale-gen en_US.UTF-8
update-locale LANG=en_US.UTF-8
$APT dist-upgrade

log "Pre-answering installer questions"
debconf-set-selections <<'EOF'
steam steam/question select I AGREE
steam steam/license note
steam-installer steam/question select I AGREE
steam-installer steam/license note
keyboard-configuration keyboard-configuration/layoutcode string us
keyboard-configuration keyboard-configuration/modelcode string pc105
tzdata tzdata/Areas select Etc
tzdata tzdata/Zones/Etc select UTC
lightdm shared/default-x-display-manager select lightdm
ttf-mscorefonts-installer msttcorefonts/accepted-mscorefonts-eula boolean true
EOF

log "Installing required packages"
mapfile -t REQUIRED < <(grep -vE '^\s*(#|$)' "$B/config/packages.list")
$APT install "${REQUIRED[@]}"

log "Installing optional packages"
mapfile -t OPTIONAL < <(grep -vE '^\s*(#|$)' "$B/config/packages-optional.list")
if ! $APT install "${OPTIONAL[@]}"; then
    for p in "${OPTIONAL[@]}"; do
        $APT install "$p" || echo "!! optional package unavailable, skipped: $p"
    done
fi
# Remove anything that pulled in snapd/ubuntu-session bits by recommendation.
$APT purge snapd 2>/dev/null || true

log "Applying Halcyon overlay"
cp -a "$B/overlay/." /
chmod 0755 /usr/bin/halcyon-* /usr/lib/halcyon/active-app /usr/lib/halcyon/login-tasks
python3 -m compileall -q /usr/lib/halcyon || true

log "Generating window-frame themes"
python3 "$B/tools/gen-xfwm4-theme.py" /usr/share/themes

log "Rendering branding images"
SRC=/usr/share/halcyon/branding-src
LOGO=/usr/share/icons/hicolor/scalable/apps/halcyon-logo.svg
for s in 16 22 24 32 48 64 128 256; do
    mkdir -p /usr/share/icons/hicolor/${s}x${s}/apps
    rsvg-convert -w $s -h $s "$LOGO" -o /usr/share/icons/hicolor/${s}x${s}/apps/halcyon-logo.png
done
rsvg-convert -w 256 -h 256 "$LOGO" -o /usr/share/pixmaps/halcyon-logo.png
rsvg-convert -w 320 -h 64 "$SRC/wordmark.svg" -o /usr/share/pixmaps/halcyon-wordmark.png
for w in tidal dusk aurora; do
    rsvg-convert -w 2560 -h 1600 /usr/share/backgrounds/halcyon/$w.svg \
        -o /usr/share/backgrounds/halcyon/$w.png
done
P=/usr/share/plymouth/themes/halcyon
rsvg-convert -w 128 -h 128 "$LOGO" -o $P/logo.png
rsvg-convert -w 12 -h 12 "$SRC/dot.svg" -o $P/dot.png
CB=/etc/calamares/branding/halcyon
rsvg-convert -w 128 -h 128 "$LOGO" -o $CB/logo.png
rsvg-convert -w 256 -h 256 "$LOGO" -o $CB/welcome.png
for i in 1 2 3; do rsvg-convert -w 800 -h 440 "$SRC/slide$i.svg" -o $CB/slide$i.png; done
gtk-update-icon-cache -f /usr/share/icons/hicolor || true

# xfdesktop's built-in fallback wallpaper -> Halcyon's, so every monitor
# (whatever its name) starts with it.
for f in /usr/share/backgrounds/xfce/xfce-shapes.svg /usr/share/backgrounds/xfce/xfce-x.svg \
         /usr/share/backgrounds/xfce/xfce-verticals.png /usr/share/backgrounds/xfce/xfce-blue.jpg; do
    if [ -e "$f" ] && ! dpkg-divert --list "$f" | grep -q .; then
        dpkg-divert --local --rename --add "$f"
        ln -sf /usr/share/backgrounds/halcyon/tidal.png "$f"
    fi
done

log "System identity"
if ! dpkg-divert --list /usr/lib/os-release | grep -q .; then
    dpkg-divert --local --rename --add /usr/lib/os-release
fi
cat > /usr/lib/os-release <<EOF
PRETTY_NAME="$OS_NAME $OS_VERSION ($OS_CODENAME)"
NAME="$OS_NAME"
VERSION_ID="$OS_VERSION"
VERSION="$OS_VERSION ($OS_CODENAME)"
VERSION_CODENAME=$SUITE
ID=halcyon
ID_LIKE="ubuntu debian"
HOME_URL="https://ubuntu.com/"
SUPPORT_URL="https://help.ubuntu.com/"
BUG_REPORT_URL="https://bugs.launchpad.net/ubuntu/"
UBUNTU_CODENAME=$SUITE
LOGO=halcyon-logo
EOF
ln -sf ../usr/lib/os-release /etc/os-release
printf '%s %s \\n \\l\n\n' "$OS_NAME" "$OS_VERSION" > /etc/issue

log "Desktop defaults"
dconf update
glib-compile-schemas /usr/share/glib-2.0/schemas
update-desktop-database -q /usr/share/applications /usr/local/share/applications || true
# Hide Thunar from menus: Halcyon Files is the file manager (xfdesktop still
# uses Thunar's D-Bus service behind the scenes).
for app in thunar thunar-bulk-rename thunar-settings xfce4-file-manager \
           xfce4-terminal-emulator xfce4-web-browser xfce4-mail-reader \
           debian-xterm debian-uxterm display-im6.q16 xfce4-run; do
    if [ -f /usr/share/applications/$app.desktop ]; then
        sed -e '/^NoDisplay=/d' -e 's/^\[Desktop Entry\]$/[Desktop Entry]\nNoDisplay=true/' \
            /usr/share/applications/$app.desktop > /usr/local/share/applications/$app.desktop
    fi
done
# Friendlier names for a few stock apps.
for pair in "xfce4-terminal:Terminal" "org.xfce.mousepad:Text Editor" "org.xfce.ristretto:Image Viewer"; do
    id=${pair%%:*}; name=${pair#*:}
    if [ -f /usr/share/applications/$id.desktop ]; then
        sed "0,/^Name=/s/^Name=.*/Name=$name/" /usr/share/applications/$id.desktop > /usr/local/share/applications/$id.desktop
    fi
done
# Default session for LightDM & casper's live autologin.
mkdir -p /var/lib/AccountsService/users
update-alternatives --set x-session-manager /usr/bin/xfce4-session 2>/dev/null || true
systemctl enable halcyon-flathub.service || true
# VirtualBox shared folders: give the live user and new users access.
groupadd -f -r vboxsf
sed -i 's/^#\?EXTRA_GROUPS=.*/EXTRA_GROUPS="vboxsf"/; s/^#\?ADD_EXTRA_GROUPS=.*/ADD_EXTRA_GROUPS=1/' /etc/adduser.conf

log "Boot splash"
update-alternatives --install /usr/share/plymouth/themes/default.plymouth default.plymouth \
    /usr/share/plymouth/themes/halcyon/halcyon.plymouth 200
update-alternatives --set default.plymouth /usr/share/plymouth/themes/halcyon/halcyon.plymouth

log "Initramfs (with casper live-boot support)"
update-initramfs -c -k all 2>/dev/null || update-initramfs -u -k all

log "Cleaning up"
apt-get clean
rm -rf /var/lib/apt/lists/* /var/tmp/*
find /tmp -mindepth 1 -maxdepth 1 ! -name halcyon-build -exec rm -rf {} +
rm -f /usr/sbin/policy-rc.d
truncate -s 0 /etc/machine-id
rm -f /var/lib/dbus/machine-id
find /var/log -type f -exec truncate -s 0 {} +
log "Root filesystem ready"
