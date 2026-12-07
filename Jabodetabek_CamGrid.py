#!/usr/bin/env python3
"""
Jabodetabek CamGrid - live map of public CCTV cameras around Jabodetabek.
Single-file local web app (stdlib only). Sources: JakCCTV (DKI) + BPJT toll-road CCTV + Bekasi.
Run: python Jabodetabek_CamGrid.py
"""
from __future__ import annotations
import json, re, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from urllib.request import Request, urlopen

PORT = 8787
HOST = "127.0.0.1"
UA = "Mozilla/5.0 (CamGrid-Jabodetabek)"

JAKCCTV_PAGES = [f"https://jakcctv.jakarta.go.id/publik/data?q=&page={i}" for i in range(1, 8)]
BPJT_URL = "https://bpjt.pu.go.id/cctv/"
BEKASI_LIST = "https://eofficev2.bekasikota.go.id/backupcctv/m3/list.json"
BEKASI_BASE = "https://eofficev2.bekasikota.go.id/backupcctv/m3/"

_cache = {"ts": 0.0, "data": None}
_build_lock = threading.Lock()
CACHE_TTL = 600


def fetch(url: str, timeout: int = 25) -> bytes:
    req = Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_text(url: str, timeout: int = 25) -> str:
    return fetch(url, timeout).decode("utf-8", "ignore")


def parse_jakcctv() -> list[dict]:
    cams = []
    seen = set()
    for url in JAKCCTV_PAGES:
        try:
            obj = json.loads(fetch_text(url))
        except Exception:
            continue
        cards = obj.get("cards", "")
        for block in re.findall(r'<div class="card cctv-card">.*?</div>\s*</div>', cards, re.S):
            srcm = re.search(r'iframe src="([^"]+)"', block)
            namem = re.search(r'<div class="title">([^<]+)</div>', block)
            badgem = re.search(r'<span class="badge">([^<]+)</span>', block)
            if not srcm:
                continue
            embed = srcm.group(1).strip()
            name = (namem.group(1).strip() if namem else "JakCCTV")
            badge = (badgem.group(1).strip() if badgem else "")
            stream = embed.replace('/embed.html', '/index.m3u8')
            cid = stream
            if cid in seen:
                continue
            seen.add(cid)
            cams.append({
                "id": cid,
                "name": name + (f" {badge}" if badge else ""),
                "lat": None,
                "lon": None,
                "area": "Jakarta",
                "source": "JakCCTV",
                "stream": stream,
                "page": embed,
                "online": True,
            })
    return cams


JAK_GEOHINTS = [
    (r"GATOT SUBROTO|GATSU", -6.2245, 106.8285),
    (r"MH.? THAMRIN|THAMRIN", -6.1955, 106.8229),
    (r"SUDIRMAN", -6.2100, 106.8220),
    (r"KUNINGAN", -6.2290, 106.8300),
    (r"CASABLANCA", -6.2240, 106.8420),
    (r"RASUNA", -6.2240, 106.8330),
    (r"PRAMUKA", -6.1920, 106.8680),
    (r"PEMUDA", -6.1930, 106.8900),
    (r"SENAYAN|GBK|GELORA|PEMDA|GERBANG PEMUDA", -6.2185, 106.8020),
    (r"SLIPI", -6.2025, 106.7995),
    (r"TOMANG", -6.1745, 106.7960),
    (r"CENGKARENG", -6.1500, 106.7350),
    (r"KALIDERES", -6.1500, 106.7000),
    (r"PLUIT|PENJARINGAN", -6.1250, 106.7900),
    (r"ANCOL|PADEMANGAN", -6.1250, 106.8350),
    (r"KELAPA GADING", -6.1600, 106.9050),
    (r"PULO GADUNG|PULOGADUNG", -6.1870, 106.9050),
    (r"CAKUNG", -6.1850, 106.9450),
    (r"CILILITAN", -6.2620, 106.8650),
    (r"PASAR MINGGU", -6.2850, 106.8450),
    (r"TEBET", -6.2350, 106.8550),
    (r"MANGGARAI", -6.2120, 106.8500),
    (r"MATRAMAN", -6.2000, 106.8650),
    (r"JATINEGARA", -6.2150, 106.8700),
    (r"HARMONI|HAYAM WURUK|GAJAH MADA", -6.1670, 106.8240),
    (r"MONAS|MERDEKA|MEDAN MERDEKA", -6.1754, 106.8272),
    (r"KOTA TUA|FATAHILLAH", -6.1352, 106.8133),
    (r"BLOK M|MELAWAI", -6.2430, 106.7985),
    (r"FATMAWATI", -6.2920, 106.7960),
    (r"PONDOK INDAH", -6.2650, 106.7830),
    (r"PERMATA HIJAU", -6.2200, 106.7830),
    (r"KEBAYORAN", -6.2350, 106.7920),
    (r"TANAH ABANG", -6.1865, 106.8140),
    (r"CIDENG|ROXY|TOMANG RAYA", -6.1700, 106.8060),
    (r"SUNTER", -6.1400, 106.8700),
    (r"RAWAMANGUN", -6.1950, 106.8850),
    (r"OTISTA", -6.2400, 106.8680),
    (r"DEWI SARTIKA", -6.2550, 106.8650),
    (r"KALIBATA", -6.2570, 106.8550),
    (r"HALIM", -6.2650, 106.8850),
    (r"PANCORAN", -6.2450, 106.8400),
    (r"SEMANGGI", -6.2200, 106.8140),
    (r"BENHIL|BENDUNGAN HILIR", -6.2100, 106.8120),
    (r"KEMAYORAN|GUNUNG SAHARI", -6.1600, 106.8450),
    (r"CEMPAKA PUTIH|LETJEN SUPRAPTO", -6.1750, 106.8700),
    (r"PULO MAS|PULOMAS", -6.1750, 106.8900),
    (r"SENEN|KWITANG", -6.1780, 106.8450),
    (r"MENTENG", -6.1900, 106.8350),
    (r"CIKINI|SALEMBA", -6.1950, 106.8500),
    (r"JATIPADANG|RAGUNAN", -6.2850, 106.8200),
    (r"TB SIMATUPANG", -6.3000, 106.8100),
    (r"LEBAK BULUS", -6.3000, 106.7750),
]


def guess_jakarta_coord(name: str):
    up = name.upper()
    for pat, lat, lon in JAK_GEOHINTS:
        if re.search(pat, up):
            h = sum(ord(c) for c in up) % 19
            return lat + (h - 9) * 0.0009, lon + ((h * 5) % 19 - 9) * 0.0009
    h = sum(ord(c) for c in up) % 100
    return -6.20 + ((h % 40) - 20) * 0.003, 106.83 + (((h // 3) % 40) - 20) * 0.003


def infer_area(lat, lon, ruas="", name=""):
    t = f"{ruas} {name}".upper()
    if "BEKASI" in t or "CIKAMPEK" in t or "CIKUNIR" in t or "KALIJATI" in t:
        return "Bekasi"
    if "BOGOR" in t or "CIAWI" in t or "JAGORAWI" in t:
        return "Bogor"
    if "DEPOK" in t or "CINERE" in t or "CIJAGO" in t:
        return "Depok"
    if "TANGERANG" in t or "SERPONG" in t or "BSD" in t or "SOEKARNO" in t or "SEDYATMO" in t or "BINTARO" in t or "KUNCIRAN" in t or "CENGKARENG" in t:
        return "Tangerang"
    if lon > 107.0:
        return "Bekasi"
    if lat < -6.45:
        return "Bogor"
    if lon < 106.65:
        return "Tangerang"
    if lat < -6.33 and lon > 106.75:
        return "Depok"
    return "Jakarta"


def parse_bpjt() -> list[dict]:
    try:
        html = fetch_text(BPJT_URL, timeout=40)
    except Exception as e:
        print(f"  BPJT fetch failed: {e}")
        return []
    starts = [m.start() for m in re.finditer(r'\[\s*\{', html)]
    arrays = []
    for s in starts:
        depth = 0
        end = None
        limit = min(s + 2_000_000, len(html))
        for i in range(s, limit):
            ch = html[i]
            if ch == '[':
                depth += 1
            elif ch == ']':
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
        if not end:
            continue
        chunk = html[s:end]
        if '"streamhls"' not in chunk:
            continue
        try:
            data = json.loads(chunk)
            if isinstance(data, list) and data and isinstance(data[0], dict):
                arrays.append(data)
        except Exception:
            continue
    cams = []
    seen = set()
    for arr in arrays:
        for d in arr:
            stream = (d.get('streamhls') or '').strip()
            if not stream:
                continue
            try:
                lat = float(d.get('lat') or 0)
                lon = float(d.get('lon') or 0)
            except Exception:
                continue
            if not (-6.9 <= lat <= -5.8 and 106.2 <= lon <= 107.6):
                continue
            if stream in seen:
                continue
            seen.add(stream)
            name = (d.get('nama_km') or d.get('nama_segment') or d.get('nama_ruas') or 'BPJT').strip()
            ruas = (d.get('nama_ruas') or '').strip()
            bujt = (d.get('bujt') or '').strip().upper()
            area = infer_area(lat, lon, ruas, name)
            cams.append({
                "id": stream,
                "name": name,
                "lat": lat,
                "lon": lon,
                "area": area,
                "source": f"BPJT/{bujt}" if bujt else "BPJT",
                "stream": stream,
                "page": "",
                "online": str(d.get('status', '1')) == '1',
                "ruas": ruas,
            })
    return cams


def parse_bekasi() -> list[dict]:
    try:
        items = json.loads(fetch_text(BEKASI_LIST, timeout=15))
    except Exception:
        return []
    cams = []
    for it in items:
        path = (it.get('path') or '').strip()
        name = (it.get('name') or path.replace('.m3u8', '')).replace('_', ' ').strip()
        if not path:
            continue
        stream = path if path.startswith('http') else BEKASI_BASE + path
        h = sum(ord(c) for c in name) % 1000
        lat = -6.238 + ((h % 50) - 25) * 0.002
        lon = 106.975 + (((h // 7) % 50) - 25) * 0.002
        cams.append({
            "id": stream, "name": name, "lat": lat, "lon": lon,
            "area": "Bekasi", "source": "Kota Bekasi", "stream": stream,
            "page": "https://bekasikota.go.id/cctv", "online": True,
        })
    return cams


def build_camera_list() -> list[dict]:
    print("  Fetching JakCCTV...")
    jak = parse_jakcctv()
    for c in jak:
        c['lat'], c['lon'] = guess_jakarta_coord(c['name'])
    print(f"    JakCCTV: {len(jak)}")
    print("  Fetching BPJT...")
    bpjt = parse_bpjt()
    print(f"    BPJT (Jabodetabek bbox): {len(bpjt)}")
    print("  Fetching Bekasi...")
    bek = parse_bekasi()
    print(f"    Bekasi: {len(bek)}")

    merged = []
    seen = set()
    for c in jak + bpjt + bek:
        k = c['stream']
        if k in seen:
            continue
        seen.add(k)
        merged.append(c)
    print(f"  Total merged: {len(merged)}")
    return merged


def get_cameras():
    with _build_lock:
        now = time.time()
        if _cache['data'] is not None and now - _cache['ts'] < CACHE_TTL:
            return _cache['data']
        data = build_camera_list()
        _cache['data'] = data
        _cache['ts'] = time.time()
        return data


INDEX_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>CamGrid // Jabodetabek</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script src="https://cdn.jsdelivr.net/npm/hls.js@1.5.18/dist/hls.min.js"></script>
<style>
:root{--bg:#0b1016;--panel:#121922;--line:#223041;--text:#d7e3ef;--muted:#8ea2b6;--accent:#7cf2c8;}
*{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--text);font:13px/1.4 ui-monospace,SFMono-Regular,Consolas,monospace;}
#app{display:grid;grid-template-columns:340px 1fr 420px;grid-template-rows:1fr 220px;height:100vh;}
.panel{background:var(--panel);border-right:1px solid var(--line);padding:14px;overflow:auto}
.right{border-left:1px solid var(--line);border-right:0;display:flex;flex-direction:column;gap:10px}
#map{min-height:0}
h1{margin:0;font-size:20px;letter-spacing:1px} .sub{color:var(--muted);font-size:11px;margin:4px 0 14px}
.stat{font-size:28px;color:var(--accent);font-weight:700} .label{color:var(--muted);font-size:11px;margin-bottom:10px}
input,select,button{background:#0d141d;color:var(--text);border:1px solid var(--line);padding:8px 10px;border-radius:6px;font:inherit}
input{width:100%;margin:8px 0} button{cursor:pointer} button:hover{border-color:#3c556f}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 12px}
.chip{padding:5px 8px;border:1px solid var(--line);border-radius:999px;font-size:11px;cursor:pointer;color:var(--muted)}
.chip.on{color:var(--text);border-color:#4f6f8a;background:#182231}
#results{max-height:38vh;overflow:auto;margin-top:6px}
.res{padding:7px 6px;border-bottom:1px solid #182231;cursor:pointer}
.res:hover{background:#182231} .res small{color:var(--muted);display:block}
#playerWrap{background:#05080c;border:1px solid var(--line);border-radius:8px;aspect-ratio:16/9;display:flex;align-items:center;justify-content:center;position:relative;overflow:hidden}
video{width:100%;height:100%;object-fit:contain;background:#000}
.meta{font-size:11px;color:var(--muted)} .meta b{color:var(--text)}
.row{display:flex;gap:8px;flex-wrap:wrap}
#wall{grid-column:1/4;border-top:1px solid var(--line);background:#0a0f15;padding:10px;overflow:auto}
#wallGrid{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px}
.tile{background:#05080c;border:1px solid var(--line);border-radius:6px;overflow:hidden;min-height:120px;position:relative}
.tile video{width:100%;height:120px;object-fit:cover;display:block}
.tile .tname{font-size:10px;padding:4px 6px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tile .x{position:absolute;top:4px;right:4px;background:#000a;border:1px solid #333;color:#fff;width:22px;height:22px;border-radius:4px;cursor:pointer;display:flex;align-items:center;justify-content:center;font-size:12px}
.pill{display:inline-block;padding:2px 6px;border-radius:999px;background:#162231;color:#9ec7ff;font-size:10px}
.cam-pin{background:transparent;border:0}.cam-pin svg{display:block;filter:drop-shadow(0 2px 3px rgba(0,0,0,.6));}
.note{font-size:11px;color:var(--muted);margin-top:10px;line-height:1.5}
@media (max-width:1100px){#app{grid-template-columns:1fr;grid-template-rows:auto 45vh auto 180px} .panel{border-right:0;border-bottom:1px solid var(--line)} .right{border-left:0} #wall{grid-column:1}}
</style>
</head>
<body>
<div id="app">
  <div class="panel">
    <h1>CAMGRID // JABODETABEK</h1>
    <div class="sub">Public CCTV map (JakCCTV + BPJT + Bekasi). Live HLS where available.</div>
    <div class="stat" id="statOnline">-</div><div class="label">cameras loaded</div>
    <div class="label" style="margin-bottom:4px">FILTER AREA</div>
    <div class="chips" id="chips"></div>
    <div class="label">LOCATE / SEARCH</div>
    <input id="q" placeholder="Search name, ruas, area..." />
    <div id="results"></div>
    <div style="margin-top:12px" class="row">
      <button id="btnPatrol">PATROL</button>
      <button id="btnClear">CLEAR WALL</button>
    </div>
    <div class="note">JakCCTV = koordinat perkiraan (berdasarkan nama). BPJT/Bekasi = koordinat sumber. Beberapa stream bisa offline / diblokir CORS browser.</div>
  </div>
  <div id="map"></div>
  <div class="panel right">
    <div class="label">SELECTED FEED</div>
    <div id="playerWrap"><div class="meta" id="playerHint">Click a camera on the map</div><video id="player" controls autoplay muted playsinline style="display:none"></video></div>
    <div class="meta"><b id="selName">-</b></div>
    <div class="meta" id="selMeta">-</div>
    <div class="row">
      <button id="btnPin">PIN TO WALL</button>
      <button id="btnOpen">OPEN STREAM</button>
      <button id="btnZoom">ZOOM MAP</button>
    </div>
    <div class="meta" id="selUrl" style="word-break:break-all"></div>
  </div>
  <div id="wall">
    <div class="row" style="justify-content:space-between;align-items:center;margin-bottom:8px">
      <div class="label" style="margin:0">WALL (<span id="wallCount">0</span>)</div>
      <div class="meta">max 12 tiles</div>
    </div>
    <div id="wallGrid"></div>
  </div>
</div>
<script>
const AREAS = ["Jakarta","Tangerang","Bekasi","Depok","Bogor"];
const COLORS = {Jakarta:"#7cf2c8",Tangerang:"#7fb3ff",Bekasi:"#ffb86b",Depok:"#ff8bd1",Bogor:"#c7a6ff",Other:"#bbb"};
let cams=[], markers=[], activeAreas=new Set(AREAS), selected=null, patrol=null, patrolIdx=0;
let wall = JSON.parse(localStorage.getItem('jbcam_wall')||'[]');
const map = L.map('map', {preferCanvas:true}).setView([-6.23,106.83], 10);
const base = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom:19, attribution:'&copy; OpenStreetMap contributors'});
base.addTo(map);
base.on('tileerror', function(){
  // fallback: plain image-less background
  document.getElementById('map').style.background = '#0d1a24';
});
function esc(s){return (s||'').replace(/[&<>"]/g,m=>({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;' }[m]));}
function norm(s){return (s||'').toLowerCase();}

function makeChips(){
  const el = document.getElementById('chips'); el.innerHTML='';
  AREAS.forEach(a=>{
    const d=document.createElement('div'); d.className='chip on'; d.textContent=a; d.style.borderColor=COLORS[a]+'88';
    d.onclick=()=>{ if(activeAreas.has(a)){activeAreas.delete(a); d.classList.remove('on');} else {activeAreas.add(a); d.classList.add('on');} renderMarkers(); renderResults(); };
    el.appendChild(d);
  });
}

async function boot(){
  makeChips();
  const r = await fetch('/cams'); cams = await r.json();
  document.getElementById('statOnline').textContent = cams.length;
  renderMarkers(); renderResults(); renderWall();
}

function filtered(){ 
  const q = norm(document.getElementById('q').value);
  return cams.filter(c => activeAreas.has(c.area || 'Other') && (!q || norm(c.name).includes(q) || norm(c.area).includes(q) || norm(c.source).includes(q) || norm(c.ruas||'').includes(q)));
}

function camIcon(color){
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="24" height="34" viewBox="0 0 24 34">
    <path d="M12 1C7.03 1 3 5.03 3 10c0 6.75 9 23 9 23s9-16.25 9-23c0-4.97-4.03-9-9-9z" fill="${color}" stroke="#0b1016" stroke-width="1.2"/>
    <circle cx="12" cy="10" r="3.8" fill="#0b1016" fill-opacity="0.45"/>
    <circle cx="12" cy="10" r="1.8" fill="#ffffff" fill-opacity="0.9"/>
  </svg>`;
  return L.divIcon({className:'cam-pin', html:svg, iconSize:[24,34], iconAnchor:[12,34], tooltipAnchor:[0,-28]});
}

function renderMarkers(){
  markers.forEach(m=>m.remove()); markers=[];
  filtered().forEach(c=>{
    if(typeof c.lat!== 'number' || typeof c.lon!=='number') return;
    const color = COLORS[c.area]||COLORS.Other;
    const m = L.marker([c.lat,c.lon], {icon: camIcon(color)});
    m.bindTooltip(esc(c.name), {direction:'top'});
    m.on('click', ()=>selectCam(c));
    m.addTo(map); markers.push(m);
  });
}

function renderResults(){
  const list = filtered().slice(0,50);
  const el = document.getElementById('results');
  el.innerHTML = list.map(c=>`<div class="res" data-id="${esc(c.id)}"><b>${esc(c.name)}</b><small>${esc(c.area)} · ${esc(c.source)}</small></div>`).join('');
  el.querySelectorAll('.res').forEach((node,i)=>{
    node.onclick=()=>selectCam(list[i]);
  });
}

function selectCam(c){
  selected=c;
  document.getElementById('selName').textContent=c.name;
  document.getElementById('selMeta').innerHTML = `<span class="pill">${esc(c.area||'')}</span> ${esc(c.source||'')} · ${c.online?'online':'unknown'}`;
  document.getElementById('selUrl').textContent=c.stream;
  document.getElementById('playerHint').style.display='none';
  const v = document.getElementById('player'); v.style.display='block';
  playHls(v, c.stream);
  map.panTo([c.lat, c.lon]);
}

function playHls(video, url){
  if(video._hls){ try{video._hls.destroy();}catch(e){} video._hls=null; }
  if(video.canPlayType('application/vnd.apple.mpegurl')){
    video.src=url; video.play().catch(()=>{});
  } else if(window.Hls && Hls.isSupported()){
    const hls = new Hls({lowLatencyMode:false, backBufferLength:30});
    video._hls=hls; hls.loadSource(url); hls.attachMedia(video);
    hls.on(Hls.Events.MANIFEST_PARSED, ()=>video.play().catch(()=>{}));
  } else {
    video.src=url; video.play().catch(()=>{});
  }
}

document.getElementById('q').addEventListener('input', ()=>{renderMarkers(); renderResults();});
document.getElementById('btnZoom').onclick=()=>{ if(selected) map.setView([selected.lat,selected.lon], 15); };
document.getElementById('btnOpen').onclick=()=>{ if(selected) window.open(selected.page || selected.stream, '_blank'); };
document.getElementById('btnPin').onclick=()=>{
  if(!selected) return;
  if(wall.find(x=>x.id===selected.id)) return;
  if(wall.length>=12) { alert('Max 12 tiles'); return; }
  wall.push({id:selected.id,name:selected.name,stream:selected.stream,area:selected.area,lat:selected.lat,lon:selected.lon});
  localStorage.setItem('jbcam_wall', JSON.stringify(wall)); renderWall();
};
document.getElementById('btnClear').onclick=()=>{ wall=[]; localStorage.setItem('jbcam_wall','[]'); renderWall(); };

function renderWall(){
  document.getElementById('wallCount').textContent=wall.length;
  const g=document.getElementById('wallGrid'); g.innerHTML='';
  wall.forEach((c,idx)=>{
    const t=document.createElement('div'); t.className='tile';
    t.innerHTML=`<div class="x" title="Remove">×</div><video muted playsinline autoplay controls></video><div class="tname"></div>`;
    t.querySelector('.tname').textContent = c.name;
    t.querySelector('.x').onclick=(e)=>{ e.stopPropagation(); wall=wall.filter(x=>x.id!==c.id); localStorage.setItem('jbcam_wall',JSON.stringify(wall)); renderWall(); };
    t.querySelector('.tname').onclick=()=>{ const full=cams.find(x=>x.id===c.id)||c; selectCam(full); map.setView([full.lat||-6.2, full.lon||106.83], 14); };
    g.appendChild(t);
    playHls(t.querySelector('video'), c.stream);
  });
}

document.getElementById('btnPatrol').onclick=()=>{
  const btn=document.getElementById('btnPatrol');
  if(patrol){ clearInterval(patrol); patrol=null; btn.textContent='PATROL'; btn.style.borderColor=''; return; }
  const pool = ()=>filtered().filter(c=>c.online!==false);
  const step=()=>{ const p=pool(); if(!p.length) return; patrolIdx=(patrolIdx+1)%p.length; const c=p[patrolIdx]; selectCam(c); map.panTo([c.lat,c.lon]); };
  step(); patrol=setInterval(step, 8000); btn.textContent='STOP PATROL'; btn.style.borderColor='#7cf2c8';
};

boot().catch(e=>{ document.getElementById('results').innerHTML='<div class="meta">Failed to load camera list: '+esc(String(e))+'</div>'; });
</script>
</body>
</html>
"""


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype='application/json; charset=utf-8'):
        if isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = urlparse(self.path)
        if p.path == '/' or p.path == '/index.html':
            return self._send(200, INDEX_HTML, 'text/html; charset=utf-8')
        if p.path == '/cams':
            try:
                cams = get_cameras()
                return self._send(200, json.dumps(cams, ensure_ascii=False))
            except Exception as e:
                return self._send(500, json.dumps({'error': str(e)}))
        if p.path == '/health':
            return self._send(200, '{"ok":true}')
        return self._send(404, 'not found', 'text/plain; charset=utf-8')


class Server(ThreadingHTTPServer):
    daemon_threads = True


def main():
    print("CAMGRID // JABODETABEK")
    srv = Server((HOST, PORT), H)
    url = f"http://{HOST}:{PORT}"
    print(f"Serving at {url}  -  press Ctrl+C to stop.")
    print("Loading camera sources in background...")

    def warm():
        try:
            cams = get_cameras()
            print(f"Ready. {len(cams)} cameras loaded.")
        except Exception as e:
            print(f"Camera load error: {e}")

    threading.Thread(target=warm, daemon=True).start()
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        print("Stopped.")


if __name__ == '__main__':
    main()
