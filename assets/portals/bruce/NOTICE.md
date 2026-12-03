# Bruce portal-template licensing notice

This folder contains **verbatim copies** of the upstream Evil Portal HTML
templates from Bruce firmware. They are a separate, AGPL-3.0-licensed asset
bundle, not part of CINDER's MIT-licensed source code.

- Upstream repository: <https://github.com/pr3y/Bruce>
- Upstream commit: `2b6ba4d490bfcf94ce2574c6154537dbd5838c3d`
- Upstream paths: `sd_files/portals/en/` and
  `sd_files/wifi/evil portal/readme.md` (kept as `UPSTREAM-README.md`)
- Upstream licence: GNU Affero General Public License v3.0 (see `LICENSE` in
  this folder)

The CINDER application loads these files at runtime as user-selectable
templates. They are not imported, linked or compiled into the CINDER process.
CINDER itself remains MIT-licensed. The original CINDER templates in
`../en/` are separately written and MIT-licensed.

## Files and SHA-256

| File | SHA-256 |
|---|---|
| `en/facebook.html` | `bb558e16dafdff9c0d0f11d9628d3226553abde0e2993e5137b02398ce7f3e8e` |
| `en/google.html` | `9824b43a2296ce5bd418148459c3bab74adc367093567ed46f25d205ecd43197` |
| `en/instagram.html` | `2587f1e531fbf7c33a9d580f4b81ff1f8569775b761997a3740a81102a31234b` |
| `en/microsoft.html` | `73812022a1dcdab8fd03fe8d2fe2a413f526cd87820fcf256128d0411c381665` |
| `en/router_update.html` | `da95a301ca2251ff082e419f2b5897842f48ec7b05d1cc9287bbb2f90b401427` |
| `UPSTREAM-README.md` | `cd201719cf466ec880d4cfe800876f299bac40b9dd66cf5eb3529cb7af957903` |

## Redistribution

If you redistribute an image that includes this folder, keep `NOTICE.md`,
`LICENSE` and the upstream source availability intact so the AGPL-3.0 terms
are satisfied for these files.

If you need a distribution with no AGPL-licensed assets, delete this entire
`assets/portals/bruce/` directory. CINDER will keep using the original
MIT-licensed templates in `assets/portals/en/`.

The templates contain brand names and logos that are trademarks of their
respective owners. Use them only for authorised phishing-awareness and
wireless-security testing, with written permission from the network owner and
the people involved.
