#!/bin/bash
# Build the Halcyon OS live/installer ISO.
#
#   sudo ./build.sh            full build -> out/halcyon-os-1.0-amd64.iso
#   sudo ./build.sh rootfs     only (re)build the root filesystem
#   sudo ./build.sh overlay    re-apply overlay/ to an existing rootfs (fast)
#   sudo ./build.sh iso        only pack an existing rootfs into an ISO
#   sudo ./build.sh clean      delete the work directory
#
# Needs an Ubuntu/Debian build machine (or VM) with ~25 GB free and:
#   sudo apt install debootstrap squashfs-tools xorriso grub-pc-bin \
#        grub-efi-amd64-bin grub-common mtools dosfstools
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/config/build.conf"
WORK=${WORK:-$HERE/work}
CHROOT=$WORK/chroot
ISODIR=$WORK/iso
OUT=$HERE/out

log() { printf '\n\033[1;32m### %s\033[0m\n' "$*"; }
die() { printf '\033[1;31mError: %s\033[0m\n' "$*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "run as root (sudo ./build.sh)"
for tool in debootstrap mksquashfs xorriso grub-mkrescue mformat; do
    command -v "$tool" >/dev/null || die "missing '$tool' (see the header of this script)"
done
[ -d /usr/lib/grub/i386-pc ] || die "missing grub-pc-bin (needed for BIOS boot)"
[ -d /usr/lib/grub/x86_64-efi ] || die "missing grub-efi-amd64-bin (needed for UEFI boot)"

MOUNTS=(dev dev/pts proc sys run)
mount_chroot() {
    for m in "${MOUNTS[@]}"; do
        mountpoint -q "$CHROOT/$m" || mount --bind "/$m" "$CHROOT/$m"
    done
    cp -L /etc/resolv.conf "$CHROOT/etc/resolv.conf.build" 2>/dev/null || true
    if [ -f "$CHROOT/etc/resolv.conf.build" ]; then
        mv "$CHROOT/etc/resolv.conf" "$CHROOT/etc/resolv.conf.orig" 2>/dev/null || true
        mv "$CHROOT/etc/resolv.conf.build" "$CHROOT/etc/resolv.conf"
    fi
}
umount_chroot() {
    for ((i=${#MOUNTS[@]}-1; i>=0; i--)); do
        mountpoint -q "$CHROOT/${MOUNTS[$i]}" && umount -l "$CHROOT/${MOUNTS[$i]}" || true
    done
    if [ -e "$CHROOT/etc/resolv.conf.orig" ] || [ -L "$CHROOT/etc/resolv.conf.orig" ]; then
        rm -f "$CHROOT/etc/resolv.conf"
        mv "$CHROOT/etc/resolv.conf.orig" "$CHROOT/etc/resolv.conf"
    fi
}
trap umount_chroot EXIT

copy_build_files() {
    rm -rf "$CHROOT/tmp/halcyon-build"
    mkdir -p "$CHROOT/tmp/halcyon-build"
    cp -a "$HERE/config" "$HERE/overlay" "$HERE/tools" "$HERE/chroot-setup.sh" \
        "$CHROOT/tmp/halcyon-build/"
}

build_rootfs() {
    if [ ! -x "$CHROOT/usr/bin/apt-get" ]; then
        log "Bootstrapping Ubuntu $SUITE ($ARCH)"
        mkdir -p "$CHROOT"
        debootstrap --arch="$ARCH" --components=main,restricted,universe,multiverse \
            "$SUITE" "$CHROOT" "$MIRROR"
    fi
    mount_chroot
    copy_build_files
    log "Configuring the system inside the chroot"
    chroot "$CHROOT" /bin/bash /tmp/halcyon-build/chroot-setup.sh
    rm -rf "$CHROOT/tmp/halcyon-build"
    umount_chroot
}

reapply_overlay() {
    [ -x "$CHROOT/usr/bin/apt-get" ] || die "no rootfs yet; run ./build.sh rootfs"
    log "Re-applying overlay"
    cp -a "$HERE/overlay/." "$CHROOT/"
    mount_chroot
    copy_build_files
    chroot "$CHROOT" /bin/sh -c '
        python3 /tmp/halcyon-build/tools/gen-xfwm4-theme.py /usr/share/themes >/dev/null
        dconf update; update-desktop-database -q /usr/share/applications || true
        gtk-update-icon-cache -f /usr/share/icons/hicolor >/dev/null || true'
    rm -rf "$CHROOT/tmp/halcyon-build"
    umount_chroot
}

build_iso() {
    [ -x "$CHROOT/usr/bin/apt-get" ] || die "no rootfs yet; run ./build.sh rootfs"
    log "Preparing ISO tree"
    rm -rf "$ISODIR"
    mkdir -p "$ISODIR/casper" "$ISODIR/boot/grub" "$ISODIR/.disk" "$OUT"
    kernel=$(ls -1 "$CHROOT"/boot/vmlinuz-* | sort -V | tail -n1)
    initrd=$(ls -1 "$CHROOT"/boot/initrd.img-* | sort -V | tail -n1)
    cp "$kernel" "$ISODIR/casper/vmlinuz"
    cp "$initrd" "$ISODIR/casper/initrd"

    chroot "$CHROOT" dpkg-query -W --showformat='${Package} ${Version}\n' \
        > "$ISODIR/casper/filesystem.manifest"
    # Packages the installer removes from the installed system:
    printf 'casper\ncalamares\n' > "$ISODIR/casper/filesystem.manifest-remove"
    du -sx --block-size=1 "$CHROOT" | cut -f1 > "$ISODIR/casper/filesystem.size"

    log "Compressing root filesystem (this takes a while)"
    # shellcheck disable=SC2086
    mksquashfs "$CHROOT" "$ISODIR/casper/filesystem.squashfs" -noappend \
        -comp $SQUASHFS_COMP -b 1M -wildcards \
        -e 'proc/*' 'sys/*' 'dev/*' 'run/*' 'tmp/*' 'boot/efi/*' 'var/cache/apt/archives/*.deb'

    echo "$OS_NAME $OS_VERSION \"$OS_CODENAME\" - Release $ARCH ($(date +%Y%m%d))" \
        > "$ISODIR/.disk/info"
    touch "$ISODIR/.disk/base_installable"
    echo "full_cd/single" > "$ISODIR/.disk/cd_type"

    cp "$HERE/config/grub.cfg" "$ISODIR/boot/grub/grub.cfg"
    sed -i "s/@OS_NAME@/$OS_NAME/g" "$ISODIR/boot/grub/grub.cfg"
    mkdir -p "$ISODIR/boot/grub/fonts"
    cp /usr/share/grub/unicode.pf2 "$ISODIR/boot/grub/fonts/" 2>/dev/null || true

    log "Writing hybrid BIOS + UEFI ISO"
    grub-mkrescue -o "$OUT/$ISO_NAME" "$ISODIR" -- \
        -volid "$ISO_LABEL" -iso-level 3
    (cd "$OUT" && sha256sum "$ISO_NAME" > "$ISO_NAME.sha256")
    log "Done: $OUT/$ISO_NAME ($(du -h "$OUT/$ISO_NAME" | cut -f1))"
}

case "${1:-all}" in
    all)     build_rootfs; build_iso ;;
    rootfs)  build_rootfs ;;
    overlay) reapply_overlay ;;
    iso)     build_iso ;;
    clean)   umount_chroot; rm -rf "$WORK"; log "Cleaned $WORK" ;;
    *)       sed -n '2,12p' "$0"; exit 2 ;;
esac
