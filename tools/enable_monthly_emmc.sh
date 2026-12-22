#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 2 || $EUID != 0 || ! -f $1 || -e $2 || -e $2.partial ]]; then
    echo "Usage (as root): $0 input.img.gz new-output.img.gz" >&2
    exit 2
fi

repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
input=$(realpath -- "$1")
output=$(realpath -m -- "$2")
work=$(mktemp -d "${TMPDIR:-/var/tmp}/w152d-emmc.XXXXXXXX")
boot=$work/boot
root=$work/root
loop=
cleanup() {
    if mountpoint -q "$boot"; then umount "$boot" || return; fi
    if mountpoint -q "$root"; then umount "$root" || return; fi
    if [[ -n $loop ]]; then losetup -d "$loop" || return; fi
    rm -rf -- "$work"
    rm -f -- "$output.partial"
}
trap cleanup EXIT
trap 'echo "W152D image check failed at line $LINENO: $BASH_COMMAND" >&2' ERR

mkdir "$boot" "$root"
pigz -dc -- "$input" | dd of="$work/image" bs=4M iflag=fullblock conv=sparse status=none
loop=$(losetup --find --show --partscan "$work/image")
[[ $(blkid -p -s TYPE -o value "${loop}p1") == vfat ]]
[[ $(blkid -p -s TYPE -o value "${loop}p2") == ext4 ]]
mount "${loop}p1" "$boot"
mount "${loop}p2" "$root"

release=$root/etc/ophub-release
envfile=$boot/uEnv.txt
installer=$root/usr/sbin/armbian-install
modeldb=$root/etc/model_database.conf
emmc_dtb=meson-gxlx4-w152d-emmc.dtb
dtb=$boot/dtb/amlogic/$emmc_dtb
[[ -f $installer && ! -L $installer && -f $modeldb && ! -L $modeldb ]]
grep -Eq "^BOARD=['\"]?w152d['\"]?$" "$release"
[[ $(grep -c '^FDT=/dtb/amlogic/meson-gxlx4-w152d.dtb$' "$envfile") == 1 ]]
[[ -s $boot/aml_autoscript && -s $boot/zImage && -s $boot/uInitrd ]]
[[ $(stat -c %s "$boot/zImage") -le $((0x03200000)) ]]
[[ $(stat -c %s "$boot/uInitrd") -le $((0x01800000)) ]]
fdtget "$dtb" / compatible | grep -qw amlogic,gxlx4-s905l4-w150d
emmc_node=$(fdtget "$dtb" /aliases mmc0)
[[ $emmc_node == /soc/mmc@fe08c000 ]]
[[ $(fdtget -t u "$dtb" "$emmc_node" bus-width) == 8 ]]
[[ $(fdtget -d okay "$dtb" "$emmc_node" status) =~ ^(ok|okay)$ ]]

bash "$repo/tools/install_w152d_cpufreq_policy.sh" "$root"
install -D -m 0755 "$repo/contrib/ophub/armbian-front-panel" "$root/usr/libexec/armbian-front-panel"

patch --batch --forward --fuzz=0 --no-backup-if-mismatch \
    "$installer" "$repo/contrib/ophub/w152d-emmc-install.patch"
bash -n "$installer"
[[ $(awk -F: '$14 ~ /^[[:blank:]]*w152d[[:blank:]]*$/ { n++ } END { print n+0 }' "$modeldb") == 1 ]]
awk -F: -v OFS=: -v dtb="$emmc_dtb" '
    $14 ~ /^[[:blank:]]*w152d[[:blank:]]*$/ { $4=dtb; $5=$6=$7="NA" }
    { print }
' "$modeldb" >"$work/model_database.conf"
cat "$work/model_database.conf" >"$modeldb"

# Boot the USB installer with visibility of the internal eMMC controller.
sed -i 's|^FDT=.*|FDT=/dtb/amlogic/meson-gxlx4-w152d-emmc.dtb|' "$envfile"
sed -i "s|^FDTFILE=.*|FDTFILE='$emmc_dtb'|" "$release"
grep -Fxq "FDTFILE='$emmc_dtb'" "$release"
# Use the board's own U-Boot instead of an overload on the installed medium.
rm -f -- "$boot/u-boot.ext" "$boot/u-boot.emmc"
install -m 0644 "$repo/contrib/ophub/w152d-boot-emmc.cmd" "$boot/boot-emmc.cmd"
SOURCE_DATE_EPOCH=0 mkimage -A arm -O linux -T script -C none \
    -n 'W152D native eMMC boot' -d "$boot/boot-emmc.cmd" "$boot/boot-emmc.scr"
dumpimage -T script -p 0 -o "$work/boot-emmc.cmd" "$boot/boot-emmc.scr"
# Legacy U-Boot scripts prefix the command bytes with a length and a zero word.
tail -c +9 "$work/boot-emmc.cmd" | cmp "$boot/boot-emmc.cmd" -

sync
umount "$boot" "$root"
fsck.fat -n "${loop}p1"
e2fsck -fn "${loop}p2"
losetup -d "$loop"
loop=
pigz -n -p 4 -c -- "$work/image" >"$output.partial"
pigz -t -- "$output.partial"
mv -T -- "$output.partial" "$output"
echo "Verified W152D USB and eMMC installer files in $output"
