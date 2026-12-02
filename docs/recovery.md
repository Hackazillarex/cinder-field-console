# Recovery

## Before anything else

1. Power off, remove the microSD card.
2. Put the card in a Linux reader.
3. Mount the **second** partition (`root`) read-only and copy your data:

```sh
sudo mkdir -p /mnt/cinder
sudo mount -o ro /dev/sdX2 /mnt/cinder
sudo cp -a /mnt/cinder/var/lib/cinder  ~/cinder-backup-lib
sudo cp -a /mnt/cinder/var/log/cinder  ~/cinder-backup-logs
sudo umount /mnt/cinder
```

If the filesystem will not mount, go straight to reflashing; do not run
`mkfs` on the card until you have decided the data is not needed.

## Boot problems

### Panel black, device may still be alive

1. Charge on USB-C2 for 20 minutes.
2. Hold the power key, release after about two seconds.
3. Listen/watch for any sign of life (USB enumeration, backlight).
4. If you can reach a serial console or network shell, check:

```sh
systemctl status cinder
journalctl -u cinder -b
ls -l /dev/fb_lcd /dev/fb0 /dev/input/event*
cat /sys/class/graphics/fb0/blank
```

If the backlight is on but the panel is black, the framebuffer is probably
still powered down (`blank=4`). CINDER 0.1.1 clears this on startup. To test
manually:

```sh
sudo sh -c 'echo 0 > /sys/class/graphics/fb0/blank'
```

### Keyboard does nothing

```sh
ls -l /dev/input/
cat /proc/bus/input/devices | grep -i -A3 tca
dmesg | grep -i tca8418
```

The tested unit exposes the keyboard as `/dev/input/event3` (`tca8418c`).
Arrows work without Fn in menus: Z/X/C/F = Left/Down/Right/Up. In text
fields those keys type letters, so use Alt+Z/X/C/F or the Fn arrow keycodes.
Enter, Esc and Backspace never need Fn.

If the TCA8418 did not probe, CINDER is not the cause; the overlay or kernel
module is. Re-check the CardputerZero overlay and the base image.

### CINDER runs but the desktop appears instead

The display manager was re-enabled, or the service is masked:

```sh
sudo systemctl disable --now lightdm
sudo systemctl enable --now cinder
```

### CINDER exits immediately

Check for a missing Python package or framebuffer:

```sh
python3 -c 'import PIL; print(PIL.__version__)'
ls -l /dev/fb_lcd /dev/fb0
journalctl -u cinder -b --no-pager | tail -40
```

Run it in the foreground for a clearer traceback:

```sh
sudo systemctl stop cinder
cd /opt/cinder
sudo CINDER_INSTALLED=1 python3 -m cinder
```

### Filesystem errors

From a Linux host, with the card unmounted:

```sh
sudo e2fsck -f /dev/sdX2
```

Answer carefully. If `e2fsck` cannot repair it, reflash and restore your
backup.

## Reflash

1. Back up as above (if possible).
2. Download or rebuild the CINDER image.
3. Verify the checksum.
4. Write it to the card with Raspberry Pi Imager, Etcher or `dd`.
5. Insert, power on.

Reflashing erases the whole card, including user payloads and logs.

## Factory-style reset without reflashing

If you can reach a shell and only user state is broken:

```sh
sudo systemctl stop cinder
sudo mv /var/lib/cinder /var/lib/cinder.broken
sudo mkdir -p /var/lib/cinder/payloads /var/log/cinder
sudo systemctl start cinder
```

This returns settings and user payloads to defaults while keeping the old
directory for inspection.

## What to report after a failed boot

Include:

- the image checksum you flashed;
- card model and size;
- whether the panel, backlight or USB enumerated;
- any serial or network console output;
- `journalctl -u cinder -b` if you can reach a shell.

The 0.1.1 image has been booted on a CM0 Rev 1.0, but a failed boot on a
different unit or card is still useful evidence. Record the checksum and the
exact stage that failed.
