# Portal templates

CINDER ships two template sets:

- `en/` — original CINDER templates, MIT-licensed with the rest of CINDER.
  They implement the same workflow as the Evil Portal feature in
  [Bruce firmware](https://github.com/pr3y/Bruce), but no Bruce source code,
  HTML, CSS, images or other assets are copied or derived here.
- `bruce/` — optional, **verbatim** copies of the upstream Bruce Evil Portal
  templates. These are **AGPL-3.0**, not MIT. See `bruce/NOTICE.md` and
  `bruce/LICENSE`. They are loaded as static assets at runtime and are not
  linked into the CINDER process. Delete the `bruce/` directory if you need a
  distribution without AGPL-licensed assets; the original `en/` templates
  keep working.

Trademarks and brand names visible in the sample pages belong to their
respective owners. They are provided only for authorised phishing-awareness
and wireless-security testing. Use them only on networks and with people who
have given you written permission.

## Adding a template

Drop an `.html` or `.htm` file into either:

- `/var/lib/cinder/portals/` — survives OTA updates; or
- `/var/lib/cinder/loot/evilportal/templates/` — kept with portal loot.

The **Evil Portal → Template → Custom HTML path** screen also accepts an
absolute path.

If the first line of the file contains:

```html
<!-- AP="My Network" -->
```

the portal uses `My Network` as its default SSID. A template submitted to the
form must POST its fields to `/post`. Any field names are captured; a field
named `password` is shown according to the selected password mode.

## Remote admin

The portal prints a random token in the job output. The token unlocks:

- `/creds?token=...` — captured credentials
- `/creds.csv?token=...` — download the CSV
- `/ssid?token=...` — change the AP name and restart hostapd
- `/clear?token=...` — clear the in-memory list (the CSV is kept)

Without the token those pages return 404, so clients on the captive network
cannot read or clear the loot.
