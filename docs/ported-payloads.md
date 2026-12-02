# Ported payloads

CINDER includes selected tools from
[`sinXne0/pineapple-pager-unleashed`](https://github.com/sinXne0/pineapple-pager-unleashed),
adapted to the CardputerZero payload runtime.

The upstream repository is MIT-licensed. The engine files are kept with a copy
of that licence in each payload folder, and `UPSTREAM-README.md` documents the
original Pager usage. CINDER wrappers replace the Pager's `payload.sh` UI and
LED/display calls with the CINDER payload API.

## Included

| CINDER payload | Upstream | Category | Mode | What changed |
|---|---|---|---|---|
| GITGREP | `user/reconnaissance/gitgrep` 1.1.0 | Recon / OSINT | Active | `main.py` wrapper, loot redirected to the payload data directory, GitHub or local-folder target, optional history |
| PHONEPHREAK | `user/reconnaissance/phonephreak` 1.0.0 | Recon / OSINT | Passive | `main.py` wrapper, loot redirected to the payload data directory, offline report only |
| IoTJACK Recon | `user/interception/iotjack` 1.0.0 | IoT / Devices | Active | `main.py` wrapper, LAN fingerprint scan only; loot redirected to the payload data directory |

### GITGREP

Read-only secret hunter for GitHub users, organisations, single repositories,
local folders and local git history. Secrets are masked in the report by
default. Reports are written under the payload's private data directory:

```text
/var/lib/cinder/payload-data/gitgrep/
```

Arguments:

- `query` — GitHub user/org, `owner/repo`, URL, or an existing local path.
- `history` — `yes` or `no`; scans added lines in git history when enabled.

Requires `curl`. History mode also needs `git`.

### PHONEPHREAK

Offline phone-number OSINT: E.164 normalisation, country and timezone, line
type where the numbering plan allows it, format variants, and an investigation
link pack. No network request is made. Reports are written under:

```text
/var/lib/cinder/payload-data/phonephreak/
```

Argument: `number` in any common format.

### IoTJACK Recon

Threaded LAN sweep and protocol fingerprinting for Kasa, MQTT, UPnP routers,
TR-064 gateways, RTSP cameras, PJL printers and web/SSH services. This port
intentionally exposes **discovery and fingerprinting only**; the upstream
credential-recovery, relay-toggle, MQTT-publish, NAT-mapping and printer-display
actions are not wired into the CINDER UI. Results are written under:

```text
/var/lib/cinder/payload-data/iotjack/
```

Arguments: `iface`, `profile` (`fast`/`full`) and `cidr` prefix (16–30).

## Not ported

These upstream payloads are not included in this batch because they need
hardware or a policy model that CINDER does not currently expose:

| Upstream payload | Reason |
|---|---|
| SCALPEL | Already implemented natively in CINDER's Wi-Fi target menu |
| VENUS, EVILPORTAL | Require an AP/hostapd/captive-portal stack and credential capture, which CINDER's stated policy excludes |
| MIRRORCAST | Pager-specific honeypot UI and cast/print capture path; not yet adapted |
| PWRLVL9000 | Large browser web console tied to Pager display and capture helpers |
| KEYSMITH | GPLv3 engine; CINDER is MIT, so it needs a deliberate licensing decision |
| SHARD, FTKRACK | Require a monitor-mode/injection adapter; the internal radio does not support it |
| NULLGATE | Unauthenticated RCE exploit against UniFi OS; outside CINDER's current safety policy |
| ELRSJACK | Requires the Glytch Mesh Mod SX1262 hardware, which the CardputerZero does not have |

The remaining tools can be revisited as separate, explicitly scoped ports if
the hardware or policy changes.
