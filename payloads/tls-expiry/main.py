import json
import os

import cinder_api as api


def main():
    try:
        args = json.loads(os.environ.get("CINDER_ARGS", "{}"))
    except ValueError:
        args = {}
    host = str(args.get("host", "example.com")).strip()
    api.log(f"checking TLS certificate for {host}")
    try:
        info = api.tls_expiry(host)
    except api.ScopeError as exc:
        api.log(f"!scope blocked: {exc}")
        return 2
    except api.ActiveDenied as exc:
        api.log(f"!active denied: {exc}")
        return 3
    except Exception as exc:
        api.log(f"!failed: {exc}")
        return 1
    api.log(f"expires {info['not_after']} ({info['days']} days)")
    api.log(f"subject {info['subject'].get('commonName', '?')}")
    api.write_text("tls-expiry.json", json.dumps(info, indent=2) + "\n")
    api.progress(100, "done")
    return 0 if info["days"] > 14 else 5


if __name__ == "__main__":
    raise SystemExit(main())
