"""WiGLE wardriving: GPS, CSV recording, keys/upload UI.

GPS comes from gpsd (the Cap LoRa-1262 GPS on /dev/serial0) or a phone
browser that posts its position to the local wardrive web UI.  Observations
are written in WiGLE CSV v1.6 and uploaded with the WiGLE v2 API.
"""

from __future__ import annotations

import csv
import datetime as dt
import html
import json
import os
import secrets
import socket
import ssl
import threading
import time
import urllib.parse
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .capability import run, tool

WIGLE_URL = "https://api.wigle.net/api/v2/file/upload"
CSV_HEADER = ("MAC,SSID,AuthMode,FirstSeen,Channel,Frequency,RSSI,"
              "CurrentLatitude,CurrentLongitude,AltitudeMeters,"
              "AccuracyMeters,RCOIs,MfgrId,Type")
APP_VERSION = "0.1"
GPSD_SOCKET = Path("/var/run/gpsd.sock")


# ---------------------------------------------------------------------------
# GPS


@dataclass
class GpsFix:
    lat: float
    lon: float
    altitude: float = 0.0
    accuracy: float = 0.0
    source: str = "gps"
    ts: float = 0.0

    def __post_init__(self) -> None:
        if not self.ts:
            self.ts = time.time()


def _gpsd_fix(timeout: float = 1.2) -> GpsFix | None:
    if not GPSD_SOCKET.exists():
        return None
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(0.4)
    try:
        sock.connect(str(GPSD_SOCKET))
        sock.sendall(b'?WATCH={"enable":true,"json":true}\n')
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                data = sock.recv(4096)
            except (socket.timeout, OSError):
                break
            if not data:
                break
            for line in data.decode("utf-8", "replace").splitlines():
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if obj.get("class") != "TPV":
                    continue
                lat, lon = obj.get("lat"), obj.get("lon")
                if lat is None or lon is None:
                    continue
                return GpsFix(float(lat), float(lon),
                              float(obj.get("alt") or 0),
                              float(obj.get("epy") or 0),
                              "gpsd", time.time())
    except OSError:
        return None
    finally:
        try:
            sock.close()
        except OSError:
            pass
    return None


class GpsReader:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._phone: GpsFix | None = None
        self._last: GpsFix | None = None
        self.last_error = ""

    def phone_update(self, lat: float, lon: float, accuracy: float = 0,
                     altitude: float = 0) -> None:
        with self._lock:
            self._phone = GpsFix(lat, lon, altitude, accuracy, "phone", time.time())
            self._last = self._phone

    def phone_age(self) -> float:
        with self._lock:
            if self._phone is None:
                return 9999.0
            return time.time() - self._phone.ts

    def fix(self) -> GpsFix | None:
        with self._lock:
            if self._phone is not None and time.time() - self._phone.ts < 15:
                return self._phone
        found = _gpsd_fix()
        if found is not None:
            self._last = found
            self.last_error = ""
            return found
        self.last_error = "no GPS fix (gpsd/serial or phone GPS)"
        return None

    def status(self) -> str:
        with self._lock:
            fix = self._phone if (self._phone is not None
                                  and time.time() - self._phone.ts < 15) else self._last
        if fix is None:
            return "no fix"
        age = int(max(0, time.time() - fix.ts))
        return f"{fix.lat:.5f},{fix.lon:.5f} {fix.source} {age}s"


# ---------------------------------------------------------------------------
# files and WiGLE CSV


def wardrive_dir(paths) -> Path:
    return Path(paths.data) / "wardrive"


def credentials_path(paths) -> Path:
    return wardrive_dir(paths) / "wigle.json"


def load_credentials(paths) -> dict:
    try:
        raw = json.loads(credentials_path(paths).read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        return {}


def save_credentials(paths, name: str, token: str, donate: bool = False) -> Path:
    target = credentials_path(paths)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"name": name, "token": token,
                                  "donate": bool(donate)}, indent=2) + "\n",
                      encoding="utf-8")
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    return target


def files(paths) -> list[Path]:
    root = wardrive_dir(paths)
    try:
        return sorted(root.glob("wardrive-*.csv"), reverse=True)
    except OSError:
        return []


def latest_file(paths) -> Path | None:
    rows = files(paths)
    return rows[0] if rows else None


def auth_mode(security: str) -> str:
    value = (security or "").upper()
    if "WPA3" in value or "SAE" in value:
        return "[WPA3-SAE-CCMP][ESS]"
    if "EAP" in value or "802.1" in value or "ENT" in value:
        return "[WPA2-EAP-CCMP][ESS]"
    if "WPA2" in value:
        return "[WPA2-PSK-CCMP][ESS]"
    if "WPA" in value:
        return "[WPA-PSK-TKIP][ESS]"
    if "WEP" in value:
        return "[WEP][ESS]"
    return "[ESS]"


def frequency(channel: str, stored: int | None = None) -> str:
    if stored:
        return str(stored)
    try:
        ch = int(channel)
    except (TypeError, ValueError):
        return ""
    if ch == 14:
        return "2484"
    if 1 <= ch <= 13:
        return str(2407 + ch * 5)
    return str(5000 + ch * 5)


def _stamp(epoch: float) -> str:
    return dt.datetime.fromtimestamp(epoch, dt.timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S")


def _row(ap, fix: GpsFix) -> list[str]:
    return [
        ap.bssid, ap.ssid, auth_mode(ap.security), _stamp(fix.ts),
        str(ap.channel or ""), frequency(ap.channel, ap.frequency),
        str(ap.dbm if ap.dbm is not None else ""),
        f"{fix.lat:.8f}", f"{fix.lon:.8f}",
        f"{fix.altitude:.1f}", f"{fix.accuracy:.1f}", "", "", "WIFI",
    ]


class WardriveRecorder:
    def __init__(self, paths, scanner, gps: GpsReader):
        self.paths = paths
        self.scanner = scanner
        self.gps = gps
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._rows: dict[tuple[str, int], bool] = {}
        self.file: Path | None = None
        self.observations = 0
        self.networks: set[str] = set()
        self.last_error = ""
        self.last_fix: GpsFix | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        root = wardrive_dir(self.paths)
        root.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        self.file = root / f"wardrive-{stamp}.csv"
        self.file.write_text(
            "WigleWifi-1.6,appRelease=CINDER " + APP_VERSION +
            ",model=CardputerZero,release=Kali,device=cinder,display=320x170,"
            "board=CM0,brand=M5Stack,star=Sol,body=3,subBody=0\n" +
            CSV_HEADER + "\n", encoding="utf-8")
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop,
                                        name="cinder-wardrive", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3)
            self._thread = None

    def _loop(self) -> None:
        with self.file.open("a", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh, lineterminator="\n")
            while not self._stop.wait(2.0):
                fix = self.gps.fix()
                if fix is None:
                    self.last_error = self.gps.last_error
                    continue
                self.last_fix = fix
                self.last_error = ""
                snap = self.scanner.snapshot() if self.scanner is not None else None
                if not snap:
                    continue
                for ap in snap["aps"]:
                    if not ap.bssid or ap.dbm is None:
                        continue
                    bucket = int(fix.ts // 5)
                    key = (ap.bssid, bucket)
                    if key in self._rows:
                        continue
                    self._rows[key] = True
                    writer.writerow(_row(ap, fix))
                    self.observations += 1
                    self.networks.add(ap.bssid)
                fh.flush()
                if len(self._rows) > 4000:
                    self._rows = dict(list(self._rows.items())[-2000:])

    def status(self) -> list[str]:
        return [
            f"file        {self.file.name if self.file else '-'}",
            f"recording   {self.running}",
            f"observations {self.observations}",
            f"networks    {len(self.networks)}",
            f"gps         {self.gps.status()}",
            f"error       {self.last_error or '-'}",
        ]


# ---------------------------------------------------------------------------
# WiGLE upload


def upload(paths, csv_path: Path | None, job=None) -> tuple[bool, str]:
    creds = load_credentials(paths)
    name = str(creds.get("name") or "").strip()
    token = str(creds.get("token") or "").strip()
    if not name or not token:
        return False, "WiGLE API name/token not set (open the wardrive web UI)"
    target = csv_path or latest_file(paths)
    if target is None or not target.exists():
        return False, "no wardrive CSV to upload"
    if tool("curl") is None:
        return False, "curl is not installed"
    if job:
        job.log(f"$ upload {target.name} ({target.stat().st_size} bytes)")
    argv = ["curl", "-sS", "--max-time", "180",
            "-u", f"{name}:{token}",
            "-F", f"file=@{target};type=text/csv",
            "-F", "donate=" + ("on" if creds.get("donate") else "off"),
            WIGLE_URL]
    rc, out, err = run(argv, timeout=190)
    text = (out or err).strip()
    if job and text:
        job.log(text[:4000])
    if rc != 0:
        return False, text or f"curl exited {rc}"
    try:
        data = json.loads(text)
    except ValueError:
        return False, text or "invalid WiGLE response"
    if data.get("success"):
        return True, str(data.get("message") or "upload accepted")
    return False, str(data.get("message") or data)


# ---------------------------------------------------------------------------
# local web UI and phone GPS


def _local_ip() -> str:
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("192.0.2.1", 9))
            return sock.getsockname()[0]
        finally:
            sock.close()
    except OSError:
        return "127.0.0.1"


def qr_matrix(text: str) -> list[list[bool]]:
    try:
        import qrcode
    except ImportError:
        return []
    code = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,
                         box_size=1, border=0)
    code.add_data(text)
    code.make(fit=True)
    return [[bool(cell) for cell in row] for row in code.get_matrix()]


class WardriveWeb:
    def __init__(self, paths, gps: GpsReader):
        self.paths = paths
        self.gps = gps
        self.token = secrets.token_urlsafe(9)
        self.server: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self.port = 0
        self.scheme = "https"
        self.error = ""
        self._cert_dir = wardrive_dir(paths)

    def start(self) -> bool:
        handler = _handler_for(self)
        cert = self._cert()
        if cert is not None:
            cert_path, key_path = cert
            try:
                self.server = ThreadingHTTPServer(("0.0.0.0", 8443), handler)
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ctx.load_cert_chain(cert_path, key_path)
                self.server.socket = ctx.wrap_socket(
                    self.server.socket, server_side=True)
                self.port, self.scheme = 8443, "https"
            except OSError as exc:
                self.error = f"https: {exc}"
                self.server = None
        if self.server is None:
            try:
                self.server = ThreadingHTTPServer(("0.0.0.0", 8090), handler)
                self.port, self.scheme = 8090, "http"
            except OSError as exc:
                self.error = f"listen: {exc}"
                return False
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       name="cinder-wardrive-web", daemon=True)
        self.thread.start()
        return True

    def stop(self) -> None:
        if self.server is not None:
            try:
                self.server.shutdown()
                self.server.server_close()
            except OSError:
                pass
            self.server = None
        if self.thread is not None:
            self.thread.join(timeout=2)
            self.thread = None

    def _cert(self) -> tuple[Path, Path] | None:
        if tool("openssl") is None:
            return None
        self._cert_dir.mkdir(parents=True, exist_ok=True)
        cert = self._cert_dir / "wardrive-cert.pem"
        key = self._cert_dir / "wardrive-key.pem"
        if cert.exists() and key.exists():
            return cert, key
        rc, _, _ = run([
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
            "-days", "3650", "-subj", "/CN=cinder-wardrive",
            "-addext", f"subjectAltName=IP:{_local_ip()}",
            "-keyout", str(key), "-out", str(cert),
        ], timeout=30)
        if rc == 0 and cert.exists() and key.exists():
            return cert, key
        return None

    def base(self, path: str) -> str:
        return f"{self.scheme}://{_local_ip()}:{self.port}{path}?token={self.token}"

    def gps_url(self) -> str:
        return self.base("/gps")

    def keys_url(self) -> str:
        return self.base("/")

    def status(self) -> dict:
        return {
            "running": self.server is not None,
            "scheme": self.scheme,
            "port": self.port,
            "error": self.error,
            "token": self.token,
        }


def _handler_for(web: WardriveWeb):
    class Handler(BaseHTTPRequestHandler):
        server_version = "CinderWardrive/1.0"

        def log_message(self, *_args) -> None:
            return

        def _token_ok(self) -> bool:
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            return query.get("token", [""])[0] == web.token

        def _send(self, code: int, body: str, ctype: str = "text/html") -> None:
            data = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            path = urllib.parse.urlparse(self.path).path
            if path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return
            if not self._token_ok():
                self._send(403, "<h1>token required</h1>")
                return
            if path == "/gps":
                self._send(200, _gps_page(web))
            elif path == "/status":
                self._send(200, json.dumps(web.gps.status()), "application/json")
            else:
                self._send(200, _keys_page(web))

        def do_POST(self) -> None:
            path = urllib.parse.urlparse(self.path).path
            if not self._token_ok():
                self._send(403, "<h1>token required</h1>")
                return
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(max(0, min(length, 16384)))
            if path == "/gps/update":
                try:
                    data = json.loads(body.decode("utf-8"))
                    web.gps.phone_update(float(data["lat"]), float(data["lon"]),
                                         float(data.get("accuracy") or 0),
                                         float(data.get("altitude") or 0))
                    self._send(200, '{"ok":true}', "application/json")
                except (ValueError, KeyError, TypeError):
                    self._send(400, '{"ok":false}', "application/json")
                return
            if path == "/keys":
                form = urllib.parse.parse_qs(body.decode("utf-8", "replace"))
                name = form.get("name", [""])[0].strip()
                token = form.get("token", [""])[0].strip()
                donate = form.get("donate", [""])[0] in ("on", "1", "yes")
                save_credentials(web.paths, name, token, donate)
                self.send_response(303)
                self.send_header("Location", web.base("/"))
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if path == "/upload":
                ok, message = upload(web.paths, latest_file(web.paths))
                self._send(200, _result_page(ok, message))
                return
            self._send(404, "not found")

    return Handler


def _html(title: str, body: str) -> str:
    return ("<!doctype html><html><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(title)}</title><style>"
            "body{background:#0d0f12;color:#eef2ee;font:16px system-ui;margin:0;padding:20px}"
            "input{width:100%;padding:10px;margin:6px 0 14px;background:#15191d;"
            "color:#eef2ee;border:1px solid #3a444b;border-radius:6px}"
            "button{padding:10px 16px;background:#3ee0c2;color:#07110f;border:0;"
            "border-radius:6px;font-weight:700}code{color:#3ee0c2;word-break:break-all}"
            ".box{max-width:520px;margin:auto}h1{color:#3ee0c2}</style></head><body>"
            f"<div class='box'><h1>{html.escape(title)}</h1>{body}</div></body></html>")


def _keys_page(web: WardriveWeb) -> str:
    creds = load_credentials(web.paths)
    rows = files(web.paths)
    last = rows[0].name if rows else "none"
    body = f"""
<p>WiGLE API credentials are stored locally with mode 600.</p>
<form method='post' action='/keys?token={web.token}'>
<label>API name</label><input name='name' value='{html.escape(str(creds.get("name", "")))}'>
<label>API token</label><input name='token' type='password'
 value='{html.escape(str(creds.get("token", "")))}'>
<label><input type='checkbox' name='donate' value='on'
 {'checked' if creds.get('donate') else ''}> donate data (public WiGLE)</label>
<button>Save keys</button></form>
<p>Latest file: <code>{html.escape(last)}</code></p>
<form method='post' action='/upload?token={web.token}'><button>Upload latest</button></form>
<p><a style='color:#3ee0c2' href='/gps?token={web.token}'>Phone GPS page</a></p>
"""
    return _html("CINDER WiGLE", body)


def _gps_page(web: WardriveWeb) -> str:
    return _html("CINDER phone GPS", f"""
<p>Allow location access. This page sends your position to CINDER while open.</p>
<p>Status: <code id='s'>waiting</code></p>
<script>
const out=document.getElementById('s');
function send(lat,lon,acc,alt){{
 fetch('/gps/update?token={web.token}',{{method:'POST',headers:{{'Content-Type':'application/json'}},
 body:JSON.stringify({{lat:lat,lon:lon,accuracy:acc||0,altitude:alt||0}})}})
 .then(r=>r.json()).then(()=>{{out.textContent=lat.toFixed(6)+', '+lon.toFixed(6)+
 ' ±'+Math.round(acc||0)+'m';}}).catch(()=>{{out.textContent='send failed';}});
}}
function sendPos(p){{send(p.coords.latitude,p.coords.longitude,
 p.coords.accuracy,p.coords.altitude||0);}}
navigator.geolocation.watchPosition(sendPos,e=>out.textContent='GPS: '+e.message,
 {{enableHighAccuracy:true,maximumAge:1000,timeout:15000}});
</script>
<hr>
<p>If your browser blocks location over a self-signed certificate, enter it:</p>
<label>Latitude</label><input id='lat' inputmode='decimal'>
<label>Longitude</label><input id='lon' inputmode='decimal'>
<button onclick="send(parseFloat(document.getElementById('lat').value),
 parseFloat(document.getElementById('lon').value),0,0)">Send</button>""")


def _result_page(ok: bool, message: str) -> str:
    return _html("CINDER WiGLE upload",
                 f"<p><strong>{'OK' if ok else 'FAILED'}</strong></p>"
                 f"<p><code>{html.escape(message)}</code></p>"
                 f"<p><a style='color:#3ee0c2' href='/'>Back</a></p>")


# ---------------------------------------------------------------------------
# session


class WardriveSession:
    def __init__(self, paths, scanner):
        self.paths = paths
        self.scanner = scanner
        self.gps = GpsReader()
        self.recorder = WardriveRecorder(paths, scanner, self.gps)
        self.web: WardriveWeb | None = None
        self.error = ""

    def start(self) -> bool:
        self.web = WardriveWeb(self.paths, self.gps)
        if not self.web.start():
            self.error = self.web.error
            return False
        self.recorder.start()
        return True

    def stop(self) -> None:
        self.recorder.stop()
        if self.web is not None:
            self.web.stop()
            self.web = None

    @property
    def running(self) -> bool:
        return self.recorder.running

    def status(self) -> dict:
        return {
            "running": self.running,
            "records": self.recorder.observations,
            "networks": len(self.recorder.networks),
            "file": self.recorder.file.name if self.recorder.file else "",
            "gps": self.gps.status(),
            "web": self.web.status() if self.web else {},
            "error": self.error or self.recorder.last_error,
        }
