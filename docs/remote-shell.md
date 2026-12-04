# Remote shell payload

**Payloads → Network → Remote shell (callback)** opens an interactive shell
from the card back to a listener you control.

This is an **active** payload. It is for authorized testing only, on hosts you
own or have written permission to test. It is deliberately not persistent and
does not hide itself.

## Listener

On your Kali/phone/PC listener:

```sh
rlwrap nc -lvnp 4444
```

`rlwrap` is optional but gives a better line editor. A plain
`nc -lvnp 4444` also works.

Make sure the listener is reachable from the card:

- same Wi-Fi/LAN, or a routed/VPN path
- the listener port is allowed by the listener firewall
- the card can reach the listener IP

## Scope

Cinder checks the callback host against **Settings → Scope allowlist** before
connecting. The default allowlist covers RFC1918 private networks. If your
listener is on a public VPS, add that IP/CIDR to the allowlist (or turn scope
off, which still requires the active confirmation).

## Run

1. Start the listener.
2. On the card: **Payloads → Network → Remote shell (callback)**.
3. Enter the listener **host**, **port** and shell (`bash` or `sh`).
4. Confirm the active action.
5. The payload connects and relays an interactive PTY shell.

The payload timeout is 300 seconds, and the normal payload stop/cancel kills
the relay and shell. Closing the listener also ends the relay.

## Args

| Arg | Default | Meaning |
|---|---|---|
| `host` | `10.0.0.2` | Listener IP or hostname |
| `port` | `4444` | Listener TCP port |
| `shell` | `bash` | `bash` or `sh` |

## Safety

- Only run against systems you are authorized to access.
- Do not install persistence, add cron jobs or create hidden accounts.
- The payload runs as the Cinder payload user (`kali`), not root.
- Cinder's scope check and active confirmation apply before any connection.
- Logs are in the payload output and `/var/log/cinder/payload.log`.

If the connection fails, check the listener address, firewall, and whether the
listener host is inside scope.
