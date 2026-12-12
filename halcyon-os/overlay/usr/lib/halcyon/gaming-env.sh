# Sourced by halcyon-steam, halcyon-game-run and the Halcyon session.
# Picks the best graphics path for Proton on this machine.
HALCYON_VM_OPENGL=1
HALCYON_GAMEMODE=1
HALCYON_MANGOHUD=0
_hc_conf="${XDG_CONFIG_HOME:-$HOME/.config}/halcyon/gaming.conf"
[ -r "$_hc_conf" ] && . "$_hc_conf"
unset _hc_conf

HALCYON_VIRT=$(systemd-detect-virt --vm 2>/dev/null || true)
[ "$HALCYON_VIRT" = "none" ] && HALCYON_VIRT=""
export HALCYON_VIRT

# A VM has no hardware Vulkan (unless a GPU is passed through), so DXVK would
# run on the CPU. Use WineD3D -> OpenGL instead, which VirtualBox's VMSVGA
# 3D acceleration can handle.
if [ -n "$HALCYON_VIRT" ] && [ "$HALCYON_VM_OPENGL" = "1" ]; then
    if ! vulkaninfo --summary 2>/dev/null | grep deviceName | grep -vqi llvmpipe; then
        export PROTON_USE_WINED3D=1
    fi
fi
[ "$HALCYON_MANGOHUD" = "1" ] && export MANGOHUD=1
:
