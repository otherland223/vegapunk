"""Project dashboard: one static HTML page generated from the ledger.

Generic core view (projects, gates, owner queue, tasks, runs, cost by role,
latest verdicts, and detail sections that the domain pack adds). It is a snapshot; regenerate it after runs.
"""
import html
import json
import time

from . import db, gates, interviews, points

E = html.escape

CSS = """
:root{--bg:#f3f5f6;--surface:#fff;--fg:#1b2328;--muted:#5b6870;--line:#d5dce0;--accent:#1f6f8b;--accent-soft:#e2eff4;
--gate:#a8650a;--gate-soft:#fbf0de;--ok:#2f7a4b;--ok-soft:#e3f2e8;--warn:#a23b3b;--warn-soft:#f8e5e5;
--font-display:"Bricolage Grotesque","Segoe UI",system-ui,sans-serif;--font-body:"Source Sans 3","Segoe UI",system-ui,sans-serif;
--font-mono:"JetBrains Mono",ui-monospace,Menlo,monospace}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#12181b;--surface:#1a2226;--fg:#e3e9ec;--muted:#9aa8b0;--line:#2d393f;
--accent:#6cb8d4;--accent-soft:#19323c;--gate:#e3a54a;--gate-soft:#362a17;--ok:#6cc28c;--ok-soft:#183026;--warn:#e48a8a;--warn-soft:#3a1f1f;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#12181b;--surface:#1a2226;--fg:#e3e9ec;--muted:#9aa8b0;--line:#2d393f;--accent:#6cb8d4;--accent-soft:#19323c;
--gate:#e3a54a;--gate-soft:#362a17;--ok:#6cc28c;--ok-soft:#183026;--warn:#e48a8a;--warn-soft:#3a1f1f;color-scheme:dark}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font-family:var(--font-body);font-size:16px;line-height:1.5}
.bar{position:sticky;top:env(safe-area-inset-top,0px);z-index:5;background:var(--surface);border-bottom:1px solid var(--line)}
.bar .in,.wrap{max-width:1520px;margin:0 auto;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
.bar .in{display:flex;gap:16px;align-items:center;flex-wrap:wrap;padding-block:10px}
.bar .name{font-family:var(--font-display);font-weight:700}.bar a{color:var(--accent)}.bar .sp{flex:1}
.mono{font-family:var(--font-mono);font-size:12px;color:var(--muted)}
.wrap{padding-block:24px 64px;display:grid;gap:28px}
h1,h2{font-family:var(--font-display);margin:0;text-wrap:balance}h1{font-size:clamp(26px,4vw,38px)}h2{font-size:22px;margin-bottom:10px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}
.tile{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:12px 14px}
.tile b{display:block;font-family:var(--font-display);font-size:28px;font-variant-numeric:tabular-nums}.tile span{font-size:13px;color:var(--muted)}
.tile.warn{border-color:var(--gate);background:var(--gate-soft)}
.box{overflow-x:auto;background:var(--surface);border:1px solid var(--line);border-radius:8px}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;vertical-align:top;padding:8px 12px;border-bottom:1px solid var(--line)}
th{font-family:var(--font-mono);font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);background:var(--bg)}
tr:last-child td{border-bottom:none}td.n{font-variant-numeric:tabular-nums;white-space:nowrap}
.pill{display:inline-block;font-family:var(--font-mono);font-size:11px;padding:1px 8px;border-radius:999px;border:1px solid currentColor;white-space:nowrap}
.ok{color:var(--ok);background:var(--ok-soft)}.bad{color:var(--warn);background:var(--warn-soft)}.mid{color:var(--gate);background:var(--gate-soft)}.dim{color:var(--muted)}
.queue{display:grid;gap:10px}.qi{background:var(--gate-soft);border:1px solid var(--gate);border-radius:8px;padding:10px 14px}
.qi .h{font-family:var(--font-mono);font-size:12px;color:var(--gate)}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:16px}@media(max-width:520px){.cols{grid-template-columns:1fr}}
.card{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:14px;min-width:0}
.card h3{font-family:var(--font-display);margin:0 0 6px;font-size:18px}
.bars{display:grid;gap:6px}.br{display:grid;grid-template-columns:150px 1fr 70px;gap:8px;align-items:center;font-size:13px}
.br .t{height:12px;background:var(--accent);border-radius:3px}.br .v{font-variant-numeric:tabular-nums;text-align:right}
ul{margin:4px 0 0;padding-left:20px}li{margin-bottom:3px}
"""


def pill(text):
    t = str(text)
    cls = "ok" if t in ("passed", "done", "ACCEPT", "open gate", "active") else "bad" if t in (
        "failed", "REVISE", "quarantine", "hold") else "mid" if t in ("running", "queued", "paused", "waits") else "dim"
    return f'<span class="pill {cls}">{E(t)}</span>'



EXTRA_CSS = """
.track{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:4px;margin:10px 0 6px}
.st{display:grid;gap:4px;justify-items:center;font-size:11px;color:var(--muted);min-width:0}
.st i{display:block;width:100%;height:8px;border-radius:4px;background:var(--line)}
.st.past i{background:var(--accent)}
.st.cur i{height:14px;margin-top:-3px;border:2px solid var(--fg)}
.st.cur.s-ok i{background:var(--ok)}.st.cur.s-waits i{background:var(--gate)}.st.cur.s-bad i{background:var(--warn)}.st.cur.s-run i{background:repeating-linear-gradient(45deg,var(--accent) 0 6px,var(--accent-soft) 6px 12px)}
.st.cur span{color:var(--fg);font-weight:600}
.st span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100%}
@media(max-width:700px){.st span{display:none}.st.cur span{display:block;overflow:visible}}
.proj{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.proj>summary{cursor:pointer;list-style:none}.proj>summary::-webkit-details-marker{display:none}
.proj .top{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}
.proj .title{font-family:var(--font-display);font-weight:700;font-size:19px}
.proj .line{font-size:15px}
.proj .more{font-size:13px;color:var(--accent);margin-left:auto}
.proj[open] .more::after{content:" (close)"}
.det{display:grid;gap:12px;margin-top:12px;border-top:1px solid var(--line);padding-top:12px}
details.sub{border:1px solid var(--line);border-radius:8px;padding:8px 12px;background:var(--bg)}
details.sub>summary{cursor:pointer;font-weight:600}
details.sub p{margin:6px 0}
.legend2{display:flex;gap:14px;flex-wrap:wrap;font-size:13px;color:var(--muted)}
.legend2 b{display:inline-block;width:18px;height:8px;border-radius:4px;vertical-align:middle;margin-right:5px}
.kpi{display:flex;gap:18px;flex-wrap:wrap;font-size:14px;color:var(--muted)}.kpi b{color:var(--fg);font-variant-numeric:tabular-nums}
.need{background:var(--gate-soft);border:1px solid var(--gate);border-radius:10px;padding:12px 16px}
.need h2{color:var(--gate);font-size:18px}
.need details{border-top:1px solid var(--gate);padding:8px 0}.need details:first-of-type{border-top:none}
.need summary{cursor:pointer}
summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:4px}
"""


def open_point(con, project):
    """The newest interaction point of a project that is not yet answered, or None. An interview waits beside the work: it hides no checkpoint."""
    for r in con.execute("SELECT id, body FROM records WHERE project=? AND kind='interaction_point' ORDER BY id DESC", (project,)):
        b = json.loads(r["body"])
        if b.get("status") != "applied" and not interviews.is_point(b):
            return r
    return None


def project_state(con, pack, p, tasks):
    g = gates.gate_status(con, pack, p["id"])
    v = con.execute("SELECT body FROM records WHERE project=? AND kind='verdict' ORDER BY id DESC LIMIT 1", (p["id"],)).fetchone()
    verdict = json.loads(v["body"]) if v else None
    mine = [t for t in tasks if t["project"] == p["id"]]
    active = [t for t in mine if t["status"] in ("running", "queued")]
    if active:
        run = next((t for t in active if t["status"] == "running"), active[0])
        return "run", f"Working: {run['type']} is {run['status']}" + (f", {len(active) - 1} more queued" if len(active) > 1 else ""), g, verdict
    if verdict and verdict["verdict"] == "REVISE":
        n = sum(1 for f in verdict.get("findings", []) if f.get("severity") in ("critical", "major"))
        ip = open_point(con, p["id"])
        tail = " Your decision is open (see Needs you)." if ip else ""
        return "bad", f"{verdict.get("role", "reviewer").capitalize()} says REVISE: {n} major findings.{tail}", g, verdict
    if talk := next((x for x in interviews.listed(con, p["id"]) if interviews.holds(x, p["stage"])), None):
        return "wait", f"Waits for the interview about {talk['field']}: " + {"requested": "you decide who talks", "approved": f"{talk['role']} has not started yet", "running": f"{talk['role']} talks"}[talk["status"]], g, verdict
    over = pack.state_line(con, p, g, verdict) if hasattr(pack, "state_line") else None
    if over:
        return over[0], over[1], g, verdict
    if g["ok"]:
        return "ok", "Gate open: ready for the next stage", g, verdict
    if any("owner verdict" in m for m in g["missing"]):
        return "waits", "Waits for you: checkpoint at this stage", g, verdict
    return "bad", "Gate closed: " + "; ".join(g["missing"]), g, verdict


CHECKPOINT = {   # a signature, not a button: the choices are the verdicts of `factory sign`
    "happened": "The work of this stage is finished as far as the factory can take it, and the gate needs your signature.",
    "blocks": "This project only. It cannot enter the next stage.",
    "effects": {"approve": "The gate may open.", "reject": "The gate stays closed.", "veto": "The gate stays closed.", "correct": "The gate stays closed. Say in --note what is wrong."},
    "recommendation": "", "reason": "A signature means that you read the item yourself, so the program gives no advice on it.",
    "if_nothing": "The project waits at this stage. Nothing is lost."}


def owner_points(con, pack):
    """All open items for the owner, with a stable id. kind 'checkpoint' is signed only in a terminal."""
    import hashlib
    pts = []
    for p in con.execute("SELECT * FROM projects ORDER BY created").fetchall():
        g = gates.gate_status(con, pack, p["id"])
        if any("owner verdict" in m for m in g["missing"]) and not open_point(con, p["id"]):
            pts.append({"project": p["id"], "title": p["title"], "kind": "checkpoint", "short": f"Checkpoint at stage {g['stage']}",
                        "full": "Owner checkpoint. Sign it yourself in a terminal.", "options": [], **CHECKPOINT,
                        "command": f"factory sign {p['id']} {g['stage']} <item> approve"})
        for short, full in (pack.owner_items(con, p) if hasattr(pack, "owner_items") else []):
            kind = "checkpoint" if "confirmatory" in short.lower() else "decision"
            pts.append({"project": p["id"], "title": p["title"], "kind": kind, "short": short, "full": full, "options": [],
                        "command": f"factory sign {p['id']} {p['stage']} {short.split()[-1]} approve" if kind == "checkpoint" else ""})
    for r in con.execute("SELECT r.id, r.project, r.body, p.title FROM records r JOIN projects p ON p.id=r.project "
                         "WHERE r.kind='interaction_point' ORDER BY r.id").fetchall():
        b = json.loads(r["body"])
        if b.get("status") == "applied":
            continue
        pts.append({"project": r["project"], "title": r["title"], "kind": "decision", "record": r["id"],
                    "short": b.get("short") or b["question"][:90], "full": b["question"],
                    "options": b.get("options") or ([b["default"], "other (write a note)"] if b.get("default") else []),
                    "default": b.get("default", ""), "command": "", **{k: b[k] for k in points.FIELDS if k in b}})
    for x in pts:
        x["id"] = "p" + hashlib.sha1((x["project"] + "|" + x["short"]).encode()).hexdigest()[:12]
    return pts


SCRIPT = r"""
<script>
(function(){
  var box=document.getElementById('need'); if(!box||!window.claude||!window.claude.use) return;
  function el(t,a,txt){var e=document.createElement(t);for(var k in (a||{}))e.setAttribute(k,a[k]);if(txt!=null)e.textContent=txt;return e;}
  Promise.all([window.claude.use('db'),window.claude.use('user')]).then(function(r){
    var db=r[0],user=r[1]; if(!db) return;
    var owner=false;
    (user?user.isOwner():Promise.resolve(false)).then(function(o){owner=!!o;render();},function(){});
    var points={},answers={};
    var started=false;
    function render(){
      if(!started) return;
      var all=Object.values(points);
      var open=all.filter(function(p){return p.status!=='applied' && !answers[p.id];});
      var pending=all.filter(function(p){return p.status!=='applied' && answers[p.id];});
      var done=all.filter(function(p){return p.status==='applied';});
      box.innerHTML='';
      var h=el('h2',null,'Needs you ('+open.length+')'); box.appendChild(h);
      var note=el('div',{'class':'mono'},'Live. Your answers are saved under your account. Claude applies them to the ledger and marks them applied. Checkpoints are signed only in a terminal.'); box.appendChild(note);
      if(!open.length){box.appendChild(el('div',{'class':'mono'},'Nothing open.'));}
      open.sort(function(a,b){return (a.kind==='checkpoint')-(b.kind==='checkpoint');});
      open.forEach(function(p){
        var d=el('details'); var s=el('summary'); var b=el('b',null,p.title+': '); s.appendChild(b); s.appendChild(document.createTextNode(p.short));
        var a=answers[p.id];
        if(a){s.appendChild(el('span',{'class':'pill mid','style':'margin-left:8px'},'answered: '+a.choice));}
        if(p.kind==='checkpoint'){s.appendChild(el('span',{'class':'pill dim','style':'margin-left:8px'},'terminal only'));}
        d.appendChild(s); d.appendChild(el('p',null,p.full));
        if(p.kind==='checkpoint'){
          var c=el('code',null,p.command||'factory sign ...'); var pp=el('p',null,'Run in your terminal: '); pp.appendChild(c); d.appendChild(pp);
        } else if(owner){
          var f=el('form'); var opts=(p.options&&p.options.length)?p.options:['yes','no','other (write a note)'];
          var fs=el('div',{'style':'display:flex;gap:8px;flex-wrap:wrap;margin:6px 0'});
          var choice=a?a.choice:'';
          opts.forEach(function(o,i){var id=p.id+'_'+i;var lab=el('label',{'for':id,'style':'display:flex;gap:4px;align-items:center'});var inp=el('input',{'type':'radio','name':p.id,'id':id,'value':o});if(o===choice)inp.checked=true;lab.appendChild(inp);lab.appendChild(document.createTextNode(o));fs.appendChild(lab);});
          f.appendChild(fs);
          var ta=el('textarea',{'id':p.id+'_note','rows':'2','style':'width:100%;font:inherit','placeholder':'Note (optional)'}); if(a&&a.note) ta.value=a.note; f.appendChild(ta);
          var btn=el('button',{'type':'submit','style':'margin-top:6px;font:inherit;font-weight:600;padding:6px 14px;border-radius:6px;border:1px solid var(--gate);background:var(--gate);color:var(--surface);cursor:pointer'},a?'Change answer':'Save answer');
          var msg=el('span',{'class':'mono','role':'status','style':'margin-left:10px'});
          f.appendChild(btn); f.appendChild(msg);
          f.addEventListener('submit',function(ev){ev.preventDefault();var sel=f.querySelector('input[name="'+p.id+'"]:checked');
            if(!sel){msg.textContent='Pick an option first.';return;}
            btn.disabled=true; msg.textContent='Saving...';
            db.collection('answers').doc(p.id).set({point:p.id,project:p.project,short:p.short,choice:sel.value,note:ta.value||'',at:Date.now()})
              .then(function(){msg.textContent='Saved. Claude applies it at the next sync.';btn.disabled=false;})
              .catch(function(e){msg.textContent='Not saved: '+((e&&e.code)||'error');btn.disabled=false;});});
          d.appendChild(f);
        } else { d.appendChild(el('p',{'class':'mono'},'Only the owner can answer.')); }
        box.appendChild(d);
      });
      if(pending.length){var ph=el('h3',{'style':'margin:12px 0 4px'},'Answered, Claude applies it next ('+pending.length+')');box.appendChild(ph);
        pending.forEach(function(p){var a=answers[p.id];box.appendChild(el('div',null,p.title+': '+p.short+' \u2192 '+a.choice+(a.note?' ('+a.note+')':'')));});}
      if(done.length){var dd=el('details',{'style':'margin-top:10px'});dd.appendChild(el('summary',null,'Applied ('+done.length+')'));
        done.forEach(function(p){var a=answers[p.id];dd.appendChild(el('div',{'class':'mono'},p.title+': '+p.short+(a?' \u2192 '+a.choice:'')+(p.applied_note?' \u2014 '+p.applied_note:'')));});box.appendChild(dd);}
    }
    started=true;
    db.collection('points').onSnapshot(function(q){points={};q.docs.forEach(function(doc){points[doc.id]=doc.data();});render();},function(){});
    db.collection('answers').onSnapshot(function(q){answers={};q.docs.forEach(function(doc){answers[doc.id]=doc.data();});render();},function(){});
  });
})();
</script>
"""


def oversee_line(con, now=None):
    """'last oversee: <age>' from the newest oversee run, red above 36 hours (a dead timer) or when a step failed."""
    from .digest import last_oversee
    e = con.execute("SELECT created FROM events WHERE kind='oversee_step' ORDER BY id DESC LIMIT 1").fetchone()
    if not e:
        return "<span class='pill bad'>last oversee: never</span>"
    h = ((now or time.time()) - e["created"]) / 3600
    bad = sum(1 for b in last_oversee(con) if b.get("outcome") == "failed")
    age = (f"{h:.0f} hours ago" if h >= 1 else "less than an hour ago") + (f", {bad} step{'s' if bad > 1 else ''} failed" if bad else "")
    return f"<span class='pill {'bad' if h > 36 or bad else 'ok'}'>last oversee: {age}</span>"


def build(con, pack, spec_href="./", interactive=False):
    now = time.strftime("%Y-%m-%d %H:%M")
    projects = con.execute("SELECT * FROM projects ORDER BY created").fetchall()
    runs = con.execute(f"SELECT u.*, {db.outcome_sql()} AS counted FROM runs u ORDER BY started DESC").fetchall()
    tasks = con.execute("SELECT * FROM tasks ORDER BY id DESC").fetchall()
    cost = sum(r["cost_usd"] or 0 for r in runs)
    n_unknown = sum(1 for r in runs if r["cost_usd"] is None and r["ended"] is not None)
    n_fc = con.execute("SELECT COUNT(*) FROM forecasts").fetchone()[0]
    stage_keys = list(pack.STAGES.keys()) + [v["next"] for v in pack.STAGES.values() if v["next"] not in pack.STAGES]
    labels = getattr(pack, "STAGE_LABELS", stage_keys)

    queue = []
    for p in projects:
        g = gates.gate_status(con, pack, p["id"])
        has_ip = con.execute("SELECT 1 FROM records WHERE project=? AND kind='interaction_point'", (p["id"],)).fetchone()
        if any("owner verdict" in m for m in g["missing"]) and not has_ip:
            queue.append((p["title"], f"Checkpoint at stage {g['stage']}", f"Sign it yourself in a terminal: factory sign {p['id']} {g['stage']} <item> approve"))
        for short, full in (pack.owner_items(con, p) if hasattr(pack, "owner_items") else []):
            queue.append((p["title"], short, full))
    for r in con.execute("SELECT r.project, r.body, p.title FROM records r JOIN projects p ON p.id=r.project WHERE r.kind='interaction_point' ORDER BY r.id DESC LIMIT 5"):
        b = json.loads(r["body"])
        queue.append((r["title"], b.get("short") or b["question"].split(":")[0][:90], b["question"] + (f" Default: {b['default']}." if b.get("default") else "")))

    H = ["<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1,viewport-fit=cover'>",
         "<title>Vegapunk dashboard</title>",
         "<link rel='stylesheet' href='https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500;12..96,700&family=Source+Sans+3:wght@400;600&family=JetBrains+Mono:wght@400;600&display=swap'>",
         f"<style>{CSS}{EXTRA_CSS}</style></head><body>",
         f"<div class='bar'><div class='in'><span class='name'>Vegapunk dashboard</span><span class='mono'>snapshot {now}</span><span class='sp'></span><a href='{spec_href}'>Specification</a></div></div>",
         "<main class='wrap'>",
         "<div><h1>Where we are</h1><div class='kpi'>"
         f"<span><b>{len(projects)}</b> projects</span><span><b>{len(runs)}</b> agent runs</span>"
         f"<span><b>{sum(1 for r in runs if r['counted'] == 'failed')}</b> failed</span><span><b>{sum(1 for r in runs if r['counted'] == 'paused')}</b> planned pauses</span><span><b>{cost:.2f}</b> USD at list price</span>"
         + (f"<span><b>{n_unknown}</b> runs with unknown cost</span>" if n_unknown else "")
         + f"<span><b>{n_fc}</b> forecasts</span>{oversee_line(con)}<span>{E(getattr(pack, 'BANNER', ''))}</span></div></div>"]

    H.append(f"<section class='need' id='need'><h2>Needs you ({len(queue)})</h2>")
    if not queue:
        H.append("<div class='mono'>Nothing.</div>")
    for who, short, full in queue:
        H.append(f"<details><summary><b>{E(who)}</b>: {E(short)}</summary><p>{E(full)}</p></details>")
    H.append("</section>")

    H.append("<section><div class='legend2'><span><b style='background:var(--accent)'></b>done</span><span><b style='background:repeating-linear-gradient(45deg,var(--accent) 0 4px,var(--accent-soft) 4px 8px)'></b>working</span><span><b style='background:var(--ok)'></b>gate open</span>"
             "<span><b style='background:var(--gate)'></b>waits for you</span><span><b style='background:var(--warn)'></b>revise</span>"
             "<span>Click a project for details.</span></div></section>")
    H.append("<section style='display:grid;gap:12px'>")
    for p in projects:
        cls, line, g, verdict = project_state(con, pack, p, tasks)
        cur = stage_keys.index(p["stage"]) if p["stage"] in stage_keys else 0
        track = []
        for i, name in enumerate(labels):
            c = "past" if i < cur else ("cur s-" + cls) if i == cur else ""
            track.append(f"<div class='st {c}' title='{i} {name}'><i></i><span>{i} {name}</span></div>")
        H.append(f"<details class='proj'><summary><div class='top'><span class='title'>{E(p['title'])}</span>"
                 f"<span class='mono'>{E(p['mode'])}</span><span class='more'>details</span></div>"
                 f"<div class='track'>{''.join(track)}</div><div class='line'>{E(line)}</div></summary><div class='det'>")
        if not g["ok"] and g["missing"]:
            H.append("<details class='sub'><summary>What the gate still needs</summary><ul>" + "".join(f"<li>{E(m)}</li>" for m in g["missing"]) + "</ul></details>")
        if verdict:
            maj = [f for f in verdict.get("findings", []) if f.get("severity") in ("critical", "major")]
            H.append(f"<details class='sub'><summary>Last verdict: {verdict['verdict']} by the {E(verdict.get("role", "reviewer"))}, {len(maj)} major findings</summary><ul>"
                     + "".join(f"<li><b>{E(f.get('item') or f.get('card') or '')} {E(f['severity'])}</b>: {E(f['issue'])}<br><span class='mono'>fix: {E(f.get('fix', ''))}</span></li>" for f in maj) + "</ul></details>")
        for summ, inner in (pack.detail_sections(con, p) if hasattr(pack, "detail_sections") else []):
            H.append(f"<details class='sub'><summary>{E(summ)}</summary>{inner}</details>")
        mt = [t for t in tasks if t["project"] == p["id"]]
        H.append(f"<details class='sub'><summary>Tasks ({len(mt)})</summary><div class='box'><table><thead><tr><th>#</th><th>Type</th><th>Status</th><th>Note</th></tr></thead><tbody>"
                 + "".join(f"<tr><td class='n'>{t['id']}</td><td>{E(t['type'])}</td><td>{pill(t['status'])}</td><td>{E((t['note'] or '')[:160])}</td></tr>" for t in mt)
                 + "</tbody></table></div></details>")
        mr = con.execute(f"SELECT u.*, {db.outcome_sql()} AS counted FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? ORDER BY u.started DESC", (p["id"],)).fetchall()
        H.append(f"<details class='sub'><summary>Runs ({len(mr)}, {sum(r['cost_usd'] or 0 for r in mr):.2f} USD)</summary><div class='box'><table><thead><tr><th>Role</th><th>Outcome</th><th>Turns</th><th>USD</th></tr></thead><tbody>"
                 + "".join(f"<tr><td>{E(r['role'])}</td><td>{pill(r['counted'] or 'running')}</td><td class='n'>{r['turns'] or ''}</td><td class='n'>{(r['cost_usd'] or 0):.2f}</td></tr>" for r in mr)
                 + "</tbody></table></div></details>")
        H.append("</div></details>")
    H.append("</section>")

    roles = con.execute("SELECT role, SUM(cost_usd) c, COUNT(*) n FROM runs GROUP BY role ORDER BY c DESC").fetchall()
    mx = max([r["c"] or 0 for r in roles] or [1]) or 1
    H.append("<details class='sub'><summary>Cost by role</summary><div class='bars' style='margin-top:8px'>")
    for r in roles:
        H.append(f"<div class='br'><span>{E(r['role'])} ({r['n']})</span><div class='t' style='width:{100 * (r['c'] or 0) / mx:.1f}%'></div><span class='v'>{(r['c'] or 0):.2f}</span></div>")
    H.append("</div><div class='mono' style='margin-top:6px'>USD at list price from the run JSON. Runs in brackets.</div></details>")
    H.append("<div class='mono'>Generated from the ledger by factory/core/dashboard.py. Snapshot, not live. The Needs you list is live when the page runs on claude.ai.</div></main>" + (SCRIPT if interactive else "") + "</body></html>")
    return "\n".join(H)
