# KTOX

**Settings → KTOX suite** is Cinder's installer and manager for the separate
[KTOX / KTOx_Pi](https://github.com/wickednull/KTOX_Pi) suite by
**wickednull**. KTOX is MIT-licensed and is **not bundled** with Cinder.

**Install KTOX** downloads the suite from GitHub and installs its headless
runtime on the device: source, core packages, Python modules, tokens, service
units and the native **KTOX** app entry. It does not create a KTOX card in
Tools, and it does not add a placeholder to Apps. The real KTOX app appears in
**Apps** only after the install succeeds.

## What it does

- Installs KTOX from GitHub with a typed `KTOX` confirmation.
- Finds KTOX under `/root/KTOx`, `/opt/KTOx`, `/root/KTOX_Pi`,
  `/opt/KTOx`, or `KTOX_HOME`.
- Shows the install path, version, service states, tools and loot folder.
- Starts `ktox-device` + `ktox-webui` (or `ktox-with-m5`) with a confirmation.
- Stops the KTOX units and leaves loot on disk.
- Shows the KTOX WebUI URL and the `.webui_token` value.
- Lists KTOX's module entry points and browses `loot/` with text previews.
- Repairs the native **KTOX** app shortcut for the Apps/APPLaunch list.

Cinder does not reimplement KTOX or patch its 80k-line codebase. The bridge
calls the installed suite and its services.

## Install KTOX

On the device:

1. Open **Settings → KTOX suite**.
2. Select **Install KTOX**.
3. Type `KTOX` to confirm.
4. Let the job finish. It clones `KTOX_Pi` to `/root/KTOX_Pi`, copies the
   runtime to `/root/KTOx`, installs core packages, creates the WebUI tokens,
   writes `ktox-device`/`ktox-webui` units and adds the native app entry.
5. Open **Apps → KTOX**.

The Cinder installer is deliberately headless and does **not** run KTOX's full
`install.sh`: it does not enable the Waveshare LCD unit, Nexmon, root SSH,
autologin, Loki or the SDR suite. Those remain optional and can be added with
KTOX's own installer if you need them.

KTOX targets **Kali Linux ARM64**. Its main hardware target is a Raspberry Pi
Zero 2W with a Waveshare 1.44" LCD HAT. On a Cardputer Zero, the headless
WebUI, payloads and native menu bridge are the usable path; the Waveshare LCD
HAT and GPIO joystick are not present.

Check the install:

```sh
systemctl status ktox-device ktox-webui
cat /tmp/ktox-app.log
```

## Add KTOX to Apps (native app)

The KTOX installer writes:

```text
/usr/local/bin/ktox-app
/usr/share/APPLaunch/applications/ktox.desktop
```

KTOX then appears in **Apps** beside RaspyJack and other APPLaunch apps. Launch
it from **Apps → KTOX** or from the device's launcher. If the entry is missing,
**Settings → KTOX suite → Install Apps shortcut** recreates it.

The native app runs KTOX's **own 128×128 menu** fullscreen on the Cardputer:

- It starts `ktox_device_root.py` with tiny GPIO/LCD/`rj_input` shims.
- KTOX writes frames to `/dev/shm/ktox_last.jpg`; the app scales them to
  320×170 and draws a small status/help panel.
- The Cardputer keys are sent to KTOX's Unix input socket
  (`/dev/shm/ktox_input.sock`).

| Cardputer key | KTOX button |
|---|---|
| Arrow keys / Z X C F | UP, DOWN, LEFT, RIGHT |
| Enter / Space | OK |
| Esc | KEY1 (back) |
| Tab | KEY2 (home) |
| Backspace / Delete | KEY3 (stop/exit payload) |
| Ctrl+Q | exit the native app |

The native app requires root and uses `sudo -n` when launched as the `kali`
user. If passwordless sudo is not configured, launch it from a root session or
use the KTOX WebUI instead.

It is a **menu/remote-control bridge**. Text-heavy prompts and full payload
output still belong in the KTOX WebUI or an SSH session. KTOX remains outside
Cinder's radio arbiter.

## Open the KTOX WebUI

**Settings → KTOX suite → KTOX WebUI** starts the services after a typed
`KTOX` confirmation and an `ACTIVE` dialog. The WebUI address screen shows:

```text
http://<device-ip>:8080/
```

KTOX has its own login/token page. The shared token is in:

```text
/root/KTOx/.webui_token
```

The KTOX WebUI is its own virtual pager: live LCD mirror, virtual gamepad,
payload browser/IDE, loot browser and system panels.

### Ports

| Service | Port |
|---|---:|
| KTOX WebUI | 8080 |
| Cinder virtual Cardputer | 8081 |
| Wi-Fi Ops dashboard | 8090 |
| DarkCard `darkcard-web` | 8080 |

KTOX and Cinder can run together because they use different ports. If
`darkcard-web.service` already owns 8080, stop it before starting KTOX:

```sh
systemctl --user stop darkcard-web.service
systemctl --user disable darkcard-web.service
```

## Safety and the radio

KTOX includes ARP/MITM, Wi-Fi, Bluetooth, DoS, credential-capture,
evil-portal and other active tools. Use it only on networks and clients you
own or have **written authorization** to test.

KTOX runs **outside Cinder's radio arbiter**. The Cinder app:

- refuses to start KTOX services while Cinder owns the radio lease;
- requires a typed `KTOX` confirmation before starting the WebUI;
- never starts a KTOX attack itself;
- shows the KTOX token and a warning to stop Cinder Recon/Attack Lab first.

If you launch a KTOX Wi-Fi attack, **stop KTOX before resuming Cinder Wi-Fi
work**. Cinder's panic stop (`Ctrl+X`) releases Cinder's own jobs and leases;
it does not stop KTOX. Use the app's stop action or:

```sh
sudo systemctl stop ktox-webui ktox-device ktox
```

## Loot

KTOX writes under `/root/KTOx/loot/`. **Settings → KTOX suite → Loot** lists recent
files and previews text-like outputs. Binary captures should be downloaded
through KTOX's own WebUI or SSH.

## Status

**Settings → KTOX suite → Service status** shows:

- install path and version
- WebUI URL and token
- `ktox-device`, `ktox-webui`, `ktox`, `ktox-with-m5`, `ktox-sdr` states
- `nmap`, `aircrack-ng`, `hostapd`, `dnsmasq`, `php`, `hashcat`, `tshark`,
  `Responder` and `scapy` presence
- the loot path and the radio-arbiter warning

## Tests

`tests/test_ktox.py` covers discovery and version parsing, loot listing and
safe previews, status/capability output, refusing to start while Cinder owns
the radio, service start/stop logging and KTOX screen construction.
