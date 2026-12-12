#!/bin/bash
# Create a VirtualBox VM tuned for Halcyon OS and attach the ISO.
#   ./create-virtualbox-vm.sh path/to/halcyon-os-1.0-amd64.iso [VM name]
# Works with VirtualBox 6.1 and 7.x on Linux and macOS hosts.
set -euo pipefail
ISO=${1:?usage: $0 <halcyon.iso> [vm-name]}
NAME=${2:-Halcyon OS}
RAM_MB=${RAM_MB:-8192}       # 4096 minimum, 8192+ for gaming
CPUS=${CPUS:-4}
DISK_GB=${DISK_GB:-60}       # Steam games are big
VBM=$(command -v VBoxManage || command -v vboxmanage) || {
    echo "VBoxManage not found - install VirtualBox first." >&2; exit 1; }
ISO=$(cd "$(dirname "$ISO")" && pwd)/$(basename "$ISO")
MAJOR=$("$VBM" --version | cut -d. -f1)

"$VBM" createvm --name "$NAME" --ostype Ubuntu_64 --register
BASE=$("$VBM" showvminfo "$NAME" --machinereadable | sed -n 's/^CfgFile="\(.*\)\/[^/]*"$/\1/p')

"$VBM" modifyvm "$NAME" --memory "$RAM_MB" --cpus "$CPUS" --ioapic on --pae on \
    --vram 128 --graphicscontroller vmsvga --mouse usbtablet --rtcuseutc on \
    --nic1 nat --boot1 dvd --boot2 disk --boot3 none --boot4 none
if [ "$MAJOR" -ge 7 ]; then
    "$VBM" modifyvm "$NAME" --accelerate-3d on --clipboard-mode bidirectional \
        --drag-and-drop bidirectional --audio-enabled on --audio-out on
else
    "$VBM" modifyvm "$NAME" --accelerate3d on --clipboard-mode bidirectional \
        --draganddrop bidirectional --audioout on
fi

"$VBM" createmedium disk --filename "$BASE/$NAME.vdi" --size $((DISK_GB * 1024)) --format VDI
"$VBM" storagectl "$NAME" --name SATA --add sata --controller IntelAhci --portcount 2 --bootable on
"$VBM" storageattach "$NAME" --storagectl SATA --port 0 --device 0 --type hdd \
    --medium "$BASE/$NAME.vdi" --nonrotational on --discard on
"$VBM" storageattach "$NAME" --storagectl SATA --port 1 --device 0 --type dvddrive --medium "$ISO"

cat <<MSG

Created VM "$NAME" (${RAM_MB} MB RAM, $CPUS CPUs, ${DISK_GB} GB disk, VMSVGA + 3D).
Start it with:   VBoxManage startvm "$NAME"
After installing, remove the ISO:  VBoxManage storageattach "$NAME" --storagectl SATA --port 1 --device 0 --medium emptydrive
MSG
