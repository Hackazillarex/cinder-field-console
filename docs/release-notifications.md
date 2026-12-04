# Discord release notifications

Cinder posts a Discord notification from **GitHub Actions** whenever `master`
is pushed or a GitHub release is published. The message includes the commit,
changed files, version and release notes.

## Setup

The webhook lives in the GitHub repository secret **`DISCORD_WEBHOOK`**. It is
not in the repository, source tarball or workflow file.

Set or rotate it with the GitHub CLI:

```sh
gh secret set DISCORD_WEBHOOK \
  --repo sinXne0/cinder-field-console \
  --body "$(cat secrets/discord-webhook)"
```

Or use **GitHub → Settings → Secrets and variables → Actions → New repository
secret**. The local `secrets/discord-webhook` file is only a convenience for
setting the secret and for the manual notifier; it is gitignored.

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

`.github/workflows/discord-update.yml` runs on:

- every push to `master`
- a published GitHub release
- manual **Run workflow**

It runs `tools/notify_github.py`, which reads the push/release event, the
current `cinder/version.py` and the matching `CHANGELOG.md` section. The
message includes commit messages, changed files, version and compare URL.

The local `tools/publish-ota.sh` no longer posts, so a release push does not
double-post. The manual notifier remains available for testing the webhook:

```sh
tools/notify_release.py --test
```

Write release notes under:

```markdown
## 0.26.2 — 2026-12-04

### Added
...
```

## Security

The webhook URL is equivalent to a posting credential for that channel. It is
stored only as the GitHub Actions secret, never in the repository or OTA
tarball. Workflow logs do not print the secret. If the secret is missing, the
workflow exits successfully and skips the post.
