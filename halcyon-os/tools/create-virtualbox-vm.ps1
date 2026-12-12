# Create a VirtualBox VM tuned for Halcyon OS (Windows hosts).
#   powershell -ExecutionPolicy Bypass -File create-virtualbox-vm.ps1 -Iso C:\path\halcyon-os-1.0-amd64.iso
param(
    [Parameter(Mandatory = $true)][string]$Iso,
    [string]$Name = "Halcyon OS",
    [int]$RamMB = 8192,
    [int]$Cpus = 4,
    [int]$DiskGB = 60
)
$ErrorActionPreference = "Stop"
$vbm = Join-Path $env:ProgramFiles "Oracle\VirtualBox\VBoxManage.exe"
if (-not (Test-Path $vbm)) { throw "VBoxManage.exe not found - install VirtualBox first." }
$Iso = (Resolve-Path $Iso).Path
$major = [int](((& $vbm --version) -split '\.')[0])

function V { & $vbm @args; if ($LASTEXITCODE -ne 0) { throw "VBoxManage $($args -join ' ') failed" } }

V createvm --name $Name --ostype Ubuntu_64 --register
$cfg = (& $vbm showvminfo $Name --machinereadable | Select-String '^CfgFile="(.*)"').Matches[0].Groups[1].Value
$base = Split-Path $cfg -Parent

V modifyvm $Name --memory $RamMB --cpus $Cpus --ioapic on --pae on --vram 128 `
    --graphicscontroller vmsvga --mouse usbtablet --rtcuseutc on --nic1 nat `
    --boot1 dvd --boot2 disk --boot3 none --boot4 none
if ($major -ge 7) {
    V modifyvm $Name --accelerate-3d on --clipboard-mode bidirectional `
        --drag-and-drop bidirectional --audio-enabled on --audio-out on
} else {
    V modifyvm $Name --accelerate3d on --clipboard-mode bidirectional `
        --draganddrop bidirectional --audioout on
}
$disk = Join-Path $base "$Name.vdi"
V createmedium disk --filename $disk --size ($DiskGB * 1024) --format VDI
V storagectl $Name --name SATA --add sata --controller IntelAhci --portcount 2 --bootable on
V storageattach $Name --storagectl SATA --port 0 --device 0 --type hdd --medium $disk --nonrotational on --discard on
V storageattach $Name --storagectl SATA --port 1 --device 0 --type dvddrive --medium $Iso

Write-Host "`nCreated VM '$Name' ($RamMB MB RAM, $Cpus CPUs, $DiskGB GB disk, VMSVGA + 3D)."
Write-Host "Start it from the VirtualBox window, or run:  & '$vbm' startvm '$Name'"
