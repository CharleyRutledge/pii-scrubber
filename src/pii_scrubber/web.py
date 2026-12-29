"""Local drag-and-drop web UI: `pii-scrubber web`.

A tiny stdlib HTTP server bound to 127.0.0.1 only. Files are processed on
this machine and never leave it; results live in a temp folder that is
deleted when the server stops.
"""

import json
import os
import re
import shutil
import signal
import tempfile
import threading
import uuid
import webbrowser
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from . import ocr
from .diagnostics import ensure_ner_ready
from .extractors import extract_text
from .image_redact import IMAGE_SUFFIXES
from .redact import redact_file

SUPPORTED = sorted({".txt", ".md", ".html", ".htm", ".pdf", ".docx", ".csv", ".json"} | IMAGE_SUFFIXES)
MAX_UPLOAD_MB = int(os.environ.get("PII_SCRUBBER_MAX_MB", "100"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
PREVIEW_CHARS = 6000


_ner = {"ready": threading.Event(), "ok": False, "detail": ""}


def prepare_ner() -> None:
    result = ensure_ner_ready()
    _ner["ok"], _ner["detail"] = result.ok, result.detail
    _ner["ready"].set()


def safe_name(raw: str) -> str:
    name = Path(unquote(raw or "")).name
    name = re.sub(r"[^\w.\- ()]", "_", name).strip(". ") or "upload"
    return name[:120]


def _plain_error(exc: Exception) -> str:
    """Library messages name the temporary file, which means nothing to the user."""
    if "pii-scrubber-web-" in str(exc):
        return "Couldn't open this file. It may be corrupt, or not really this type of file."
    return str(exc)


def process_upload(workdir: Path, filename: str, data: bytes, use_ner: bool, scan_images: bool) -> dict:
    """Redact one uploaded file; returns the JSON-able result for the UI."""
    name = safe_name(filename)
    suffix = Path(name).suffix.lower()
    if suffix not in SUPPORTED:
        raise ValueError(f"'{suffix or name}' files aren't supported. Supported: {', '.join(SUPPORTED)}")

    job = uuid.uuid4().hex
    jobdir = workdir / job
    jobdir.mkdir()
    try:
        return _redact_upload(jobdir, name, suffix, data, use_ner, scan_images)
    except BaseException:
        shutil.rmtree(jobdir, ignore_errors=True)
        raise


def _redact_upload(jobdir: Path, name: str, suffix: str, data: bytes, use_ner: bool, scan_images: bool) -> dict:
    src = jobdir / name
    src.write_bytes(data)
    out = jobdir / f"{Path(name).stem}_redacted{suffix}"

    ner_note = ""
    if use_ner:
        _ner["ready"].wait(timeout=900)
        if not _ner["ok"]:
            use_ner = False
            ner_note = "Name/place detection isn't available on this machine, so only pattern-based PII (emails, phones, IDs...) was removed."

    counts: dict = {}
    redact_file(src, output_path=out, use_ner=use_ner, ocr=scan_images, stats=counts)
    src.unlink()

    is_image = suffix in IMAGE_SUFFIXES
    preview = ""
    if not is_image:
        try:
            preview = extract_text(out)[:PREVIEW_CHARS]
        except Exception:
            preview = ""
    return {
        "id": jobdir.name,
        "name": out.name,
        "counts": counts,
        "total": sum(counts.values()),
        "is_image": is_image,
        "preview": preview,
        "note": ner_note,
    }


class _Handler(BaseHTTPRequestHandler):
    server_version = "pii-scrubber"
    workdir: Path

    def log_message(self, *args):
        pass

    def _host_ok(self) -> bool:
        """Only accept loopback Host/Origin values (blocks DNS rebinding and
        cross-site requests from other web pages)."""
        host = urlparse("//" + (self.headers.get("Host") or "")).hostname
        if host not in {"127.0.0.1", "localhost", "::1"}:
            return False
        origin = self.headers.get("Origin")
        return not origin or urlparse(origin).netloc == self.headers.get("Host")

    def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj: dict):
        self._send(code, json.dumps(obj).encode(), "application/json")

    def do_GET(self):
        if not self._host_ok():
            return self._json(403, {"error": "forbidden"})
        path = urlparse(self.path).path
        if path == "/api/status":
            return self._json(200, {"ner_ready": _ner["ready"].is_set(), "ner_ok": _ner["ok"], "ocr_downloading": ocr.downloading(), "max_mb": MAX_UPLOAD_MB})
        if path == "/":
            page = PAGE.replace("__SUPPORTED__", ", ".join(SUPPORTED)).replace("__MAX_MB__", str(MAX_UPLOAD_MB))
            return self._send(200, page.encode(), "text/html; charset=utf-8")
        m = re.fullmatch(r"/files/([0-9a-f]{32})", path)
        if m:
            jobdir = self.workdir / m.group(1)
            files = list(jobdir.iterdir()) if jobdir.is_dir() else []
            if not files:
                return self._json(404, {"error": "not found"})
            f = files[0]
            inline = "inline" if f.suffix.lower() in IMAGE_SUFFIXES else "attachment"
            ctype = "image/" + f.suffix.lower().lstrip(".").replace("jpg", "jpeg").replace("tif", "tiff") if inline == "inline" else "application/octet-stream"
            return self._send(200, f.read_bytes(), ctype,
                              {"Content-Disposition": f"{inline}; filename*=UTF-8''{quote(f.name)}"})
        self._json(404, {"error": "not found"})

    def do_POST(self):
        if not self._host_ok() or self.path != "/api/redact":
            return self._json(403, {"error": "forbidden"})
        filename = self.headers.get("X-Filename")
        if filename is None:
            return self._json(400, {"error": "missing X-Filename"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if length <= 0:
            return self._json(400, {"error": "Empty file."})
        if length > MAX_UPLOAD_BYTES:
            return self._json(413, {"error": f"File is larger than {MAX_UPLOAD_BYTES // 1024 // 1024} MB."})
        data = self.rfile.read(length)
        try:
            result = process_upload(
                self.workdir, filename, data,
                use_ner=self.headers.get("X-Use-Ner", "1") == "1",
                scan_images=self.headers.get("X-Ocr", "1") == "1",
            )
        except Exception as exc:
            return self._json(422, {"error": _plain_error(exc)})
        self._json(200, result)


def make_server(port: int = 8765, prepare: bool = False) -> tuple[ThreadingHTTPServer, Path]:
    workdir = Path(tempfile.mkdtemp(prefix="pii-scrubber-web-"))
    if prepare:
        threading.Thread(target=prepare_ner, daemon=True).start()
    else:
        _ner["ready"].set()
    handler = type("Handler", (_Handler,), {"workdir": workdir})
    return ThreadingHTTPServer(("127.0.0.1", port), handler), workdir


def already_running(port: int = 8765) -> bool:
    """Whether another PII Scrubber is serving this port."""
    connection = HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        connection.request("GET", "/api/status")
        return (connection.getresponse().getheader("Server") or "").startswith("pii-scrubber")
    except (OSError, HTTPException):
        return False
    finally:
        connection.close()


def serve(port: int = 8765, open_browser: bool = True) -> None:
    if port and already_running(port):
        url = f"http://127.0.0.1:{port}/"
        print(f"PII Scrubber is already running at {url}")
        if open_browser:
            webbrowser.open(url)
        return
    try:
        server, workdir = make_server(port, prepare=True)
    except OSError as exc:
        raise SystemExit(f"Could not start on port {port} ({exc.strerror}). Try another: pii-scrubber web --port 9000") from None
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"PII Scrubber is running at {url}\nEverything stays on this computer. Press Ctrl+C to stop.")
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()

    def stop(*_):
        raise KeyboardInterrupt

    try:
        for name in ("SIGTERM", "SIGHUP", "SIGBREAK"):
            if hasattr(signal, name) and threading.current_thread() is threading.main_thread():
                signal.signal(getattr(signal, name), stop)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        shutil.rmtree(workdir, ignore_errors=True)


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PII Scrubber</title>
<style>
:root{--bg:#f6f7f9;--card:#fff;--ink:#1b1f24;--mute:#5c6670;--line:#d8dde3;--accent:#2457d6;--ok:#16794c;--warn:#8a5a00;--bad:#b3261e}
@media(prefers-color-scheme:dark){:root{--bg:#14171b;--card:#1d2127;--ink:#e8ebef;--mute:#9aa4af;--line:#363c45;--accent:#6c97ff;--ok:#4cc58a;--warn:#e0b252;--bad:#ff8a80}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif}
main{max-width:760px;margin:0 auto;padding:32px 16px 64px}
h1{margin:0 0 4px;font-size:1.7rem}.sub{color:var(--mute);margin:0 0 24px}
ol.steps{display:flex;gap:8px;list-style:none;padding:0;margin:0 0 20px;flex-wrap:wrap}
ol.steps li{flex:1 1 180px;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px;font-size:.92rem}
ol.steps b{display:block;color:var(--accent)}
#drop{display:block;border:2px dashed var(--line);border-radius:14px;background:var(--card);padding:40px 20px;text-align:center;cursor:pointer;transition:.15s}
#drop:hover,#drop:focus-within,#drop.over{border-color:var(--accent);background:color-mix(in srgb,var(--accent) 8%,var(--card))}
#drop strong{font-size:1.15rem}#drop small{display:block;color:var(--mute);margin-top:6px}
#drop input{position:absolute;opacity:0;width:1px;height:1px}
.opts{display:flex;gap:20px;flex-wrap:wrap;margin:16px 0}.opts label{display:flex;gap:8px;align-items:flex-start;font-size:.95rem}
.opts small{display:block;color:var(--mute)}
.item{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin-top:12px}
.item h3{margin:0;font-size:1rem;word-break:break-all}.row{display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap}
.status{color:var(--mute);font-size:.92rem}.err{color:var(--bad)}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0}.chip{background:color-mix(in srgb,var(--accent) 14%,transparent);border-radius:999px;padding:2px 10px;font-size:.85rem}
.none{color:var(--warn)}.warn{color:var(--warn);font-size:.9rem;margin-top:8px}#status{margin:4px 0 0}
a.btn,button.btn{background:var(--accent);color:#fff;border:0;border-radius:8px;padding:8px 14px;font:inherit;text-decoration:none;cursor:pointer}
a.btn:hover{filter:brightness(1.1)}
pre{background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:10px;white-space:pre-wrap;max-height:260px;overflow:auto;font-size:.85rem}
img.prev{max-width:100%;border:1px solid var(--line);border-radius:8px;margin-top:8px}
details summary{cursor:pointer;color:var(--mute)}
.note{margin-top:28px;font-size:.88rem;color:var(--mute);border-top:1px solid var(--line);padding-top:14px}
.spin{display:inline-block;width:12px;height:12px;border:2px solid var(--line);border-top-color:var(--accent);border-radius:50%;animation:s .8s linear infinite;vertical-align:-2px;margin-right:6px}
@keyframes s{to{transform:rotate(360deg)}}
</style></head><body><main>
<h1>PII Scrubber</h1>
<p class="sub">Remove personal information from a file before you share or upload it. Runs only on this computer.</p>
<ol class="steps"><li><b>1. Add files</b>Drag them in or click the box.</li><li><b>2. We redact</b>Names, emails, phones, IDs, addresses&hellip;</li><li><b>3. Check &amp; download</b>Review the result, then save the clean copy.</li></ol>

<label id="drop" tabindex="-1">
  <input id="file" type="file" multiple>
  <strong>Drop files here, or click to choose</strong>
  <small>Documents (PDF, DOCX, TXT, CSV, JSON, HTML) and images (PNG, JPG, WEBP, BMP, TIFF)</small>
</label>

<div class="opts">
  <label><input type="checkbox" id="ner" checked><span>Detect names, places &amp; organisations<small>Slower; catches free-text names. Turn off for rules-only (emails, phones, IDs).</small></span></label>
  <label><input type="checkbox" id="ocr" checked><span>Scan images inside PDFs<small>Slower. Images you upload directly are always scanned.</small></span></label>
</div>

<p id="status" class="status" aria-live="polite"></p>
<div id="list" aria-live="polite"></div>

<p class="note"><b>Always double-check the result.</b> No scrubber catches everything &mdash; look over each redacted file before you share it. Files are processed locally, held in a temporary folder, and deleted when you stop the app. Supported: __SUPPORTED__. Images larger than __MAX_MB__&nbsp;MB are automatically resized to fit.</p>
</main>
<script>
const $=s=>document.querySelector(s), drop=$('#drop'), list=$('#list');
function el(t,p={},...k){const e=document.createElement(t);for(const[a,v]of Object.entries(p)){if(a==='class')e.className=v;else if(a==='text')e.textContent=v;else e.setAttribute(a,v)}k.forEach(c=>e.append(c));return e}
['dragenter','dragover'].forEach(n=>drop.addEventListener(n,e=>{e.preventDefault();drop.classList.add('over')}));
['dragleave','drop'].forEach(n=>drop.addEventListener(n,e=>{e.preventDefault();drop.classList.remove('over')}));
drop.addEventListener('drop',e=>handle([...e.dataTransfer.files]));
['dragover','drop'].forEach(n=>window.addEventListener(n,e=>e.preventDefault()));
$('#file').addEventListener('change',e=>{const picked=[...e.target.files];e.target.value='';handle(picked)});
const MAX=__MAX_MB__*1024*1024, IMG=/\.(png|jpe?g|webp|bmp|tiff?)$/i;
async function pollStatus(){
  try{const s=await (await fetch('/api/status')).json();
    if(!s.ner_ready){$('#status').textContent='Setting up name detection (first run only, one-time download)\u2026';setTimeout(pollStatus,2000)}
    else if(!s.ner_ok){$('#status').textContent='Name detection unavailable here \u2014 emails, phones, IDs and similar are still removed.';$('#ner').checked=false}
    else $('#status').textContent=''}catch(e){}
}
pollStatus();
async function fitImage(f){
  const bmp=await createImageBitmap(f), W=bmp.width, H=bmp.height, lim=MAX*0.98;
  const enc=async(scale,type,q)=>{const c=document.createElement('canvas');c.width=Math.max(1,Math.round(W*scale));c.height=Math.max(1,Math.round(H*scale));
    const x=c.getContext('2d');if(type==='image/jpeg'){x.fillStyle='#fff';x.fillRect(0,0,c.width,c.height)}x.drawImage(bmp,0,0,c.width,c.height);
    return{blob:await new Promise(r=>c.toBlob(r,type,q)),w:c.width,h:c.height}};
  const same=/\.png$/i.test(f.name)?'image/png':/\.webp$/i.test(f.name)?'image/webp':'image/jpeg';
  let r=await enc(1,same,0.95);
  if(r.blob&&r.blob.size<=lim)return{blob:r.blob,name:f.name,note:'Re-compressed to fit the '+(MAX/1048576|0)+' MB limit (same size, same format).'};
  for(let scale=1;scale>0.05;scale*=0.9){
    r=await enc(scale,'image/jpeg',0.95);
    if(r.blob&&r.blob.size<=lim)return{blob:r.blob,name:f.name.replace(/\.[^.]+$/,'')+'.jpg',
      note:(scale===1?'Converted to high-quality JPEG':'Resized '+W+'\u00d7'+H+' \u2192 '+r.w+'\u00d7'+r.h+' (high-quality JPEG)')+' to fit the '+(MAX/1048576|0)+' MB limit.'};
  }
  throw new Error('Could not shrink this image enough to fit.');
}
async function handle(files){for(const f of files)await one(f)}
async function one(f){
  const status=el('span',{class:'status'}),title=el('h3',{text:f.name}),body=el('div');
  const item=el('div',{class:'item'},el('div',{class:'row'},title,status),body);
  list.prepend(item);
  status.append(el('span',{class:'spin'}),'Scrubbing… (big images can take a minute)');
  let timer;
  try{
    let payload=f, fitNote='', sendName=f.name;
    if(f.size>MAX){
      if(!IMG.test(f.name))throw new Error('This file is over the '+(MAX/1048576|0)+' MB limit and can\u2019t be auto-shrunk.');
      status.lastChild.textContent='Shrinking to fit…'; const r2=await fitImage(f); payload=r2.blob; fitNote=r2.note; sendName=r2.name;
    }
    const say=status.lastChild.textContent;
    timer=setInterval(async()=>{try{const s=await (await fetch('/api/status')).json();status.lastChild.textContent=s.ocr_downloading?'Downloading the part that reads images (first time only)…':say}catch(e){}},1500);
    const r=await fetch('/api/redact',{method:'POST',body:payload,headers:{'X-Filename':encodeURIComponent(sendName),'X-Use-Ner':$('#ner').checked?'1':'0','X-Ocr':$('#ocr').checked?'1':'0'}});
    clearInterval(timer);
    const j=await r.json(); if(!r.ok) throw new Error(j.error||'Something went wrong');
    status.textContent='Done'; title.textContent=f.name;
    const url='/files/'+j.id;
    body.append(el('div',{class:'row'},
      j.total?el('span',{text:j.total+' item'+(j.total>1?'s':'')+' redacted'}):el('span',{class:'none',text:'Nothing detected — review it manually before sharing.'}),
      el('a',{class:'btn',href:url,download:j.name,text:'Download '+j.name})));
    if(j.total)body.append(el('div',{class:'chips'},...Object.entries(j.counts).sort().map(([k,v])=>el('span',{class:'chip',text:k+' × '+v}))));
    for(const n of [fitNote,j.note])if(n)body.append(el('div',{class:'warn',text:n}));
    if(j.is_image)body.append(el('img',{class:'prev',src:url,alt:'Redacted preview of '+j.name}));
    else if(j.preview)body.append(el('details',{open:''},el('summary',{text:'Preview of redacted text'}),el('pre',{text:j.preview})));
  }catch(e){clearInterval(timer);status.className='status err';status.textContent='Failed: '+e.message}
}
</script></body></html>
"""
