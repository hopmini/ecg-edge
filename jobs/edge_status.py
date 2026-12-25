"""Loopback operator diagnostics. Clinical reads require distinct configured token."""
import hmac
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from application.config import Config

OPERATOR_PAGE = b'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Local Edge operator diagnostics</title><h1>Local Edge operator diagnostics</h1>
<p>Infrastructure tool. OS operator supplies separate diagnostic token. No product role grants this token. Cloud data-plane simulation leaves local diagnostics and control polling active.</p>
<form id="form"><label>Diagnostic token <input id="token" type="password" autocomplete="off" required></label>
<button>Read local status</button></form><pre id="status" aria-live="polite"></pre>
<form id="ecg"><label>Session ID <input id="session" required></label><label>Start (ISO UTC) <input id="start" required></label>
<label>End (ISO UTC, maximum 30 seconds) <input id="end" required></label><button>Read local waveform</button></form>
<p id="result" aria-live="polite"></p><canvas id="wave" width="1000" height="240" style="max-width:100%" aria-label="Local ECG waveform"></canvas>
<script>
async function read(path) {const r=await fetch(path,{headers:{Authorization:'Bearer '+document.getElementById('token').value},credentials:'omit',cache:'no-store'});const data=await r.json();if(!r.ok)throw Error(data.error||'Read failed');return data;}
document.getElementById('form').onsubmit=async e=>{e.preventDefault();try{document.getElementById('status').textContent=JSON.stringify(await read('/status'),null,2);}catch(error){document.getElementById('status').textContent=error.message;}};
document.getElementById('ecg').onsubmit=async e=>{e.preventDefault();const out=document.getElementById('result');try{const q=new URLSearchParams({session_id:document.getElementById('session').value,start_at:document.getElementById('start').value,end_at:document.getElementById('end').value});const data=await read('/ecg?'+q);const values=data.samples||[];const canvas=document.getElementById('wave'),ctx=canvas.getContext('2d');ctx.clearRect(0,0,canvas.width,canvas.height);ctx.beginPath();values.forEach((v,i)=>{const x=i*canvas.width/Math.max(1,values.length-1),y=120-v*45;i?ctx.lineTo(x,y):ctx.moveTo(x,y);});ctx.stroke();out.textContent=values.length+' local samples. Infrastructure evidence, no clinical diagnosis.';}catch(error){out.textContent=error.message;}};
</script></html>'''


def start_status_server(processor, port=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Never log query strings, tokens or clinical content.

        def do_GET(self):
            route = urlsplit(self.path)
            if route.path == "/":
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(OPERATOR_PAGE)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; form-action 'self'")
                self.end_headers()
                self.wfile.write(OPERATOR_PAGE)
                return
            if route.path == "/health":
                status = processor.local_status()
                result = {k: status[k] for k in ("counts", "storage_error", "uplink_attempt_bytes")}
                return self.reply(200, result)
            if route.path not in ("/status", "/ecg"):
                return self.reply(404, {"error": "Not found"})
            token = Config.EDGE_STATUS_TOKEN
            supplied = self.headers.get("Authorization", "")
            if not token or hmac.compare_digest(token.encode(), Config.EDGE_API_KEY.encode()) or not hmac.compare_digest(supplied.encode(), f"Bearer {token}".encode()):
                return self.reply(403, {"error": "Diagnostic access disabled or denied"})
            if route.path == "/status":
                return self.reply(200, processor.local_status())
            try:
                values = parse_qs(route.query, strict_parsing=True)
                if set(values) != {"session_id", "start_at", "end_at"} or any(len(v)!=1 for v in values.values()):
                    raise ValueError()
                session = values["session_id"][0]
                if len(session)>36 or session not in processor.bindings:
                    return self.reply(404, {"error": "Session not found"})
                raw = processor.offline_store.read_raw(session, values["start_at"][0], values["end_at"][0])
                return self.reply(200, raw)
            except (ValueError, OverflowError):
                return self.reply(422, {"error": "Invalid session/time range; maximum 30 seconds"})

        def reply(self, code, value):
            body = json.dumps(value, allow_nan=False, separators=(",", ":")).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", Config.EDGE_STATUS_PORT if port is None else port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
