import os
import sqlite3
import html
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

DB = "violations.db"
SNAP_DIR = "snapshots"
PORT = 8501
AUTHOR = "Toshit Saraju Hole"      # apna naam yahan badal sakta hai
SITE = "Demo site"                 # jahan camera laga hai uska naam

LABELS = {"no-helmet": "No helmet", "no-vest": "No vest"}
COLORS = {"no-helmet": "#D9480F", "no-vest": "#1C6EA4"}


def query(sql, args=()):
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        return con.execute(sql, args).fetchall()
    finally:
        con.close()


def label(t):
    return LABELS.get(t, str(t).replace("-", " ").capitalize())


def tag(t):
    return f"<span class='tag t-{html.escape(str(t))}'>{html.escape(label(t))}</span>"


def stacked(labels, series, show_every=1, h=150):
    n = len(labels)
    W = 600
    pad_t = 10
    totals = [sum(s[2][i] for s in series) for i in range(n)]
    mx = max(totals + [1])
    bw = W / n
    out = [f"<svg viewBox='0 0 {W} {h + 24}' class='chart' role='img'>"]
    for i in range(n):
        x = i * bw + bw * 0.14
        w = bw * 0.72
        y = h
        for name, color, vals in series:
            v = vals[i]
            if v:
                bh = v / mx * (h - pad_t)
                y -= bh
                out.append(
                    f"<rect x='{x:.1f}' y='{y:.1f}' width='{w:.1f}' height='{bh:.1f}' fill='{color}'>"
                    f"<title>{html.escape(str(labels[i]))}: {html.escape(label(name))} {v}</title></rect>"
                )
        if totals[i]:
            out.append(f"<text x='{x + w / 2:.1f}' y='{y - 3:.1f}' text-anchor='middle'>{totals[i]}</text>")
        if i % show_every == 0:
            out.append(f"<text x='{x + w / 2:.1f}' y='{h + 16}' text-anchor='middle'>{html.escape(str(labels[i]))}</text>")
    out.append(f"<line x1='0' x2='{W}' y1='{h}' y2='{h}' stroke='#9AA0A6'/>")
    out.append("</svg>")
    return "".join(out)


def legend():
    return "<div class='legend'>" + "".join(
        f"<span><i class='sw' style='background:{c}'></i>{label(t)}</span>" for t, c in COLORS.items()
    ) + "</div>"


TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
%%REFRESH%%
<title>SentinelAI - Site safety board</title>
<style>
:root{--concrete:#E3E5E1;--paper:#F4F5F2;--asphalt:#1E2227;--ink:#1E2227;--muted:#69707A;
--line:#C9CDC8;--orange:#D9480F;--blue:#1C6EA4;--hivis:#F2B705}
*{box-sizing:border-box}
body{margin:0;background:var(--concrete);color:var(--ink);
font:15px/1.5 Bahnschrift,"Segoe UI Variable Text","Segoe UI",Arial,sans-serif}
.tape{height:14px;background:repeating-linear-gradient(-45deg,var(--hivis) 0 16px,var(--asphalt) 16px 32px)}
.wrap{max-width:1180px;margin:0 auto;padding:0 28px 40px}
header{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;padding:26px 0 18px}
h1{margin:0;font-size:36px;font-weight:600;font-variation-settings:"wdth" 80}
header p{margin:2px 0 0;color:var(--muted)}
nav{display:flex;gap:8px;flex-wrap:wrap}
nav a,nav button{font:inherit;font-size:14px;color:var(--ink);background:var(--paper);
border:1.5px solid var(--ink);border-radius:3px;padding:6px 14px;text-decoration:none;cursor:pointer}
nav a.on{background:var(--ink);color:var(--paper)}
nav a:focus-visible,nav button:focus-visible{outline:3px solid var(--hivis);outline-offset:2px}
.hero{display:grid;grid-template-columns:1.25fr 1fr;background:var(--asphalt);color:#F4F5F2;border-radius:4px;overflow:hidden}
.hero .left{padding:30px 34px}
.hero h2{margin:0 0 6px;font-size:18px;font-weight:400;color:#B9BEC4}
.clock{font-size:76px;line-height:1.05;font-weight:600;font-variation-settings:"wdth" 70;
font-variant-numeric:tabular-nums;white-space:nowrap}
.clock small{font-size:26px;font-weight:400;color:#B9BEC4;margin:0 14px 0 4px}
.status{margin-top:14px;display:flex;align-items:center;gap:10px}
.dot{width:10px;height:10px;border-radius:50%;background:#4CAF50}
.fresh .dot{background:#FF7A33;animation:pulse 1.4s ease-in-out infinite}
@keyframes pulse{50%{opacity:.25}}
@media(prefers-reduced-motion:reduce){.fresh .dot{animation:none}}
.last{margin-top:22px;padding-top:16px;border-top:1px solid #3A4048;color:#DADDE0;max-width:54ch}
.last .tag{margin-right:8px}
.hero .right{background:#14171B;position:relative;min-height:250px}
.hero figure{margin:0;height:100%}
.hero img{width:100%;height:100%;object-fit:cover;display:block}
.hero figcaption{position:absolute;left:0;right:0;bottom:0;padding:10px 14px;background:rgba(20,23,27,.82);font-size:13px;color:#DADDE0}
.noimg{display:flex;align-items:center;justify-content:center;height:100%;color:#8A9099;padding:20px;text-align:center}
.strip{display:grid;grid-template-columns:repeat(4,1fr);gap:0;margin:22px 0;background:var(--paper);border:1.5px solid var(--ink);border-radius:3px}
.stat{padding:16px 20px;border-left:6px solid var(--line)}
.stat b{display:block;font-size:44px;line-height:1.1;font-weight:600;font-variation-settings:"wdth" 75;font-variant-numeric:tabular-nums}
.stat span{color:var(--muted);font-size:14px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:20px}
.panel{background:var(--paper);border:1.5px solid var(--ink);border-radius:3px;padding:18px 20px;margin-bottom:20px}
.panel h3{margin:0;font-size:19px;font-weight:600}
.panel .sub{color:var(--muted);font-size:13px;margin:0 0 12px}
.chart{width:100%;height:auto;display:block}
.chart text{font-size:11px;fill:#69707A}
.legend{display:flex;gap:18px;font-size:13px;margin-top:8px}
.sw{display:inline-block;width:12px;height:12px;margin-right:6px;border-radius:2px;vertical-align:-1px}
table{width:100%;border-collapse:collapse;font-size:14px}
th{font-weight:600;text-align:left;color:var(--muted);font-size:13px;padding:6px 10px;border-bottom:1.5px solid var(--ink)}
td{padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:middle}
td.thumb img{width:88px;height:54px;object-fit:cover;border-radius:2px;display:block}
.tag{display:inline-block;padding:2px 10px;border-radius:2px;font-size:13px;font-weight:600;color:#fff}
.t-no-helmet{background:var(--orange)}.t-no-vest{background:var(--blue)}
.pending{color:var(--muted);font-style:italic}
footer{display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;color:var(--muted);font-size:13px}
@media(max-width:860px){.hero,.two{grid-template-columns:1fr}.strip{grid-template-columns:1fr 1fr}.clock{font-size:50px}}
@media print{body{background:#fff}.hero{background:#fff;color:#000;border:1.5px solid #000}
.hero h2,.clock small,.last,.status{color:#222}.hero .right{display:none}.hero{grid-template-columns:1fr}
nav,.noprint{display:none}.tape{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
</style></head><body>
<div class="tape"></div>
<div class="wrap">
<header>
  <div><h1>SentinelAI</h1><p>Site safety board &middot; %%SITE%% &middot; updated %%NOW%%</p></div>
  <nav class="noprint">%%NAV%%</nav>
</header>

<section class="hero" id="hero" data-ts="%%TS%%">
  <div class="left">
    <h2>%%HEROLABEL%%</h2>
    <div class="clock" id="clock">%%CLOCKFALLBACK%%</div>
    <div class="status"><i class="dot"></i><span id="status">%%STATUSFALLBACK%%</span></div>
    <div class="last">%%LAST%%</div>
  </div>
  <div class="right">%%HEROIMG%%</div>
</section>

<section class="strip">
  <div class="stat" style="border-left-color:var(--ink)"><b>%%N_TOTAL%%</b><span>Violations logged</span></div>
  <div class="stat" style="border-left-color:var(--orange)"><b>%%N_HELMET%%</b><span>No helmet</span></div>
  <div class="stat" style="border-left-color:var(--blue)"><b>%%N_VEST%%</b><span>No vest</span></div>
  <div class="stat" style="border-left-color:var(--hivis)"><b>%%N_TODAY%%</b><span>Today</span></div>
</section>

<div class="two">
  <section class="panel"><h3>When it happens</h3><p class="sub">Violations by hour of day</p>%%HOURCHART%%%%LEGEND%%</section>
  <section class="panel"><h3>Day by day</h3><p class="sub">Last 14 days with activity</p>%%DAYCHART%%%%LEGEND%%</section>
</div>

<section class="panel">
  <h3>Incident log</h3><p class="sub">Latest 15, with what the vision model saw</p>
  <table><tr><th></th><th>Time</th><th>Violation</th><th>Confidence</th><th>Scene description</th></tr>%%ROWS%%</table>
</section>

<footer>
  <span>Designed and built by %%AUTHOR%%</span>
  <span>YOLOv8 detection &middot; local vision model &middot; Hindi voice alerts &middot; runs fully offline</span>
</footer>
</div>
<script>
(function(){
  var hero=document.getElementById('hero');var ts=parseFloat(hero.getAttribute('data-ts'));
  if(!ts){return;}
  var clock=document.getElementById('clock');var status=document.getElementById('status');
  function p(n){return n<10?'0'+n:''+n;}
  function tick(){
    var s=Math.max(0,Math.floor(Date.now()/1000-ts));
    var d=Math.floor(s/86400),h=Math.floor(s%86400/3600),m=Math.floor(s%3600/60),x=s%60;
    var out='';
    if(d>0){out+=d+'<small>d</small>';}
    out+=p(h)+'<small>h</small>'+p(m)+'<small>m</small>'+p(x)+'<small>s</small>';
    clock.innerHTML=out;
    if(s<120){hero.classList.add('fresh');status.textContent='Violation just logged';}
    else{hero.classList.remove('fresh');status.textContent='Area clear since the last alert';}
  }
  tick();setInterval(tick,1000);
})();
</script>
</body></html>"""


def page(sel, auto):
    types = [r[0] for r in query("SELECT DISTINCT type FROM violations ORDER BY type")]
    where, args = ("WHERE type=?", (sel,)) if sel in types else ("", ())

    n_total = query("SELECT COUNT(*) FROM violations")[0][0]
    n_helmet = query("SELECT COUNT(*) FROM violations WHERE type='no-helmet'")[0][0]
    n_vest = query("SELECT COUNT(*) FROM violations WHERE type='no-vest'")[0][0]
    n_today = query("SELECT COUNT(*) FROM violations WHERE date(time)=date('now','localtime')")[0][0]

    # ---- hero ----
    last = query(f"SELECT time,type,confidence,description,snapshot FROM violations {where} ORDER BY id DESC LIMIT 1", args)
    ts = 0
    last_html = "No violations logged yet. Run sentinel.py and step in front of the camera."
    hero_img = "<div class='noimg'>Snapshot will appear here after the first violation.</div>"
    if last:
        t, ty, cf, desc, snap = last[0]
        try:
            ts = datetime.strptime(t, "%Y-%m-%d %H:%M:%S").timestamp()
        except Exception:
            ts = 0
        d = html.escape(desc) if desc else "<span style='color:#8A9099'>Scene description is still being generated.</span>"
        last_html = f"{tag(ty)}{html.escape(t)}<br>{d}"
        if snap and os.path.exists(os.path.join(SNAP_DIR, os.path.basename(snap))):
            hero_img = (f"<figure><img src='/snap/{html.escape(os.path.basename(snap))}' alt='Latest violation'>"
                        f"<figcaption>Latest capture &middot; {html.escape(t)}</figcaption></figure>")
    hero_label = f"Time since the last {label(sel).lower()}" if sel in types else "Time since the last violation"

    # ---- hour chart ----
    hrows = query(f"SELECT CAST(strftime('%H',time) AS INTEGER), type, COUNT(*) FROM violations {where} GROUP BY 1,2", args)
    hmap = {(h, t): c for h, t, c in hrows}
    series_h = [(t, COLORS[t], [hmap.get((h, t), 0) for h in range(24)]) for t in COLORS]
    hour_chart = stacked([f"{h:02d}" for h in range(24)], series_h, show_every=3)

    # ---- day chart ----
    drows = query(f"SELECT date(time), type, COUNT(*) FROM violations {where} GROUP BY 1,2", args)
    days = sorted({d for d, _, _ in drows})[-14:]
    dmap = {(d, t): c for d, t, c in drows}
    if days:
        series_d = [(t, COLORS[t], [dmap.get((d, t), 0) for d in days]) for t in COLORS]
        day_chart = stacked([d[5:] for d in days], series_d, show_every=1)
    else:
        day_chart = "<p style='color:#69707A'>No data yet.</p>"

    # ---- log ----
    rows_html = ""
    for t, ty, cf, desc, snap in query(
        f"SELECT time,type,confidence,description,snapshot FROM violations {where} ORDER BY id DESC LIMIT 15", args
    ):
        if snap and os.path.exists(os.path.join(SNAP_DIR, os.path.basename(snap))):
            img = f"<img loading='lazy' src='/snap/{html.escape(os.path.basename(snap))}' alt=''>"
        else:
            img = ""
        d = html.escape(desc) if desc else "<span class='pending'>Description pending</span>"
        rows_html += (f"<tr><td class='thumb'>{img}</td><td>{html.escape(str(t))}</td><td>{tag(ty)}</td>"
                      f"<td>{int(round((cf or 0) * 100))}%</td><td>{d}</td></tr>")
    if not rows_html:
        rows_html = "<tr><td colspan='5' class='pending'>No incidents yet.</td></tr>"

    # ---- nav ----
    nav = f"<a href='/' class='{'on' if not sel else ''}'>All violations</a>"
    for t in types:
        on = "on" if t == sel else ""
        nav += f"<a href='/?type={html.escape(t)}' class='{on}'>{html.escape(label(t))}</a>"
    nav += "<a href='/?auto=0'>Pause refresh</a>" if auto else "<a href='/'>Resume refresh</a>"
    nav += "<button onclick='window.print()'>Save as PDF</button>"

    out = TEMPLATE
    repl = {
        "%%REFRESH%%": "<meta http-equiv='refresh' content='15'>" if auto else "",
        "%%SITE%%": html.escape(SITE),
        "%%NOW%%": datetime.now().strftime("%d %b %Y, %H:%M"),
        "%%NAV%%": nav,
        "%%TS%%": str(ts),
        "%%HEROLABEL%%": html.escape(hero_label),
        "%%CLOCKFALLBACK%%": "--" if ts else "No data",
        "%%STATUSFALLBACK%%": "Waiting for the first violation" if not ts else "Calculating",
        "%%LAST%%": last_html,
        "%%HEROIMG%%": hero_img,
        "%%N_TOTAL%%": str(n_total),
        "%%N_HELMET%%": str(n_helmet),
        "%%N_VEST%%": str(n_vest),
        "%%N_TODAY%%": str(n_today),
        "%%HOURCHART%%": hour_chart,
        "%%DAYCHART%%": day_chart,
        "%%LEGEND%%": legend(),
        "%%ROWS%%": rows_html,
        "%%AUTHOR%%": html.escape(AUTHOR),
    }
    for k, v in repl.items():
        out = out.replace(k, v)
    return out


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        u = urlparse(self.path)
        if u.path.startswith("/snap/"):
            fp = os.path.join(SNAP_DIR, os.path.basename(u.path[6:]))
            if os.path.isfile(fp):
                with open(fp, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "max-age=3600")
                self.end_headers()
                self.wfile.write(data)
            else:
                self.send_error(404)
            return
        qs = parse_qs(u.query)
        sel = qs.get("type", [""])[0]
        auto = qs.get("auto", ["1"])[0] != "0"
        try:
            body = page(sel, auto).encode("utf-8")
        except Exception as e:
            body = f"<h3>Dikkat aayi: {html.escape(str(e))}</h3>".encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


if not os.path.exists(DB):
    print("violations.db nahi mili, pehle sentinel.py chalao")
    raise SystemExit

print(f"Dashboard chalu: http://localhost:{PORT}  (band karne ke liye Ctrl+C)")
webbrowser.open(f"http://localhost:{PORT}")
HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()