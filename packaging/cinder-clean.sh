#!/bin/sh
# Remove DarkCard-era leftovers from a CINDER image and stop the old launcher
# from drawing on the framebuffer. Runs once at first boot.
set -u

MARKER=/var/lib/cinder/.darkcard-cleaned
[ -e "$MARKER" ] && exit 0

# The M5 APPLaunch launcher is not part of CINDER. Mask it globally so a user
# session or an old symlink cannot start it over the CINDER framebuffer.
mkdir -p /etc/systemd/user
ln -sf /dev/null /etc/systemd/user/APPLaunch.service
for wants in /home/*/.config/systemd/user/default.target.wants /etc/systemd/user/default.target.wants; do
    [ -d "$wants" ] || continue
    rm -f "$wants/APPLaunch.service"
done
pkill -f '/usr/share/APPLaunch/bin/M5CardputerZero-APPLaunch' 2>/dev/null || true

# Purge the old DarkCard tool package if the base image still has it.
if dpkg -s darkcard-tools >/dev/null 2>&1; then
    DEBIAN_FRONTEND=noninteractive dpkg --purge darkcard-tools >/dev/null 2>&1 \
        || DEBIAN_FRONTEND=noninteractive apt-get -y purge darkcard-tools >/dev/null 2>&1 \
        || true
fi

# Leftovers the package may have missed, or that a previous manual install left.
rm -rf /usr/share/APPLaunch/share/darkcard
rm -rf /etc/darkcard-version
rm -f /etc/systemd/system/darkcard-boot.service
rm -f /usr/lib/systemd/user/darkcard-ui.service
rm -f /usr/lib/systemd/user/darkcard-web.service
rm -f /usr/share/APPLaunch/applications/darkcard-*.desktop
rm -f /usr/share/APPLaunch/bin/darkcard-*
rm -f /usr/share/APPLaunch/share/images/darkcard-*
rm -f /usr/bin/darkcard-*
rm -f /home/*/.config/systemd/user/default.target.wants/darkcard-*
rm -f /home/*/.cache/mode2.log

# Make apt wait for the package lock instead of failing while a first-boot
# provisioning job is still installing dependencies.
mkdir -p /etc/apt/apt.conf.d
printf 'DPkg::Lock::Timeout "600";\n' > /etc/apt/apt.conf.d/99-cinder-lock

# The old image leaves /home/kali/.cache owned by root, which makes the
# ZeroDesk App Store fail with "mkdir ... permission denied" on install.
if [ -d /home/kali/.cache ]; then
    chown -R kali:kali /home/kali/.cache 2>/dev/null || true
fi

# Remove the old hostname from SSH public-key comments without changing keys.
for key in /etc/ssh/*.pub; do
    [ -f "$key" ] || continue
    sed -i 's/root@darkcard/root@cinder/g' "$key"
done

# CINDER banners instead of DarkCard's.
printf 'CINDER Field Console \\n \\l\n\nauthorized testing only\n' > /etc/issue
cat > /etc/motd <<'EOF'

  CINDER Field Console
  CardputerZero // Kali arm64
  authorized testing only

EOF

mkdir -p /var/lib/cinder
touch "$MARKER"
