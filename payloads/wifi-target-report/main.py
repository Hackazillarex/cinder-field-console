"""Record the Wi-Fi target context passed by the target payload menu."""

import json

import cinder_api as api


def main():
    target = api.target()
    if not target:
        api.log("!no Wi-Fi target context was provided")
        return 2

    api.log(f"ssid      {target.get('ssid') or '<hidden>'}")
    api.log(f"bssid     {target.get('bssid') or '?'}")
    api.log(f"channel   {target.get('channel') or '?'}")
    api.log(f"security  {target.get('security') or 'open'}")
    api.log(f"signal    {target.get('signal_percent') or 0}%"
            + (f" ({target.get('signal_dbm')} dBm)" if target.get("signal_dbm") else ""))
    api.log(f"vendor    {target.get('vendor') or 'unknown'}")
    api.log(f"clients   {target.get('clients') or 'unknown'}")

    api.write_text("wifi-target.json", json.dumps(target, indent=2) + "\n")
    api.progress(100, "target report saved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
