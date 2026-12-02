"""Tiny local upload page for adding user DuckyScript files.

Start it from Payloads -> BadUSB, open the shown URL on a phone/laptop on the
same Wi-Fi, and drag .duck/.txt files onto the page.  Files are written to the
normal user script folder; nothing is executed by the upload page.
"""

from __future__ import annotations

import json
import re
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ..config import Paths

PORT = 8081
MAX_BYTES = 256 * 1024
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,80}\.(duck|txt)$", re.IGNORECASE)

_state: dict[str, object] = {"server": None, "thread": None}


def local_ip() -> str:
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("8.8.8.8", 80))
            return str(sock.getsockname()[0])
        finally:
            sock.close()
    except OSError:
        return "device-ip"


def page_url() -> str:
    return f"http://{local_ip()}:{PORT}/"


def running() -> bool:
    server = _state.get("server")
    return server is not None


def validate_name(name: str) -> str | None:
    name = Path(str(name or "")).name.strip()
    if not NAME_RE.match(name):
        return None
    return name


def save_script(paths: Paths, name: str, content: str) -> tuple[bool, str]:
    safe = validate_name(name)
    if not safe:
        return False, "only .duck or .txt filenames are allowed"
    data = content.encode("utf-8")
    if len(data) > MAX_BYTES:
        return False, "script is larger than 256 KB"
    target = paths.data / "badusb" / "scripts" / safe
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return True, f"saved {safe}"


HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>CINDER Ducky Upload</title>
<style>
:root{color-scheme:dark}body{margin:0;background:#080e0c;color:#e2eee8;
font:16px system-ui,sans-serif;display:grid;place-items:center;min-height:100vh}
main{width:min(680px,92vw)}h1{color:#70ffb0;font-size:24px;margin:0 0 6px}
p{color:#9bb5a8;line-height:1.45}.warn{color:#ffd166}
#drop{border:2px dashed #335b46;border-radius:14px;padding:44px 20px;text-align:center;
background:#0d1713;cursor:pointer;transition:.15s}#drop.over{border-color:#70ffb0;background:#12251c}
#drop strong{display:block;font-size:20px;color:#e2eee8;margin-bottom:8px}
#log{margin-top:14px;white-space:pre-wrap;font:13px ui-monospace,monospace;color:#70ffb0}
input{display:none}.note{font-size:13px;color:#7b9b8b}
</style>
</head>
<body><main>
<h1>CINDER / DuckyScript upload</h1>
<p>Drag <code>.duck</code> or <code>.txt</code> files below, or click to choose files.</p>
<p class="warn">Authorized use only. Files are stored, not executed automatically.</p>
<div id="drop"><strong>Drop DuckyScript files here</strong><span class="note">max 256 KB each</span></div>
<input id="file" type="file" multiple accept=".duck,.txt,text/plain">
<div id="log"></div>
</main>
<script>
const drop=document.getElementById('drop'), input=document.getElementById('file'), log=document.getElementById('log');
async function upload(file){
  if(!/\.(duck|txt)$/i.test(file.name)){log.textContent += `\n${file.name}: not .duck/.txt`; return;}
  const text=await file.text();
  const r=await fetch('/upload',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({name:file.name,content:text})});
  const data=await r.json().catch(()=>({message:'bad response'}));
  log.textContent += `\n${file.name}: ${data.message||r.status}`;
}
drop.onclick=()=>input.click();
input.onchange=async()=>{for(const f of input.files) await upload(f); input.value='';};
for(const ev of ['dragenter','dragover']){drop.addEventListener(ev,e=>{e.preventDefault();drop.classList.add('over');});}
for(const ev of ['dragleave','drop']){drop.addEventListener(ev,e=>{e.preventDefault();drop.classList.remove('over');});}
drop.addEventListener('drop',async e=>{for(const f of e.dataTransfer.files) await upload(f);});
</script></body></html>
"""


class Handler(BaseHTTPRequestHandler):
    server_version = "CINDER-Ducky/1.0"

    def log_message(self, _fmt, *_args):
        return

    def _send(self, code: int, body: str, content_type: str = "text/html; charset=utf-8"):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802
        if self.path.split("?", 1)[0] in ("/", "/index.html"):
            self._send(200, HTML)
        else:
            self._send(404, "not found", "text/plain; charset=utf-8")

    def do_POST(self):  # noqa: N802
        if self.path.split("?", 1)[0] != "/upload":
            self._send(404, "not found", "text/plain; charset=utf-8")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BYTES + 8192:
            self._send(413, json.dumps({"ok": False, "message": "file too large"}),
                       "application/json")
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            name = str(payload.get("name", ""))
            content = str(payload.get("content", ""))
        except (ValueError, UnicodeDecodeError):
            self._send(400, json.dumps({"ok": False, "message": "bad JSON"}),
                       "application/json")
            return
        paths = getattr(self.server, "paths", None)
        if paths is None:
            self._send(503, json.dumps({"ok": False, "message": "no storage"}),
                       "application/json")
            return
        ok, message = save_script(paths, name, content)
        self._send(200 if ok else 400,
                   json.dumps({"ok": ok, "message": message}),
                   "application/json")


def start(paths: Paths, host: str = "0.0.0.0", port: int = PORT) -> str:
    stop()
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    server.paths = paths  # type: ignore[attr-defined]
    thread = threading.Thread(target=server.serve_forever, name="cinder-ducky-upload",
                              daemon=True)
    thread.start()
    _state["server"] = server
    _state["thread"] = thread
    return page_url()


def stop() -> None:
    server = _state.get("server")
    if server is not None:
        try:
            server.shutdown()
            server.server_close()
        except OSError:
            pass
    _state["server"] = None
    _state["thread"] = None
