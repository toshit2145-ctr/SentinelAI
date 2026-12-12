import os, time, json, threading, queue
from collections import deque
from datetime import datetime
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import cv2, torch
from ultralytics import YOLO
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
import pygame

MODEL = "best_ppe4.pt"
HOST, PORT = "127.0.0.1", 8000      # dusre devices ke liye HOST = "0.0.0.0"
CLASS_CONF = {"helmet": 0.30, "vest": 0.50, "no-helmet": 0.25, "no-vest": 0.35}
VIOL = ["no-helmet", "no-vest"]
WINDOW, MIN_HITS, COOLDOWN_FRAMES = 20, 5, 120

os.makedirs("uploads", exist_ok=True)
model = YOLO(MODEL)
S = {"running": False, "stop": False, "status": "Ready", "jpg": None,
     "counts": {v: 0 for v in VIOL}, "log": []}
voice_q = queue.Queue(maxsize=2)


def voice():
    try:
        pygame.mixer.init()
    except Exception as e:
        print("voice off:", e)
        return
    while True:
        p = f"audio/{voice_q.get()}.mp3"
        if os.path.exists(p):
            pygame.mixer.music.load(p)
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy():
                time.sleep(0.1)


threading.Thread(target=voice, daemon=True).start()


def detect(frame):
    r = model.predict(frame, device=0, imgsz=640, conf=0.2, agnostic_nms=True, verbose=False)[0]
    if len(r.boxes) > 0:
        keep = [float(cf) >= CLASS_CONF.get(model.names[int(c)], 0.5)
                for c, cf in zip(r.boxes.cls, r.boxes.conf)]
        r.boxes = r.boxes[torch.tensor(keep, dtype=torch.bool)]
    found = {model.names[int(c)] for c in r.boxes.cls if model.names[int(c)] in VIOL} if len(r.boxes) > 0 else set()
    return r.plot(), found


def enc(img):
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 75])[1].tobytes()


def alert(v, source):
    S["counts"][v] += 1
    S["log"] = (S["log"] + [{"time": datetime.now().strftime("%H:%M:%S"), "type": v, "source": source}])[-50:]
    try:
        voice_q.put_nowait(v)
    except queue.Full:
        pass


def run(src, name):
    S.update(stop=False, status=f"Analyzing: {name}", counts={v: 0 for v in VIOL}, log=[])
    try:
        if isinstance(src, str) and src.lower().endswith((".jpg", ".jpeg", ".png", ".bmp")):
            img, found = detect(cv2.imread(src))
            S["jpg"] = enc(img)
            for v in found:
                alert(v, name)
            S["status"] = "Image done"
            return
        cap = cv2.VideoCapture(src)
        hist = {v: deque(maxlen=WINDOW) for v in VIOL}
        last = {v: -10**9 for v in VIOL}
        n = 0
        while not S["stop"]:
            ok, f = cap.read()
            if not ok:
                break
            n += 1
            img, found = detect(f)
            for v in VIOL:
                hist[v].append(1 if v in found else 0)
                if sum(hist[v]) >= MIN_HITS and v in found and n - last[v] > COOLDOWN_FRAMES:
                    last[v] = n
                    alert(v, name)
            S["jpg"] = enc(img)
        cap.release()
        S["status"] = "Stopped" if S["stop"] else "Finished"
    except Exception as e:
        S["status"] = f"Error: {e}"
    finally:
        S["running"] = False


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SentinelAI</title>
<style>
:root{--bg:#000000;--panel:#0D0D0D;--panel2:#171717;--line:#2A2A2A;--text:#EDEDED;--muted:#9A9A9A;
--hivis:#F2B705;--orange:#FF6B2C;--blue:#3B9EFF;--green:#3DDC84;--red:#FF4D4D}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);
font:15px/1.5 Bahnschrift,"Segoe UI Variable Text","Segoe UI",Arial,sans-serif}
.tape{height:6px;background:repeating-linear-gradient(-45deg,var(--hivis) 0 14px,#000000 14px 28px)}
.top{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap;
padding:14px 28px;border-bottom:1px solid var(--line)}
.brand{display:flex;align-items:center;gap:12px}
.brand svg{width:34px;height:34px}
.brand h1{margin:0;font-size:25px;font-weight:600;font-variation-settings:"wdth" 80}
.brand p{margin:0;color:var(--muted);font-size:13px}
.pill{display:inline-flex;align-items:center;gap:9px;border:1px solid var(--line);background:var(--panel);
padding:6px 14px;border-radius:999px;font-size:14px;max-width:60vw;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.pill i{flex:none;width:9px;height:9px;border-radius:50%;background:var(--green)}
.pill.live i{background:var(--red);animation:blink 1.2s steps(2) infinite}
.pill.work i{background:var(--hivis)}
.pill.err i{background:var(--red)}
@keyframes blink{50%{opacity:.2}}
.shell{max-width:1240px;margin:0 auto;padding:22px 28px 30px;display:grid;
grid-template-columns:minmax(0,1.7fr) minmax(300px,1fr);gap:22px}
.stage{position:relative;aspect-ratio:16/9;background:#000000;border:1px solid var(--line);
border-radius:6px;overflow:hidden;transition:box-shadow .3s}
.stage.flash{box-shadow:inset 0 0 0 4px var(--orange)}
.stage img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}
.empty{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;
gap:6px;color:var(--muted);text-align:center;padding:24px}
.empty b{color:var(--text);font-size:21px;font-weight:600}
.hud{position:absolute;top:12px;left:12px;right:12px;display:flex;justify-content:space-between;
align-items:flex-start;gap:10px;pointer-events:none}
.hud .badge{background:rgba(0,0,0,.75);border:1px solid var(--line);border-radius:4px;padding:4px 10px;font-size:13px}
.hud button{pointer-events:auto}
.alertbar{position:absolute;left:0;right:0;bottom:0;padding:14px 20px;background:rgba(217,72,15,.95);
color:#fff;transform:translateY(101%);transition:transform .2s}
.alertbar.show{transform:none}
.alertbar b{display:block;font-size:30px;line-height:1.25}
.alertbar span{font-size:14px;opacity:.92}
.card{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:16px 18px;margin-bottom:16px}
.card h2{margin:0 0 10px;font-size:17px;font-weight:600}
.tabs{display:flex;border-bottom:1px solid var(--line);margin:-4px -4px 14px}
.tab{font:inherit;background:none;border:0;color:var(--muted);padding:10px 18px;cursor:pointer;border-bottom:3px solid transparent}
.tab[aria-selected=true]{color:var(--text);border-bottom-color:var(--hivis)}
.drop{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;text-align:center;
border:2px dashed #3A3A3A;border-radius:6px;padding:22px;cursor:pointer;background:var(--panel2);margin-bottom:12px}
.drop.over{border-color:var(--hivis)}
.drop b{font-size:17px;font-weight:600}
.drop span{color:var(--muted);font-size:14px;word-break:break-all}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
input[type=text]{flex:1;min-width:180px;font:inherit;padding:9px 12px;border-radius:4px;border:1px solid #3A3A3A;
background:var(--panel2);color:var(--text)}
.btn{font:inherit;font-weight:600;padding:9px 18px;border-radius:4px;border:0;background:var(--hivis);color:#161B20;cursor:pointer}
.btn:disabled{opacity:.45;cursor:not-allowed}
.btn.stop{background:var(--red);color:#fff;padding:5px 14px}
.chip{font:inherit;font-size:13px;padding:5px 12px;border-radius:999px;border:1px solid #3A3A3A;background:none;color:var(--text);cursor:pointer}
.chip:hover{border-color:var(--hivis)}
.tab:focus-visible,.btn:focus-visible,.chip:focus-visible,input:focus-visible,.drop:focus-within{outline:3px solid var(--hivis);outline-offset:2px}
.hint{color:var(--muted);font-size:13px;margin:10px 0 0}
.big{font-size:54px;line-height:1.05;font-weight:600;font-variation-settings:"wdth" 72;font-variant-numeric:tabular-nums}
.sub{color:var(--muted);font-size:14px;margin-top:4px}
.tiles{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.tile{background:var(--panel2);border-left:6px solid var(--line);padding:12px 14px;border-radius:4px}
.tile b{display:block;font-size:38px;line-height:1.1;font-weight:600;font-variation-settings:"wdth" 75;font-variant-numeric:tabular-nums}
.tile span{color:var(--muted);font-size:14px}
.share{display:flex;height:8px;border-radius:4px;overflow:hidden;background:var(--line);margin-top:12px}
.share i{display:block;height:100%;transition:width .3s}
ul.tl{list-style:none;margin:0;padding:0;max-height:300px;overflow:auto}
ul.tl li{display:grid;grid-template-columns:12px 1fr;gap:10px;padding:8px 0;border-bottom:1px solid var(--line)}
ul.tl li:last-child{border-bottom:0}
.dot{width:10px;height:10px;border-radius:50%;margin-top:6px}
.tl small{display:block;color:var(--muted);font-size:13px;word-break:break-all}
dl{margin:0;display:grid;grid-template-columns:auto 1fr;gap:6px 14px;font-size:14px}
dt{color:var(--muted)}dd{margin:0}
footer{max-width:1240px;margin:0 auto;padding:0 28px 28px;color:var(--muted);font-size:13px;
display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}
#toast{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);background:#2A1717;border:1px solid var(--red);
color:#fff;padding:10px 18px;border-radius:6px;display:none;z-index:9}
@media(max-width:900px){.shell{grid-template-columns:1fr;padding:16px}.top{padding:12px 16px}.big{font-size:44px}}
@media(prefers-reduced-motion:reduce){.pill.live i{animation:none}.alertbar,.stage,.share i{transition:none}}
</style></head><body>
<div class="tape"></div>
<div class="top">
  <div class="brand">
    <svg viewBox="0 0 32 32" aria-hidden="true"><path d="M16 2l11 4v9c0 7-4.5 12-11 15C9.5 27 5 22 5 15V6z" fill="none" stroke="#F2B705" stroke-width="2.2" stroke-linejoin="round"/><circle cx="16" cy="15" r="4" fill="#F2B705"/></svg>
    <div><h1>SentinelAI</h1><p>Helmet and vest compliance monitor</p></div>
  </div>
  <div class="pill" id="pill"><i></i><span id="st">Ready</span></div>
</div>

<div class="shell">
<section>
  <div class="stage" id="stage">
    <div class="empty" id="empty"><b>No feed yet</b><span>Upload a clip or start the live camera to begin.</span></div>
    <img src="/stream" alt="Detection feed">
    <div class="hud">
      <span class="badge" id="badge">Standby</span>
      <button class="btn stop" id="stop" style="display:none" onclick="post('/stop')">Stop</button>
    </div>
    <div class="alertbar" id="bar" role="alert" aria-live="assertive"><b id="barT"></b><span id="barS"></span></div>
  </div>

  <div class="card" style="margin-top:16px">
    <div class="tabs" role="tablist">
      <button class="tab" role="tab" id="t0" aria-selected="true" onclick="tab(0)">Upload video or image</button>
      <button class="tab" role="tab" id="t1" aria-selected="false" onclick="tab(1)">Live camera</button>
    </div>
    <div id="p0">
      <label class="drop" id="drop" for="f"><b>Drop a video or image here</b><span id="fname">or click to choose a file</span></label>
      <input type="file" id="f" hidden accept="video/*,image/*">
      <button class="btn" id="go" onclick="up()">Analyze</button>
    </div>
    <div id="p1" style="display:none">
      <div class="row">
        <input type="text" id="src" value="0" aria-label="Camera source">
        <button class="btn" id="start" onclick="live()">Start live</button>
      </div>
      <div class="row" style="margin-top:10px">
        <button class="chip" onclick="E('src').value='0'">Webcam</button>
        <button class="chip" onclick="E('src').value='rtsp://';E('src').focus()">IP camera</button>
      </div>
      <p class="hint">Use 0 for the laptop webcam, or paste the camera's rtsp:// link.</p>
    </div>
  </div>
</section>

<aside>
  <div class="card">
    <h2>Since the last alert</h2>
    <div class="big" id="since">--</div>
    <div class="sub" id="lastT">No alerts in this session.</div>
  </div>
  <div class="card">
    <h2>This session</h2>
    <div class="tiles">
      <div class="tile" style="border-left-color:var(--orange)"><b id="c1">0</b><span>No helmet</span></div>
      <div class="tile" style="border-left-color:var(--blue)"><b id="c2">0</b><span>No vest</span></div>
    </div>
    <div class="share" aria-hidden="true"><i id="sh1" style="background:var(--orange);width:0"></i><i id="sh2" style="background:var(--blue);width:0"></i></div>
  </div>
  <div class="card">
    <h2>Alert timeline</h2>
    <ul class="tl" id="log"><li><span></span><span class="sub">No alerts yet. Violations appear here as they are detected.</span></li></ul>
  </div>
  <div class="card">
    <h2>System</h2>
    <dl>
      <dt>Detector</dt><dd>YOLOv8 PPE model, 4 classes</dd>
      <dt>Classes</dt><dd>helmet, no-helmet, vest, no-vest</dd>
      <dt>Alert rule</dt><dd>5 of the last 20 frames</dd>
      <dt>Voice</dt><dd>Hindi, played on this machine</dd>
    </dl>
  </div>
</aside>
</div>

<footer>
  <span>Designed and built by Toshit</span>
  <span>Detection runs on this machine. No video leaves it.</span>
</footer>
<div id="toast"></div>

<script>
var E=function(id){return document.getElementById(id)};
var esc=function(s){return String(s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})};
var LAB={'no-helmet':'No helmet','no-vest':'No vest'};
var COL={'no-helmet':'#FF6B2C','no-vest':'#3B9EFF'};
var picked=null,seen=0,lastAt=null,lastType='',tBar,tFlash,tToast;

function toast(m){var t=E('toast');t.textContent=m;t.style.display='block';clearTimeout(tToast);tToast=setTimeout(function(){t.style.display='none'},4000)}
async function post(u,b){
  try{var r=await fetch(u,{method:'POST',body:b});var t=await r.text();
    if(!r.ok){toast(t);return false}return true}
  catch(e){toast('Server se connection nahi hua');return false}
}
function tab(n){
  E('p0').style.display=n==0?'block':'none';E('p1').style.display=n==1?'block':'none';
  E('t0').setAttribute('aria-selected',n==0);E('t1').setAttribute('aria-selected',n==1);
}
function pick(f){if(!f)return;picked=f;E('fname').textContent=f.name+' ('+(f.size/1048576).toFixed(1)+' MB)'}
E('f').onchange=function(){pick(E('f').files[0])};
var d=E('drop');
d.ondragover=function(e){e.preventDefault();d.classList.add('over')};
d.ondragleave=function(){d.classList.remove('over')};
d.ondrop=function(e){e.preventDefault();d.classList.remove('over');pick(e.dataTransfer.files[0])};
async function up(){
  if(!picked){toast('Pehle file chuno');return}
  var b=E('go');b.textContent='Uploading...';b.disabled=true;
  await post('/upload?name='+encodeURIComponent(picked.name),picked);
  b.textContent='Analyze';b.disabled=false;
}
function live(){post('/live?src='+encodeURIComponent(E('src').value))}

function showAlert(type){
  E('barT').textContent=type=='no-helmet'?'हेलमेट पहनें!':'सेफ्टी वेस्ट पहनें!';
  E('barS').textContent=(LAB[type]||type)+' detected';
  E('bar').classList.add('show');E('stage').classList.add('flash');
  clearTimeout(tBar);tBar=setTimeout(function(){E('bar').classList.remove('show')},4000);
  clearTimeout(tFlash);tFlash=setTimeout(function(){E('stage').classList.remove('flash')},1200);
}
function p2(n){return n<10?'0'+n:''+n}
function fmt(s){var h=Math.floor(s/3600),m=Math.floor(s%3600/60),x=s%60;
  return h>0?h+'h '+p2(m)+'m '+p2(x)+'s':(m>0?m+'m '+p2(x)+'s':x+'s')}
setInterval(function(){
  if(lastAt===null){E('since').textContent='--';return}
  E('since').textContent=fmt(Math.floor((Date.now()-lastAt)/1000));
},1000);

async function poll(){
  var s;
  try{s=await(await fetch('/state')).json()}
  catch(e){E('st').textContent='Server offline';E('pill').className='pill err';return}
  var live=s.running&&s.status.indexOf('Live camera')>-1;
  E('st').textContent=s.status;
  E('pill').className='pill'+(live?' live':(s.running?' work':(s.status.indexOf('Error')==0?' err':'')));
  E('badge').textContent=live?'Live':(s.running?'Analyzing':(s.status=='Ready'?'Standby':s.status));
  E('empty').style.display=s.status=='Ready'?'flex':'none';
  E('stop').style.display=s.running?'block':'none';
  E('go').disabled=s.running;E('start').disabled=s.running;

  var c1=s.counts['no-helmet'],c2=s.counts['no-vest'],tot=c1+c2;
  E('c1').textContent=c1;E('c2').textContent=c2;
  E('sh1').style.width=tot?(c1/tot*100)+'%':'0';E('sh2').style.width=tot?(c2/tot*100)+'%':'0';
  if(tot>seen&&s.log.length){
    var l=s.log[s.log.length-1];showAlert(l.type);lastAt=Date.now();lastType=l.type;
    E('lastT').textContent='Last alert: '+(LAB[l.type]||l.type);
  }
  if(tot<seen){lastAt=null;lastType='';E('lastT').textContent='No alerts in this session.'}
  seen=tot;
  if(s.log.length){
    E('log').innerHTML=s.log.slice(-8).reverse().map(function(l){
      return '<li><i class="dot" style="background:'+(COL[l.type]||'#888')+'"></i><span>'+esc(LAB[l.type]||l.type)+
      '<small>'+esc(l.time)+' from '+esc(l.source)+'</small></span></li>'}).join('');
  }
}
setInterval(poll,1000);poll();
</script>
</body></html>"""


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ct="text/html; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = urlparse(self.path).path
        if p == "/":
            self._send(200, PAGE.encode("utf-8"))
        elif p == "/state":
            d = {k: S[k] for k in ("running", "status", "counts", "log")}
            self._send(200, json.dumps(d).encode(), "application/json")
        elif p == "/stream":
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.end_headers()
            last = None
            try:
                while True:
                    j = S["jpg"]
                    if j is not None and j is not last:
                        last = j
                        self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                         + str(len(j)).encode() + b"\r\n\r\n" + j + b"\r\n")
                    time.sleep(0.03)
            except Exception:
                pass
        else:
            self.send_error(404)

    def do_POST(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/stop":
            S["stop"] = True
            return self._send(200, b"ok")
        if S["running"]:
            return self._send(409, "Pehle Stop karo".encode())
        if u.path == "/upload":
            name = os.path.basename(q.get("name", ["file"])[0])
            path = os.path.join("uploads", name)
            left = int(self.headers.get("Content-Length", 0))
            with open(path, "wb") as f:
                while left > 0:
                    chunk = self.rfile.read(min(1 << 20, left))
                    if not chunk:
                        break
                    f.write(chunk)
                    left -= len(chunk)
            S["running"] = True
            threading.Thread(target=run, args=(path, name), daemon=True).start()
        elif u.path == "/live":
            s = q.get("src", ["0"])[0].strip()
            if s.isdigit():
                src = int(s)
            elif s.lower().startswith(("rtsp://", "http://", "https://")):
                src = s
            else:
                return self._send(400, "Sirf 0 ya rtsp:// / http:// link allowed hai".encode())
            S["running"] = True
            threading.Thread(target=run, args=(src, "Live camera"), daemon=True).start()
        self._send(200, b"ok")

    def log_message(self, *a):
        pass


print(f"SentinelAI web app: http://localhost:{PORT}  (band karne ke liye Ctrl+C)")
ThreadingHTTPServer((HOST, PORT), H).serve_forever()