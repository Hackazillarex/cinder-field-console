#!/bin/sh
# Write a CINDER image to an SD card with a confirmation prompt.
#   sudo ./tools/flash-sd.sh build/cinder-cardputerzero.img /dev/sdX
set -eu

IMG=${1:-}
DEV=${2:-}

if [ "$(id -u)" -ne 0 ]; then
    echo "flash-sd.sh: run as root" >&2
    exit 1
fi
if [ -z "$IMG" ] || [ -z "$DEV" ]; then
    echo "usage: sudo $0 <image.img> <block-device>" >&2
    exit 2
fi
if [ ! -f "$IMG" ]; then
    echo "image not found: $IMG" >&2
    exit 1
fi
case "$DEV" in
    /dev/sd*|/dev/mmcblk*|/dev/nvme*) ;;
    *) echo "refusing non-block-device path: $DEV" >&2; exit 1 ;;
esac
if [ ! -b "$DEV" ]; then
    echo "not a block device: $DEV" >&2
    exit 1
fi

echo "image   $IMG"
echo "target  $DEV"
lsblk "$DEV" || true
printf 'Type ERASE to overwrite %s: ' "$DEV"
read -r CONFIRM
[ "$CONFIRM" = "ERASE" ] || { echo "aborted"; exit 1; }

if [ -f "$IMG.sha256" ]; then
    echo "==> verifying checksum"
    (cd "$(dirname "$IMG")" && sha256sum -c "$(basename "$IMG").sha256")
fi

echo "==> writing"
dd if="$IMG" of="$DEV" bs=4M conv=fsync status=progress
sync
echo "==> done; remove the card and power on"
