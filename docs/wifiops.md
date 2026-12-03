# Wi-Fi Ops

**Wi-Fi → Wi-Fi Ops** is a capability-gated collection of Pineapple-style
workflows built on the same radio lease, confirmation policy and local loot
rules as the rest of Cinder.

Some tools depend on external packages or hardware. Cinder reports them as
unavailable rather than pretending they work:

| Tool | Needs |
|---|---|
| PineAP responder | `hostapd`, `dnsmasq`, AP-capable adapter |
| Cracking queue | `aircrack-ng` and/or `hashcat`, a wordlist |
| WPS tools | `wash`, `reaver`/`bully`, monitor adapter |
| EAP capture | `hostapd-mana`, AP-capable adapter |
| PCAP / channels | `tcpdump`, monitor adapter |
| Web dashboard | Python HTTP server; no extra tools |
| Kismet capture | `kismet`/`kismet_server`, monitor adapter |

## PineAP SSID pool

The pool stores up to 64 SSIDs in:

```text
/var/lib/cinder/pineap/ssid_pool.json
```

Sources:

- **Import probed SSIDs** merges the current Recon probe table.
- **Add SSID** adds one manually.
- **Pool entries** removes individual entries.

**Start responder** advertises the pool as an open multi-BSSID AP
(`hostapd`) with DHCP/DNS (`dnsmasq`). This is a practical SSID-pool responder:
clients that probe a matching name can see and join the AP. It is not a
promise of patched-driver Karma on every adapter.

Options:

- NAT sharing through an upstream interface (default route or chosen)
- MAC allow/deny lists
- maximum client count
- hostapd client isolation

Loot/config: `/var/lib/cinder/loot/attacklab/pineap/`.

## Cracking queue

Captures are discovered under the handshake, PMKID and PCAP loot folders.
Supported inputs: `.pcap`, `.pcapng`, `.cap`, `.22000`, `.hccapx`.

Wordlists are discovered from:

```text
/var/lib/cinder/wordlists/
/usr/share/wordlists/rockyou.txt
/usr/share/wordlists/fasttrack.txt
/usr/share/seclists/Passwords/...
```

`.gz` wordlists are decompressed once into the private wordlist folder.
`aircrack-ng` is used for packet captures; `hashcat` is used for `.22000` /
`.hccapx` or when aircrack-ng is absent. Recovered keys are written under:

```text
/var/lib/cinder/loot/attacklab/cracked/
```

## WPS tools

- **WPS scan** runs `wash`.
- **WPS attack targets** opens the existing target list. The target's WPS
  action now runs an auto attempt:
  1. PixieDust (`reaver -K`), then
  2. PIN (`reaver`), or `bully` when reaver is absent.
- Lockout and rate-limiting messages are detected and reported.
- Results are stored under `/var/lib/cinder/loot/attacklab/wps/`.

## EAP capture

**EAP capture** requires `hostapd-mana`. It starts an open AP with
`mana_wpaout` logging, captures EAP identities/credentials, and restores the
adapter on stop. Loot:

```text
/var/lib/cinder/loot/attacklab/eap/
```

Use this only against clients/networks you are authorized to test. It is
deliberately unavailable when `hostapd-mana` is not installed.

## Attack chain

A guided target workflow:

1. Select a target from Recon/cache.
2. Deauth burst, active handshake capture or PMKID.
3. Open Evil Portal seeded with the target SSID/channel/BSSID.

Each step keeps its own confirmation and scope check. The chain does not hide
or auto-approve the individual actions.

## PCAP and channel activity

**Recon → Settings** adds:

- **PCAP recording** on/off for the next monitor run (requires `tcpdump`).
- **Channels** with per-channel frame counts and AP counts.

PCAPs are written to:

```text
/var/lib/cinder/loot/pcap/
```

Channel statistics count parsed 802.11 frames in monitor mode. Managed scans
only report AP observations, so per-frame channel counts are not available
there.

## Web dashboard

**Wi-Fi Ops → Web dashboard** starts a token-gated server on port 8090:

```text
http://<device-ip>:8090/?token=...
```

It shows live Recon mode/interface, AP/client/probe counts, recent APs and
downloadable loot. The random token is printed in the job output and is
required for `/api/state.json`, `/loot` and `/download`. Stop the job with
`esc` to shut the server down.

## Kismet capture

**Kismet capture** starts `kismet`/`kismet_server` on a monitor interface and
writes its own logs/PCAP under:

```text
/var/lib/cinder/loot/attacklab/kismet/
```

Kismet is a separate engine; stop it before starting another capture job.
Duration `0` means run until stopped.

## Rogue AP NAT and filters

**Wi-Fi → Evil Portal → Rogue AP options** and
**Wi-Fi Ops → Rogue AP options** configure:

- NAT sharing through an upstream interface
- MAC allow/deny lists
- maximum client count
- client isolation

The same options are used by the PineAP responder. NAT is implemented with
IPv4 forwarding and iptables MASQUERADE, and is removed when the AP stops.
