# Cinder themes

Built-in themes use the same structure as the Hak5 WiFi Pineapple Pager:

```text
theme-name/
├── theme.json
├── components/
│   ├── dashboards/dashboard.json
│   ├── status_bars/status_bar.json
│   └── templates/*.json
└── assets/*.png
```

Themes are selected in **Settings → Theme**. User themes go in
`/var/lib/cinder/themes/<name>/`; built-in themes live here.

`theme.json` holds the palette, component registration and templates.
The dashboard component also carries Cinder's carousel geometry. See
`docs/themes.md` for the full Cinder adaptation.
