# Discord release notifications

Cinder posts a Discord notification whenever a new OTA release is pushed to the
feed. The message includes the version, changelog summary, artifact name,
SHA-256 and feed URL.

## Setup

The webhook is **never committed**. It is read from, in order:

1. `CINDER_DISCORD_WEBHOOK` environment variable
2. `secrets/discord-webhook` (ignored by git)
3. `~/.config/cinder/discord-webhook`
4. `/var/lib/cinder/discord-webhook`

Put the Discord webhook URL on one line in the local file:

```sh
install -d -m 700 secrets
printf '%s\n' 'https://discord.com/api/webhooks/...' \
  > secrets/discord-webhook
chmod 600 secrets/discord-webhook
```

`secrets/` and `.env` are in `.gitignore`. Do not paste the webhook into an
issue, commit or public log.

## Test it

Print the exact payload without posting:

```sh
tools/notify_release.py --dry-run
```

Post a one-off connection test:

```sh
tools/notify_release.py --test
```

## Automatic posting

`tools/publish-ota.sh` calls the notifier after it successfully pushes a **new**
gh-pages release. It does not post when the OTA feed is unchanged, so reruns do
not spam the channel. A notification failure is non-fatal; the release is
already published.

The notifier extracts the current version’s section from `CHANGELOG.md`, so
write release notes under:

```markdown
## 0.26.1 — 2026-12-04

### Added
...
```

## Security

The webhook URL is equivalent to a posting credential for that channel. Keep
it in the ignored local file, not in the repository or source tarball. The OTA
source archive excludes `secrets/`.
