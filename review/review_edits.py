#!/usr/bin/python3
"""Review every edit of a re-cut video in the browser: jump to it, watch it in context, compare with the
original, then Approve / Reject / Not sure and add a comment. New notes can be added at any time.

    /usr/bin/python3 edit/review_edits.py series/Nora_Full_Session_v2.mp4 [series/Nora_Full_Session.mp4]
    (second video = the original, for comparing; default: the same name without _v2)

Reads  <video>.edits.json   (written by make_full_v2.py: every edit with its time in the new and the old video)
       <video>.words.json   (optional transcript, from review_words.py)
Writes <video>_review.json  (your verdicts, comments and new notes; saved on every click)
Page:  http://127.0.0.1:8766/   Ctrl-C in the terminal to stop.
"""
import csv, datetime as dt, html, json, os, re, sys, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

PORT = 8766
VIDEO = os.path.abspath(sys.argv[1])
ORIG = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else re.sub(r'_v\d+(\.mp4)$', r'\1', VIDEO)
BASE, OBASE = os.path.splitext(VIDEO)[0], os.path.splitext(ORIG)[0]
REVIEW = BASE + '_review.json'
EDITS = json.load(open(BASE + '.edits.json'))
WORDS = json.load(open(BASE + '.words.json')) if os.path.exists(BASE + '.words.json') else []

# where each removed stretch ends in the original video (to play the whole of it there)
V1C = list(csv.DictReader(open(OBASE + '_clips.csv'))) if os.path.exists(OBASE + '_clips.csv') else []


def v1_time(f, t):
    best = None
    for r in V1C:
        if r['source'] != f:
            continue
        a, b = float(r['src_start']), float(r['src_end'])
        d = 0 if a <= t <= b else min(abs(t - a), abs(t - b))
        o = float(r['out_start']) + min(max(t, a), b) - a
        if best is None or d < best[0]:
            best = (d, o)
    return best[1] if best else None


for e in EDITS:
    if e['kind'] == 'subtitle':
        e['v1_end'] = e['v1'] + e['dur']
        e['v2_end'] = e['v2'] + e['dur']
    elif e.get('b') is not None and e.get('file'):
        e['v1_end'] = round(v1_time(e['file'], e['b']) or e['v1'], 2)
        e['v2_end'] = e['v2'] + ((e['b'] - (e['a'] if e['a'] is not None else e['b'])) if e['kind'] in ('mute', 'freeze') else 0)
    else:
        e['v1_end'] = e['v1']
        e['v2_end'] = e['v2']
    e.pop('note_text_html', None)


def load_review():
    if os.path.exists(REVIEW):
        return json.load(open(REVIEW))
    return {'verdicts': {}, 'new_notes': []}


def save_review(r):
    tmp = REVIEW + '.tmp'
    json.dump(r, open(tmp, 'w'), indent=1, ensure_ascii=False)
    os.replace(tmp, REVIEW)


PAGE = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Edit review</title>
<style>
 body{font-family:-apple-system,Helvetica,sans-serif;margin:0;color:#222;background:#fff}
 header{padding:10px 18px;border-bottom:1px solid #e5e5e5;display:flex;gap:18px;align-items:baseline}
 header h1{font-size:18px;margin:0} header .f{color:#777;font-size:13px} #prog{margin-left:auto;font-size:13px;color:#555}
 #wrap{display:grid;grid-template-columns:minmax(520px,1fr) 470px;gap:16px;padding:12px 18px;height:calc(100vh - 62px);box-sizing:border-box}
 #left{display:flex;flex-direction:column;min-height:0}
 #right{display:flex;flex-direction:column;min-height:0;gap:10px}
 video{width:100%;max-height:52vh;background:#000;border-radius:8px}
 #which{font-size:12px;font-weight:600;letter-spacing:.05em;padding:2px 8px;border-radius:5px;background:#2a7d3f;color:#fff}
 #which.orig{background:#8a5a00}
 .bar{display:flex;gap:8px;align-items:center;margin:8px 0;flex-wrap:wrap}
 button{font-size:14px;padding:7px 12px;border-radius:8px;border:1px solid #bbb;background:#f5f5f5;cursor:pointer}
 button.big{font-size:15px;padding:9px 16px}
 button.ok{background:#2a7d3f;color:#fff;border-color:#2a7d3f} button.no{background:#b3401f;color:#fff;border-color:#b3401f}
 button.maybe{background:#c99a1c;color:#fff;border-color:#c99a1c}
 button.sel{outline:3px solid #222}
 #time{font-variant-numeric:tabular-nums;font-size:20px;min-width:90px}
 #detail{border:1px solid #e3e3e3;border-radius:8px;padding:10px 14px;overflow:auto;flex:1;min-height:120px}
 #detail h2{font-size:16px;margin:0 0 6px} .lab{font-size:11px;color:#999;text-transform:uppercase;letter-spacing:.05em;margin-top:8px}
 .note{background:#f7f7f2;border-left:3px solid #c9c39a;padding:5px 8px;font-size:14px;white-space:pre-wrap;margin:3px 0}
 .ctx{font-size:14px;line-height:1.5} .ctx del{color:#b3401f;background:#fbe9e4;text-decoration:line-through}
 .flag{color:#8a5a00;font-size:13px}
 textarea{width:100%;box-sizing:border-box;font-size:14px;padding:6px;border-radius:6px;border:1px solid #bbb;height:58px}
 #list{overflow:auto;flex:1.4;border:1px solid #e3e3e3;border-radius:8px}
 .row{display:grid;grid-template-columns:34px 62px 1fr 22px;gap:6px;padding:5px 8px;border-bottom:1px solid #f0f0f0;font-size:13px;cursor:pointer;align-items:start}
 .row:hover{background:#f6f8fb} .row.cur{background:#e6eef9}
 .row .t{font-variant-numeric:tabular-nums;color:#2a5d9f} .row .d{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
 .st{width:14px;height:14px;border-radius:50%;border:1px solid #ccc;margin-top:2px}
 .st.approve{background:#2a7d3f;border-color:#2a7d3f} .st.reject{background:#b3401f;border-color:#b3401f} .st.unsure{background:#c99a1c;border-color:#c99a1c}
 .row .warn{color:#c99a1c} .row.newnote .d{color:#555;font-style:italic}
 #tbox{overflow:auto;flex:1;border:1px solid #e3e3e3;border-radius:8px;background:#fafafa;padding:8px 12px;font-size:14px;line-height:1.5;color:#555}
 #tbox p{margin:0 0 8px} #tbox p.n{color:#3f6a9f} #tbox b{display:block;font-size:10px;color:#aaa;letter-spacing:.06em}
 #tbox span{cursor:pointer} #tbox span.cur{background:#ffe9a8;color:#222}
 .hint{font-size:12px;color:#888}
</style></head><body>
<header><h1>Edit review</h1><span class="f">__VIDEO__ &nbsp;·&nbsp; saved to __REVIEW__</span><span id="prog"></span></header>
<div id="wrap">
 <div id="left">
  <video id="vid" src="/video/new" controls preload="auto"></video>
  <div class="bar"><span id="which">EDITED</span><span id="time">0:00.0</span>
   <button class="big" id="play">▶ Play this edit (P)</button>
   <button id="orig">Compare: play the original (O)</button>
   <button id="back">⟲ 3 s</button><button id="fwd">3 s ⟳</button>
   <button id="addnote">+ Note at this time (N)</button>
   <label style="font-size:14px;cursor:pointer;user-select:none"><input type="checkbox" id="autonext"> After A / R / U, play the next edit</label></div>
  <div id="detail"></div>
 </div>
 <div id="right">
  <div id="list"></div>
  <div class="hint">Click an edit to play it (4 s before to 3 s after). Keys: J/K next/previous · A approve · R reject · U not sure · P play · O original · Space pause.</div>
  <div id="tbox"></div>
 </div>
</div>
<script>
let E=[], R={verdicts:{},new_notes:[]}, W=[], cur=0, mode='new', stopAt=null;
const $=id=>document.getElementById(id), v=$('vid');
const esc=t=>String(t??'').replace(/&/g,'&amp;').replace(/</g,'&lt;');
const hm=s=>{s=Math.max(0,s);return Math.floor(s/60)+':'+(s%60).toFixed(1).padStart(4,'0');};
async function api(p,body){const r=await fetch(p,{method:body?'POST':'GET',headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});return r.json();}
function items(){ // edits + new notes, in time order
  const n=R.new_notes.map((x,i)=>({id:'n'+i,kind:'note',v2:x.video==='original'?null:x.t,v1:x.video==='original'?x.t:null,v2_end:x.t,desc:(x.video==='original'?'[original '+hm(x.t)+'] ':'')+x.note,newnote:true}))
    .map(x=>({...x,v2:x.v2??0}));
  return E.concat(n).sort((a,b)=>a.v2-b.v2);}
function renderList(){const L=items();
  $('list').innerHTML=L.map((e,i)=>{const vd=R.verdicts[e.id]||{};
    return '<div class="row'+(i===cur?' cur':'')+(e.newnote?' newnote':'')+'" data-i="'+i+'"><span>'+(e.newnote?'✎':'#'+e.id)+'</span><span class="t">'+hm(e.v2)+'</span><span class="d">'
      +(e.flags&&e.flags.length?'<span class="warn">⚠ </span>':'')+esc(e.desc)+(vd.comment?' 💬':'')+'</span><span class="st '+(vd.status||'')+'"></span></div>';}).join('');
  const done=E.filter(e=>(R.verdicts[e.id]||{}).status).length;
  const c=s=>E.filter(e=>(R.verdicts[e.id]||{}).status===s).length;
  $('prog').textContent=done+' of '+E.length+' reviewed · '+c('approve')+' approved · '+c('reject')+' rejected · '+c('unsure')+' not sure'+(R.new_notes.length?' · '+R.new_notes.length+' new notes':'');}
function ctxHtml(t){return esc(t).replace(/\[\[(.*?)\]\]/g,'<del>$1</del>').replace(/‹gap›/g,'<del>‹pause with the sound›</del>');}
function renderDetail(){const e=items()[cur]; if(!e)return; const vd=R.verdicts[e.id]||{};
  let h='<h2>'+(e.newnote?'Your new note':'#'+e.id+' · '+esc(e.kind))+' &nbsp;<span style="font-weight:400;color:#777;font-size:13px">new video '+hm(e.v2)+(e.v1!=null?' · original '+hm(e.v1):'')+'</span></h2>';
  h+='<div><b>'+esc(e.desc)+'</b></div>';
  if(e.text)h+='<div class="lab">Subtitle text</div><div class="ctx">'+esc(e.text)+'</div>';
  if(e.before)h+='<div class="lab">Original words (struck = taken out)</div><div class="ctx">'+ctxHtml(e.before)+'</div>';
  if(e.note_text)h+='<div class="lab">Your note'+(e.note_text.length>1?'s':'')+'</div>'+e.note_text.map((n,i)=>'<div class="note">'+esc(e.note_time[i])+' — '+esc(n)+'</div>').join('');
  if(e.flags&&e.flags.length)h+='<div class="lab">Check</div>'+e.flags.map(f=>'<div class="flag">⚠ '+esc(f)+'</div>').join('');
  if(!e.newnote){h+='<div class="bar" style="margin-top:10px"><button class="ok'+(vd.status==='approve'?' sel':'')+'" data-s="approve">✓ Approve (A)</button><button class="no'+(vd.status==='reject'?' sel':'')+'" data-s="reject">✗ Reject (R)</button><button class="maybe'+(vd.status==='unsure'?' sel':'')+'" data-s="unsure">? Not sure (U)</button></div>';
    h+='<textarea id="cm" placeholder="Comment or what to change (saved when you leave the box)">'+esc(vd.comment||'')+'</textarea>';}
  else h+='<div class="bar"><button id="delnote">Delete this note</button></div>';
  $('detail').innerHTML=h;
  $('detail').querySelectorAll('button[data-s]').forEach(b=>b.onclick=()=>verdict(b.dataset.s));
  if($('cm'))$('cm').onblur=()=>saveComment();
  if($('delnote'))$('delnote').onclick=async()=>{R=await api('/api/delnote',{i:+e.id.slice(1)});cur=Math.max(0,cur-1);renderList();renderDetail();};}
async function verdict(s){const e=items()[cur]; const c=$('cm')?$('cm').value:'';
  R=await api('/api/verdict',{id:String(e.id),status:s,comment:c}); renderList(); renderDetail();
  if($('autonext').checked&&cur<items().length-1)select(cur+1);}
async function saveComment(){const e=items()[cur]; if(!$('cm'))return; const vd=R.verdicts[e.id]||{};
  if(($('cm').value||'')===(vd.comment||''))return;
  R=await api('/api/verdict',{id:String(e.id),status:vd.status||'',comment:$('cm').value}); renderList();}
function setMode(m,t){ if(m!==mode){mode=m; const keep=v.paused; v.src='/video/'+m; v.addEventListener('loadedmetadata',()=>{v.currentTime=t; if(!keep)v.play();},{once:true});}
  else v.currentTime=t; $('which').textContent=m==='new'?'EDITED':'ORIGINAL'; $('which').className=m==='new'?'':'orig';}
function playRange(m,a,b){setMode(m,Math.max(0,a)); stopAt=b; v.play().catch(()=>{});}
function playEdit(){const e=items()[cur]; if(!e)return; playRange('new',e.v2-4,(e.v2_end||e.v2)+3);}
function playOrig(){const e=items()[cur]; if(!e||e.v1==null)return; playRange('orig',e.v1-4,(e.v1_end||e.v1)+3);}
function select(i,play=true){const L=items(); cur=Math.max(0,Math.min(L.length-1,i)); renderList(); renderDetail();
  const row=$('list').querySelector('.row.cur'); if(row)row.scrollIntoView({block:'nearest'}); if(play)playEdit();}
$('list').addEventListener('click',ev=>{const r=ev.target.closest('.row'); if(r){saveComment(); select(+r.dataset.i);}});
$('autonext').checked=localStorage.getItem('autonext')==='1';
$('autonext').onchange=()=>localStorage.setItem('autonext',$('autonext').checked?'1':'0');
$('play').onclick=playEdit; $('orig').onclick=playOrig;
$('back').onclick=()=>{v.currentTime=Math.max(0,v.currentTime-3);}; $('fwd').onclick=()=>{v.currentTime+=3;};
$('addnote').onclick=async()=>{ v.pause(); const t=v.currentTime, inOrig=mode==='orig';
  const box=document.createElement('div'); box.innerHTML='<div class="lab">New note at '+hm(t)+(inOrig?' (ORIGINAL video)':' (edited video)')+'</div><textarea id="nn" placeholder="Type the note, then Save"></textarea><div class="bar"><button class="ok" id="nnsave">Save note</button><button id="nncancel">Cancel</button></div>';
  $('detail').prepend(box); $('nn').focus();
  $('nncancel').onclick=()=>box.remove();
  $('nnsave').onclick=async()=>{const txt=$('nn').value.trim(); if(!txt){box.remove();return;} R=await api('/api/note',{t:Math.round(t*10)/10,note:txt,video:inOrig?'original':'edited'}); renderList(); box.remove();};};
v.addEventListener('timeupdate',()=>{ if(stopAt!==null&&v.currentTime>=stopAt){v.pause();stopAt=null;} });
v.addEventListener('seeking',()=>{ if(stopAt!==null&&(v.currentTime<stopAt-60))stopAt=null; });
document.addEventListener('keydown',ev=>{ if(['TEXTAREA','INPUT'].includes(document.activeElement.tagName))return;
  const k=ev.key.toLowerCase();
  if(k==='j'){saveComment();select(cur+1);} else if(k==='k'){saveComment();select(cur-1);}
  else if(k==='a')verdict('approve'); else if(k==='r')verdict('reject'); else if(k==='u')verdict('unsure');
  else if(k==='p')playEdit(); else if(k==='o')playOrig(); else if(k==='n')$('addnote').click();
  else if(k===' '){ev.preventDefault(); v.paused?v.play():v.pause();} else return; });
// transcript of the edited video, following it
function buildT(){ if(!W.length){$('tbox').style.display='none';return;} let h='',last=null;
  W.forEach((w,i)=>{ if(i===0||w.sp!==last){ if(i)h+='</p>'; h+='<p'+(w.sp==='NORA'?' class="n"':'')+'>'+(w.sp?'<b>'+esc(w.sp)+'</b>':''); last=w.sp;}
    h+='<span data-i="'+i+'">'+esc(w.w)+'</span> ';}); $('tbox').innerHTML=h+'</p>'; TE=[...$('tbox').querySelectorAll('span')];}
let TE=[], tcur=-1, tfollow=0, tlast=-1;
$('tbox').addEventListener('click',ev=>{const s=ev.target.closest('span'); if(!s||!window.getSelection().isCollapsed)return; setMode('new',W[+s.dataset.i].s); tfollow=0;});
$('tbox').addEventListener('scroll',()=>{ if(tlast>=0&&Math.abs($('tbox').scrollTop-tlast)>3)tfollow=performance.now(); });
function tick(){ $('time').textContent=hm(v.currentTime);
  if(TE.length&&mode==='new'){ const t=v.currentTime; let lo=0,hi=W.length-1,i=-1; while(lo<=hi){const m=(lo+hi)>>1; if(W[m].s<=t){i=m;lo=m+1;}else hi=m-1;}
    if(i!==tcur){ if(tcur>=0)TE[tcur].classList.remove('cur'); if(i>=0)TE[i].classList.add('cur'); tcur=i; }
    if(tfollow&&!v.paused&&performance.now()-tfollow>5000)tfollow=0;
    if(!tfollow&&i>=0){const box=$('tbox'); const target=Math.max(0,TE[i].offsetTop-box.offsetTop-box.clientHeight*0.4);
      box.scrollTop+= (target-box.scrollTop)*0.2; tlast=box.scrollTop;} }
  requestAnimationFrame(tick);}
Promise.all([api('/api/edits'),api('/api/review'),api('/api/words')]).then(([e,r,w])=>{E=e;R=r;W=w;buildT();renderList();select(0,false);requestAnimationFrame(tick);});
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype='application/json'):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header('Content-Type', ctype + '; charset=utf-8')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def send_video(self, path):
        size = os.path.getsize(path)
        a, b, code = 0, size - 1, 200
        rng = self.headers.get('Range', '')
        if rng.startswith('bytes='):
            x, _, y = rng[6:].split(',')[0].partition('-')
            if x:
                a, b = int(x), (int(y) if y else size - 1)
            else:
                a = max(0, size - int(y))
            b = min(b, size - 1)
            code = 206
        self.send_response(code)
        self.send_header('Content-Type', 'video/mp4')
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Length', str(b - a + 1))
        if code == 206:
            self.send_header('Content-Range', f'bytes {a}-{b}/{size}')
        self.end_headers()
        try:
            with open(path, 'rb') as f:
                f.seek(a)
                left = b - a + 1
                while left > 0:
                    chunk = f.read(min(1 << 20, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        p = urlparse(self.path).path
        if p == '/':
            return self.send(200, PAGE.replace('__VIDEO__', html.escape(os.path.basename(VIDEO))).replace('__REVIEW__', html.escape(os.path.basename(REVIEW))), 'text/html')
        if p == '/video/new':
            return self.send_video(VIDEO)
        if p == '/video/orig':
            return self.send_video(ORIG)
        if p == '/api/edits':
            return self.send(200, json.dumps(EDITS, ensure_ascii=False))
        if p == '/api/review':
            return self.send(200, json.dumps(load_review(), ensure_ascii=False))
        if p == '/api/words':
            return self.send(200, json.dumps(WORDS, ensure_ascii=False))
        self.send(404, '{}')

    def do_POST(self):
        p = urlparse(self.path).path
        n = int(self.headers.get('Content-Length') or 0)
        d = json.loads(self.rfile.read(n) or b'{}')
        r = load_review()
        now = dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        if p == '/api/verdict':
            r['verdicts'][d['id']] = {'status': d.get('status', ''), 'comment': d.get('comment', ''), 'saved_at': now}
        elif p == '/api/note':
            r['new_notes'].append({'t': d['t'], 'note': d['note'], 'video': d.get('video', 'edited'), 'saved_at': now})
        elif p == '/api/delnote':
            i = int(d['i'])
            if 0 <= i < len(r['new_notes']):
                r['new_notes'].pop(i)
        else:
            return self.send(404, '{}')
        save_review(r)
        self.send(200, json.dumps(r, ensure_ascii=False))


if __name__ == '__main__':
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), H)
    url = f'http://127.0.0.1:{PORT}/'
    print(f'Edited:   {VIDEO}\nOriginal: {ORIG}\nEdits:    {len(EDITS)}\nReview:   {REVIEW}\nPage:     {url}  (Ctrl-C to stop)')
    if not os.environ.get('REVIEW_TEST'):
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    print('\nSaved in', REVIEW)
