import cinder_api as api


def main():
    api.log(f"payload id: {api.payload_id()}")
    api.log(f"dry-run: {api.dry_run()}")
    api.log(f"active confirmed: {api.allow_active()}")
    api.log(f"data dir: {api.data_dir()}")
    for i, step in enumerate(("log", "progress", "confined write", "scope probe")):
        if api.stop_requested():
            api.log("stop requested")
            return 130
        api.progress((i + 1) * 25, step)
        api.log(f"step {i + 1}: {step}")
        api.sleep(0.15)
    target = api.write_text("selftest.txt", "CINDER payload SDK self-test\n")
    api.log(f"wrote {target}")
    api.log(f"scope 10.0.0.1 allowed: {api.scope_check('10.0.0.1')}")
    api.log(f"scope 203.0.113.5 allowed: {api.scope_check('203.0.113.5')}")
    try:
        api.require_active("203.0.113.5")
        api.log("!active guard did not fire")
        return 1
    except api.ActiveDenied as exc:
        api.log(f"active guard fired as expected: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
