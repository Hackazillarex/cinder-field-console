# Wi-Fi Spectrum

**Field → Wi-Fi Spectrum** shows a live waterfall of nearby radio activity.
It has two sources:

- **Wi-Fi** — a channel-occupancy waterfall built from ordinary Wi-Fi scans.
  This works with the built-in radio and needs no extra hardware.
- **RTL-SDR** — a real frequency sweep when `rtl_power` and a compatible
  RTL-SDR dongle are installed. Receive-only.

![Spectrum waterfall](screenshots/30-spectrum.png)

## Wi-Fi source

Opening the screen loads a cached Wi-Fi scan, so the waterfall appears
immediately without transmitting. Each column is a 2.4 GHz or 5 GHz channel.
The colour is the strongest AP on that channel; the counter is how many APs
are visible. The footer shows the peak channel and the quietest channel.

This is **channel occupancy, not a true FFT**. The BCM43439 is a Wi-Fi radio,
not an SDR, so Cinder cannot show the raw RF spectrum with the built-in chip.
What it can show is which channels are busy, how strong the strongest AP is,
and where there is room.

Press **S** to start a live scan (probe requests). That is an active action,
so it asks for the normal confirmation. Nothing is uploaded.

## RTL-SDR source

Install the RTL-SDR tools on the device:

```sh
sudo apt update
sudo apt install rtl-sdr
```

Plug in a compatible dongle, then press **M** in Spectrum to switch sources.
Presets:

| Preset | Range | Typical use |
|---|---|---|
| FM | 88–108 MHz | Broadcast FM |
| AIR | 118–137 MHz | Airband voice |
| 433 | 430–440 MHz | 433 MHz ISM remotes/sensors |
| 868 | 863–870 MHz | EU ISM |
| 915 | 902–928 MHz | US ISM |
| 2.4G | 2400–2500 MHz | Wi-Fi/BLE band |

The preset is only a sweep range; Cinder does not demodulate audio in this
release. The SDR path is passive.

## Keys

| Key | Action |
|---|---|
| `S` | Start / stop |
| `M` | Switch Wi-Fi / RTL-SDR source |
| `B` | Cycle band or SDR preset |
| `F` | Freeze / unfreeze the waterfall |
| `E` | Export the current history to CSV |
| `?` | Help |
| `Esc` | Back |

Exports are written to:

```text
/var/lib/cinder/spectrum/spectrum-<timestamp>.csv
```

## Limits

- Wi-Fi history is built from scan results, so it updates at scan speed, not
  at FFT speed.
- The 5 GHz view depends on what the adapter and regulatory domain report.
- RTL-SDR needs USB power and a free dongle. If `rtl_power` is missing, `M`
  reports that the source is unavailable.
- A second process using the dongle will make `rtl_power` fail; close it and
  start again.
