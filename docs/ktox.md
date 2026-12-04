# KTOX

**Tools → KTOX** is a Cinder app for the separate
[KTOX / KTOx_Pi](https://github.com/wickednull/KTOX_Pi) suite by
**wickednull**. KTOX is MIT-licensed and is **not bundled** with Cinder.

The app detects an installed copy, starts and stops KTOX's own WebUI services,
shows the token URL, lists its module entry points and browses its loot.

## What it does

- Finds KTOX under `/root/KTOx`, `/opt/KTOx`, `/root/KTOX_Pi`,
  `/opt/KTOX_Pi`, `/usr/local/share/KTOX_Pi` or `KTOX_HOME`.
- Shows the install path, version, service states, tools and loot folder.
- Starts `ktox-device` + `ktox-webui` (or `ktox-with-m5`) with a confirmation.
- Stops the KTOX units and leaves loot on disk.
- Shows the KTOX WebUI URL and the `.webui_token` value.
- Lists KTOX's module entry points and browses `loot/` with text previews.

Cinder does not reimplement KTOX, patch it or copy its 80k-line codebase. The
bridge calls the installed suite and its systemd services.

## Install KTOX

KTOX targets **Kali Linux ARM64**. Its main hardware target is a Raspberry Pi
Zero 2W with a Waveshare 1.44" LCD HAT. On a Cardputer Zero, the headless
WebUI and payloads are the usable path; the Waveshare LCD HAT and GPIO
joystick are not present.

```sh
git clone https://github.com/wickednull/KTOX_Pi
cd KTOX_Pi
sudo bash install.sh
```

For only the headless WebUI/M5 service:

```sh
sudo bash scripts/install_m5_service.sh
```

The installer adds `ktox`, `ktox-device` and `ktox-webui` systemd units and
installs its Python/tool dependencies. Check with:

```sh
systemctl status ktox-device ktox-webui
```

## Open the KTOX WebUI

**Tools → KTOX → KTOX WebUI** starts the services after a typed `KTOX`
confirmation and an `ACTIVE` dialog. The WebUI address screen shows:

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

KTOX writes under `/root/KTOx/loot/`. **Tools → KTOX → Loot** lists recent
files and previews text-like outputs. Binary captures should be downloaded
through KTOX's own WebUI or SSH.

## Status

**Tools → KTOX → Service status** shows:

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
