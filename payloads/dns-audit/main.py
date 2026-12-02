import socket

import cinder_api as api

HOSTS = ["example.com", "example.net", "localhost"]


def main():
    api.log("resolving a fixed documentation host set")
    lines = []
    for i, host in enumerate(HOSTS):
        if api.stop_requested():
            api.log("stop requested")
            return 130
        try:
            infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
            addresses = sorted({info[4][0] for info in infos})
            line = f"{host:<16} " + ", ".join(addresses)
        except OSError as exc:
            line = f"{host:<16} !{exc}"
        api.log(line)
        lines.append(line)
        api.progress((i + 1) * 100 / len(HOSTS), host)
    api.write_text("dns-audit.txt", "\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
