import glob

import cinder_api as api


def main():
    devices = sorted(glob.glob("/dev/lirc*"))
    if not devices:
        api.log("!no /dev/lirc* device")
        return 1
    api.log(f"listening on {devices[0]} for 8 seconds")
    result = api.run(["timeout", "8", "mode2", "-d", devices[0]], timeout=12)
    lines = (result.stdout or result.stderr).splitlines()
    pulses = [ln for ln in lines if ln.startswith("pulse")]
    spaces = [ln for ln in lines if ln.startswith("space")]
    api.log(f"captured {len(pulses)} pulses and {len(spaces)} spaces")
    for line in lines[:200]:
        api.log(line)
    api.write_text("ir-capture.txt", "\n".join(lines) + "\n")
    api.progress(100, "done")
    return 0 if pulses else 4


if __name__ == "__main__":
    raise SystemExit(main())
