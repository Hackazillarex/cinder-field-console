# Loot

**System → Loot** is the on-device browser for everything Cinder writes under:

```text
/var/lib/cinder/loot
```

It lists local captures, handshakes, PCAPs, portal captures, Recon exports,
Ducky transcripts, payload artifacts and KTOX loot. Newest files are first.

## What you can do

| Key | Action |
|---|---|
| `Enter` | Preview the selected file |
| `D` | Delete the selected file (confirmed) |
| `P` | Show the loot path, size and policy |
| `R` | Refresh |
| `Esc` | Back |

Text files open directly. Binary files show a bounded hex dump. Nothing is
executed, uploaded or sent over the network by this screen.

Deletion is permanent and requires a confirmation. Only paths inside the loot
folder are accepted; symlinks and the loot root itself are refused.

## Export

The on-device browser is for inspection and cleanup. To move the whole tree to
a laptop, use the web UI:

**Web UI → SETTINGS → EXPORT LOOT (.zip)**

The ZIP is generated locally and served to the signed-in browser.

## Safety

- Loot stays under `/var/lib/cinder/loot`.
- Previews are read-only and size-capped.
- Deleting a file does not touch logs or settings.
- The screen does not follow symlinks out of the tree.
- Nothing is uploaded automatically.
