import cinder_api as api


def main():
    result = api.run(["gpioinfo"], timeout=8)
    if not result.ok:
        api.log("!gpioinfo failed: " + (result.stderr or result.stdout).strip())
        return result.code or 1
    lines = result.stdout.splitlines()
    for line in lines:
        api.log(line)
    api.write_text("gpioinfo.txt", "\n".join(lines) + "\n")
    api.progress(100, f"{len(lines)} lines")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
