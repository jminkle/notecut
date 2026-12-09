#!/usr/bin/python3
"""Video feedback tool: watch a video in VLC, pause it, type a note, save it with the time.

Usage:  ./video_feedback [--vlc] [video.mp4]

Opens a page in your browser (127.0.0.1:8765) that plays the video itself, and saves
notes to <video>_notes.csv next to the video. With --vlc it plays in its own VLC instead,
driven through VLC's remote-control (HTTP) interface on 127.0.0.1:8080.
Close the page and press Ctrl-C in the terminal when done.

If <video>.words.json (a list of {"s","e","w","sp"}) or <video>.srt sits next to the
video, the page shows its transcript in a box to the right, following the video.
"""
import base64, csv, signal, datetime as dt, glob, html, json, os, subprocess, sys, time, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlencode, parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
VLC = "/Applications/VLC.app/Contents/MacOS/VLC"
VLC_PORT, VLC_PASS = 8080, os.environ.get("VLC_PASS", "notes")
PAGE_PORT = 8765

ARGS = [a for a in sys.argv[1:] if a != "--vlc"]
USE_VLC = "--vlc" in sys.argv[1:]
if not ARGS:
    sys.exit("Usage: video_feedback.py [--vlc] video.mp4")
VIDEO = os.path.abspath(ARGS[0])
NOTES = os.path.splitext(VIDEO)[0] + "_notes.csv"


def load_words():
    """Transcript words in video time: <video>.words.json, else <video>.srt (words spread across each cue)."""
    base = os.path.splitext(VIDEO)[0]
    try:
        if os.path.exists(base + ".words.json"):
            with open(base + ".words.json", encoding="utf-8") as f:
                return [{"s": w["s"], "e": w["e"], "w": w["w"], "sp": w.get("sp", "")} for w in json.load(f)]
        if os.path.exists(base + ".srt"):
            import re
            out = []
            ts = lambda t: sum(float(x) * m for x, m in zip(t.replace(",", ".").split(":"), (3600, 60, 1)))
            for block in re.split(r"\n\s*\n", open(base + ".srt", encoding="utf-8-sig").read()):
                m = re.search(r"([\d:,.]+)\s*-->\s*([\d:,.]+)\s*\n(.*)", block, re.S)
                if not m:
                    continue
                a, b, text = ts(m[1]), ts(m[2]), m[3].strip()
                sp = ""
                sm = re.match(r"\[?([A-Z][A-Z_ 0-9]*)\]?:\s*", text)
                if sm:
                    sp, text = sm[1].strip(), text[sm.end():]
                ws = text.split()
                for i, w in enumerate(ws):
                    out.append({"s": round(a + (b - a) * i / len(ws), 3), "e": round(a + (b - a) * (i + 1) / len(ws), 3), "w": w, "sp": sp})
            return out
    except Exception as e:
        print("Could not read transcript:", e)
    return []


WORDS = load_words()
AUTH = "Basic " + base64.b64encode(f":{VLC_PASS}".encode()).decode()


def vlc(command=None, **params):
    q = {}
    if command:
        q["command"] = command
    q.update(params)
    url = f"http://127.0.0.1:{VLC_PORT}/requests/status.json" + ("?" + urlencode(q) if q else "")
    req = urllib.request.Request(url, headers={"Authorization": AUTH})
    with urllib.request.urlopen(req, timeout=3) as r:
        return json.load(r)


def now_seconds(st):
    length = st.get("length") or 0
    pos = st.get("position")
    if length and pos is not None:
        return round(pos * length, 1)
    return float(st.get("time") or 0)


def hms(s):
    return f"{int(s // 3600)}:{int(s % 3600 // 60):02d}:{s % 60:04.1f}"


def read_notes():
    if not os.path.exists(NOTES):
        return []
    with open(NOTES, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def save_note(seconds, note):
    new = not os.path.exists(NOTES)
    with open(NOTES, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "seconds", "note", "video", "saved_at"])
        w.writerow([hms(seconds), seconds, note, os.path.basename(VIDEO), dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")])


PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>Video feedback</title>
<style>
 body{font-family:-apple-system,Helvetica,sans-serif;max-width:1400px;margin:24px auto;padding:0 20px;color:#222}
 h1{font-size:20px;margin:0 0 4px} .file{color:#666;font-size:13px;margin-bottom:14px}
 #wrap{display:grid;grid-template-columns:minmax(480px,1fr) minmax(300px,420px);gap:22px;align-items:stretch}
 #wrap.notx{grid-template-columns:1fr} #wrap.notx #right{display:none}
 video{width:100%;max-height:62vh;background:#000;border-radius:8px;display:block}
 #trow{display:flex;align-items:baseline;gap:16px;margin:8px 0 6px}
 #time{font-size:36px;font-variant-numeric:tabular-nums}
 #state{font-size:14px;color:#666}
 #main{font-size:22px;padding:16px 28px;border:0;border-radius:10px;cursor:pointer;color:#fff;background:#2a7d3f;min-width:280px}
 #main.paused{background:#b3401f}
 .small{font-size:14px;padding:8px 12px;margin-left:6px;border-radius:8px;border:1px solid #bbb;background:#f5f5f5;cursor:pointer}
 textarea{width:100%;height:90px;font-size:16px;margin-top:12px;padding:8px;box-sizing:border-box;border-radius:8px;border:1px solid #bbb}
 textarea:disabled{background:#f3f3f3}
 table{border-collapse:collapse;width:100%;margin-top:22px;font-size:14px}
 td,th{border-bottom:1px solid #ddd;padding:6px;text-align:left;vertical-align:top} td.t{white-space:nowrap;font-variant-numeric:tabular-nums;color:#2a5d9f;cursor:pointer}
 .hint{color:#888;font-size:12px;margin-top:6px} #err{color:#b3401f;font-size:14px}
 #right{position:relative;min-height:300px}
 #tbox{position:absolute;inset:0 0 18px 0;overflow-y:auto;border:1px solid #e3e3e3;border-radius:8px;background:#fafafa;padding:10px 14px;
   font-size:15px;line-height:1.55;color:#555}
 #tbox p{margin:0 0 10px} #tbox p.n{color:#3f6a9f}
 #tbox b{display:block;font-size:10px;font-weight:600;color:#aaa;letter-spacing:.06em;margin-bottom:1px}
 #tbox span{cursor:pointer;border-radius:3px} #tbox span:hover{background:#eee}
 #tbox span.cur{background:#ffe9a8;color:#222}
 #thint{position:absolute;left:0;right:0;bottom:0;color:#aaa;font-size:11px;height:14px;white-space:nowrap;overflow:hidden}
</style></head><body>
<h1>Video feedback</h1><div class="file">__VIDEO__ &nbsp;·&nbsp; notes go to __NOTES__</div>
<div id="wrap" class="notx">
 <div id="left">
  __PLAYER__
  <div id="trow"><div id="time">0:00:00.0</div><div id="state">connecting…</div></div><div id="err"></div>
  <p style="margin:6px 0 0"><button id="main">Stop &amp; add note</button>
  <button class="small" id="back">⟲ 5 s</button><button class="small" id="fwd">5 s ⟳</button></p>
  <textarea id="note" placeholder="Press the button to stop the video, then type your note here…" disabled></textarea>
  <div class="hint">Enter = save note &amp; play again (Shift+Enter for a new line). The time saved is the video's position when you save, so you can rewind or replay first. Click a word in the transcript, or a time in the list, to jump there.</div>
 </div>
 <div id="right"><div id="tbox"></div><div id="thint"></div></div>
</div>
<table><thead><tr><th>Time</th><th>Note</th></tr></thead><tbody id="list"></tbody></table>
<script>
const MODE='__MODE__';
let paused=false, W=[], E=[];
const $=id=>document.getElementById(id);
async function api(p,body){const r=await fetch(p,{method:body?'POST':'GET',headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});if(!r.ok)throw new Error(await r.text());return r.json();}
function hms(s){s=Math.max(0,s);const h=Math.floor(s/3600),m=Math.floor(s%3600/60),x=(s%60).toFixed(1).padStart(4,'0');return h+':'+String(m).padStart(2,'0')+':'+x;}
const esc=t=>String(t).replace(/&/g,'&amp;').replace(/</g,'&lt;');
function render(notes){$('list').innerHTML=notes.slice().reverse().map(n=>'<tr><td class="t" data-s="'+n.seconds+'">'+n.time+'</td><td>'+esc(n.note)+'</td></tr>').join('');}
$('list').addEventListener('click',e=>{const td=e.target.closest('td.t'); if(td)P.seekTo(parseFloat(td.dataset.s));});

// ---- player: the video on this page, or VLC through its remote interface ----
let P;
if(MODE==='page'){
  const v=$('vid');
  P={time:()=>v.currentTime, playing:()=>!v.paused&&!v.ended, state:()=>v.ended?'ended':(v.paused?'paused':'playing'),
     pause:async()=>v.pause(), play:async()=>{try{await v.play();}catch(e){}},
     seekBy:by=>{v.currentTime=Math.max(0,v.currentTime+by);}, seekTo:t=>{v.currentTime=Math.max(0,t);},
     save:(note)=>api('/api/note',{seconds:Math.round(v.currentTime*10)/10,note})};
  v.addEventListener('error',()=>{$('err').textContent='The browser cannot play this video file.';});
} else {
  let vt=0, vtAt=0, vpl=false, vst='';
  async function poll(){try{const s=await api('/api/status');$('err').textContent='';vt=s.seconds;vtAt=performance.now();vpl=s.state==='playing';vst=s.state;}
    catch(e){$('err').textContent='Cannot reach VLC: '+e.message;}}
  setInterval(poll,400); poll();
  P={time:()=>vpl?vt+(performance.now()-vtAt)/1000:vt, playing:()=>vpl, state:()=>vst,
     pause:async()=>{const s=await api('/api/pause',{});vt=s.seconds;vtAt=performance.now();vpl=false;},
     play:async()=>{await api('/api/play',{});poll();},
     seekBy:by=>api('/api/seek',{by}).then(poll), seekTo:t=>api('/api/seek',{to:t}).then(poll),
     save:(note)=>api('/api/resume',{note})};
}

$('main').onclick=async()=>{
  if(!paused){await P.pause();paused=true;
    $('main').textContent='Save note & play';$('main').classList.add('paused');$('note').disabled=false;$('note').focus();}
  else{const note=$('note').value.trim(); if(note){const r=await P.save(note);render(r.notes);}
    if(MODE==='page'||!note)await P.play();   // VLC mode with a note: /api/resume already restarted VLC
    $('note').value='';$('note').disabled=true;paused=false;$('main').textContent='Stop & add note';$('main').classList.remove('paused');}};
$('note').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();$('main').click();}});
document.addEventListener('keydown',e=>{ if(e.key===' '&&!paused&&document.activeElement.tagName!=='TEXTAREA'&&document.activeElement.tagName!=='VIDEO'){e.preventDefault();$('main').click();}});
$('back').onclick=()=>P.seekBy(-5); $('fwd').onclick=()=>P.seekBy(5);
api('/api/notes').then(r=>render(r.notes));

// ---- transcript: a vertical box that follows the video, the word being spoken highlighted ----
api('/api/words').then(r=>{W=r.words; if(!W.length)return; $('wrap').classList.remove('notx');
  let h='', last=null;
  W.forEach((w,i)=>{ if(i===0||w.sp!==last){ if(i)h+='</p>'; h+='<p'+(w.sp==='NORA'?' class="n"':'')+'>'+(w.sp?'<b>'+esc(w.sp)+'</b>':''); last=w.sp; }
    h+='<span data-i="'+i+'">'+esc(w.w)+'</span> '; });
  $('tbox').innerHTML=h+'</p>'; E=[...$('tbox').querySelectorAll('span')];});
$('tbox').addEventListener('click',e=>{const s=e.target.closest('span'); if(!s||!window.getSelection().isCollapsed)return; P.seekTo(W[+s.dataset.i].s); follow=0;});
let follow=0, lastSet=-1, cur=-1, lastF=performance.now();   // follow: 0 = follow the video; >0 = time (ms) the box was scrolled by hand
$('tbox').addEventListener('scroll',()=>{ if(lastSet>=0&&Math.abs($('tbox').scrollTop-lastSet)>3) follow=performance.now(); });
function idx(t){let lo=0,hi=W.length-1,i=-1; while(lo<=hi){const m=(lo+hi)>>1; if(W[m].s<=t){i=m;lo=m+1;}else hi=m-1;} return i;}
let wasPlaying=false;
function tick(){
  const now=performance.now(), dt=Math.min(0.2,(now-lastF)/1000); lastF=now;
  const t=P.time(), pl=P.playing();
  $('time').textContent=hms(t);
  const st=paused?('Note will be saved at '+hms(t)+' — type your note'):(pl?'Playing':(P.state()||''));
  if($('state').textContent!==st)$('state').textContent=st;
  if(E.length){
    const i=idx(t), box=$('tbox');
    if(i!==cur){ if(cur>=0&&E[cur])E[cur].classList.remove('cur'); if(i>=0)E[i].classList.add('cur'); cur=i; }
    if(pl&&!wasPlaying) follow=0;                      // playing again: snap back to the video
    if(follow&&pl&&now-follow>5000) follow=0;          // scrolled by hand while playing: follow again after 5 s
    if(!follow){
      // aim between this word and the next so the box glides instead of jumping a line at a time
      let y;
      if(i<0) y=E[0].offsetTop;
      else if(i>=W.length-1) y=E[i].offsetTop;
      else{const f=Math.min(1,(t-W[i].s)/Math.max(0.05,W[i+1].s-W[i].s)); y=E[i].offsetTop+(E[i+1].offsetTop-E[i].offsetTop)*f;}
      const target=Math.max(0,y-box.clientHeight*0.4);
      const nt=Math.abs(target-box.scrollTop)>box.clientHeight*1.5?target:box.scrollTop+(target-box.scrollTop)*Math.min(1,dt*4);
      box.scrollTop=nt; lastSet=box.scrollTop;
    }
    const ht=follow?'Scrolled by hand'+(pl?' — following again in a moment':' — Play snaps back')+'. Drag to select & copy.':'Click a word to jump there.';
    if($('thint').textContent!==ht)$('thint').textContent=ht;
  }
  wasPlaying=pl;
  requestAnimationFrame(tick);}
requestAnimationFrame(tick);
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json"):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def send_video(self):
        """Serve the video with Range support, so the page's player can seek."""
        size = os.path.getsize(VIDEO)
        a, b, code = 0, size - 1, 200
        rng = self.headers.get("Range", "")
        if rng.startswith("bytes="):
            x, _, y = rng[6:].split(",")[0].partition("-")
            if x:
                a, b = int(x), (int(y) if y else size - 1)
            else:
                a = max(0, size - int(y))
            b = min(b, size - 1)
            code = 206
        self.send_response(code)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(b - a + 1))
        if code == 206:
            self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
        self.end_headers()
        try:
            with open(VIDEO, "rb") as f:
                f.seek(a)
                left = b - a + 1
                while left > 0:
                    chunk = f.read(min(1 << 20, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass   # the browser drops connections whenever it seeks

    def do_GET(self):
        p = urlparse(self.path).path
        try:
            if p == "/":
                player = "" if USE_VLC else '<video id="vid" src="/video" controls preload="auto"></video>'
                page = (PAGE.replace("__VIDEO__", html.escape(os.path.basename(VIDEO))).replace("__NOTES__", html.escape(os.path.basename(NOTES)))
                        .replace("__PLAYER__", player).replace("__MODE__", "vlc" if USE_VLC else "page"))
                return self.send(200, page, "text/html")
            if p == "/video":
                return self.send_video()
            if p == "/api/status":
                st = vlc()
                return self.send(200, json.dumps({"seconds": now_seconds(st), "state": st.get("state")}))
            if p == "/api/words":
                return self.send(200, json.dumps({"words": WORDS}))
            if p == "/api/notes":
                return self.send(200, json.dumps({"notes": read_notes()}))
            self.send(404, "{}")
        except Exception as e:
            self.send(502, str(e), "text/plain")

    def do_POST(self):
        p = urlparse(self.path).path
        n = int(self.headers.get("Content-Length") or 0)
        data = json.loads(self.rfile.read(n) or b"{}")
        try:
            if p == "/api/pause":
                vlc("pl_forcepause")
                time.sleep(0.15)
                return self.send(200, json.dumps({"seconds": now_seconds(vlc())}))
            if p == "/api/resume":
                if data.get("note"):
                    try:
                        secs = now_seconds(vlc())   # VLC's position right now, in case it was moved in VLC
                    except Exception:
                        secs = float(data.get("seconds") or 0)
                    save_note(secs, data["note"])
                vlc("pl_forceresume")
                return self.send(200, json.dumps({"notes": read_notes()}))
            if p == "/api/note":    # page player: the page sends the video time
                if data.get("note"):
                    save_note(round(float(data.get("seconds") or 0), 1), data["note"])
                return self.send(200, json.dumps({"notes": read_notes()}))
            if p == "/api/play":
                vlc("pl_forceresume")
                return self.send(200, "{}")
            if p == "/api/seek":
                if "to" in data:
                    vlc("seek", val=str(max(0, int(float(data["to"])))))
                else:
                    by = int(data.get("by", 0))
                    vlc("seek", val=f"{'+' if by >= 0 else ''}{by}")
                return self.send(200, "{}")
            self.send(404, "{}")
        except Exception as e:
            self.send(502, str(e), "text/plain")


def main():
    signal.signal(signal.SIGTERM, lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
    print(f"Video: {VIDEO}\nNotes: {NOTES}\nTranscript: {len(WORDS)} words" if WORDS else f"Video: {VIDEO}\nNotes: {NOTES}\nTranscript: none found")
    test = os.environ.get("FEEDBACK_TEST")
    proc = None
    if USE_VLC:
        extra = ["-I", "dummy", "--vout=dummy", "--aout=dummy"] if test else []
        proc = subprocess.Popen([VLC, *extra, "--extraintf=http", "--http-host=127.0.0.1", f"--http-port={VLC_PORT}",
                                 f"--http-password={VLC_PASS}", "--no-video-title-show", VIDEO],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(40):
            try:
                vlc()
                break
            except Exception:
                time.sleep(0.25)
        else:
            print("VLC's remote interface did not come up on port", VLC_PORT, "- is another program using it?")
    srv = ThreadingHTTPServer(("127.0.0.1", PAGE_PORT), H)
    url = f"http://127.0.0.1:{PAGE_PORT}/"
    print(f"Feedback page: {url}  (Ctrl-C here to quit)")
    if not test:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        if test and proc:
            proc.terminate()
        print(f"\nNotes saved in {NOTES}")


if __name__ == "__main__":
    main()
