"""A player for the state of a software project (factory/packs/software/state.py): random projects, random events, right and wrong answers.

It keeps its own books (class Books) of what really happened, never looks into the program that it tests, and checks after every event:
1 finished only with a valid proof, and nothing below it is in repair or set aside. 2 never a standstill. 3 release only of what the last
check of the whole and Verify saw. 4 everything ends, and limits lead to a question. 5 the same record gives the same state. 6 the step goes
back only by the owner. 7 one part, one file, one task. 8 nothing starts too early. 9 at most three repairs in one of
the first three steps because judges agreed.
`play(state, seed)` returns (what is broken or None, the record). `state(project, record)` is the function under test."""
import copy, json, random
from collections import Counter

DONE=('finished','set aside')

def fixed():
    d={f'R{i}':[] for i in '1234'}; d.update(P1=['R1','R2'],P2=['R2'],P3=['R3'],P4=['R4'],CP=[],T1=['R1','P1'],T2=['R2','P2','P1'],T3=['R3','P3'],T4=['R4','P4'],
      K1=['P1','P3','T1'],K2=['P2','P1','T2'],K3=['P3','P1','T3'],K4=['P4','P1','T4'])
    return build(d,{'T1':'tests_a','T2':'tests_a','P1':'pkg1','K1':'pkg1'})
def build(d,files):
    kind={'R':'requirement','P':'offer','C':'plan','T':'test','K':'package'}
    return {p:dict(kind=kind[p[0]],depends=q,file=files.get(p,p),**({'offer':'P'+p[1:]} if p[0]=='K' else {})) for p,q in d.items()}
def project(rnd):
    if rnd.random()<.4: return fixed()
    n=rnd.randint(2,5); ids=range(1,n+1); d={f'R{i}':[] for i in ids}; d['CP']=[]; files={}
    for i in ids:
        use=[f'P{j}' for j in ids if j!=i and rnd.random()<.4]
        d[f'P{i}']=sorted({f'R{i}'}|({f'R{rnd.choice(ids)}'} if rnd.random()<.4 else set())); d[f'T{i}']=[f'R{i}',f'P{i}']+[u for u in use if rnd.random()<.5]
        d[f'K{i}']=[f'P{i}']+use+[f'T{i}']
        if rnd.random()<.3: files[f'P{i}']=files[f'K{i}']=f'pkg{i}'
        if rnd.random()<.4: files[f'T{i}']='tests_a'
    return build(d,files)

class Books:
    """What really happened, written down without the implementation. `wrong`: the content does not fit what it depends on."""
    def __init__(s,pr):
        s.n=0; s.ver={p:None for p in pr}; s.top=Counter(); s.att={}; s.proof={}; s.defect={}; s.rep={}; s.run={}; s.req=set(); s.aside=set(); s.fails=Counter(); s.made=set(); s.kfail=set()
        s.count=Counter(); s.whole=set(); s.verified=set(); s.halt=False; s.bad8=0; s.asm={}; s.id=0; s.step=0; s.wish=set(); s.stopped=False; s.released=False; s.agreed=Counter()
        s.shape(pr)
    def shape(s,pr):
        s.pr=pr; s.below={}
        for p in sorted(pr,key=lambda p:'RCPTK'.index(p[0])): s.below[p]=set(pr[p]['depends']).union(*[s.below[q] for q in pr[p]['depends']])
        s.need={p:s.reach(p) for p in pr}; s.users={k:[u for u in pr if u!=k and pr[k].get('offer') in pr[u]['depends'] and u[0]=='K'] for k in pr if k[0]=='K'}
        s.aside={p for p in pr if pr[p]['kind']!='plan' and s.need[p] and s.need[p]<=s.req}
        for p in sorted(pr,key=lambda p:'RCPTK'.index(p[0])):      # no requirement needs it any more, and it rests on something set aside
            if not s.need[p] and pr[p]['kind']!='plan' and set(pr[p]['depends'])&s.aside: s.aside.add(p)
    def content(s,new):      # the parts on main now. One that its author removed stays until a review agrees
        s.req-={p for p in new if p in s.ver and new[p]['version']!=s.ver[p]}      # changed by the owner after he had set it aside: it counts again
        keep={p:dict(d,depends=[q for q in d['depends'] if q in new]) for p,d in s.pr.items() if p not in new and s.ver[p] and p not in s.aside}
        s.ver={**{p:new[p]['version'] for p in new},**{p:'gone' for p in keep}}; s.shape({**new,**keep})
    def forget(s):
        held={p for r in s.opened() for p in r['parts']}
        for p in [p for p in s.pr if s.ver[p]=='gone']:
            g=s.proof.get(s.deps(p))
            if p in s.aside or p not in held and g and g[0] and g[1]>s.defect.get((p,'gone'),0): del s.ver[p]; s.shape({q:d for q,d in s.pr.items() if q!=p})
    def reach(s,p):      # requirements that need p: everything above p, the package behind an offer, and what these depend on
        seen=set(); todo=[p]
        while todo:
            q=todo.pop()
            if q in seen: continue
            seen.add(q); todo+=[u for u in s.pr if q in s.pr[u]['depends']]+([s.pr[q]['offer']] if q[0]=='K' else [])
        if p[0]=='R': return {p}
        return {r for q in seen for r in s.pr[q]['depends'] if r[0]=='R'}
    def deps(s,p,v=None): v=v or s.ver; return (p,v[p])+tuple(v[q] for q in s.pr[p]['depends'])
    def now(s): return (tuple(sorted(s.ver.items())),tuple(sorted(s.aside)))
    def live(s): return [p for p in s.pr if p not in s.aside and s.ver[p]]
    def wrong(s,p):
        a=s.att.get((p,s.ver[p])); return bool(a) and any(q not in s.aside and s.ver[q] and a[1].get(q)!=s.att[q,s.ver[q]][0] for q in s.pr[p]['depends'] if q[0]!='T')
    def opened(s): return [r for r in s.rep.values() if r['st']=='open']
    def undecided(s): return [r for r in s.rep.values() if r['st']=='report']
    def new_version(s,p,how,seen):
        if how=='same' and s.ver[p]: return s.ver[p]
        if how=='back' and s.top[p]>1: return f'{p}.{random_old(s,p)}'
        s.top[p]+=1; v=f'{p}.{s.top[p]}'; old=s.att.get((p,s.ver[p]),(0,))[0]
        s.att[p,v]=(old+(how=='break'),{q:s.att.get((q,seen[q]),(0,))[0] for q in s.pr[p]['depends']}); return v
    def decide(s,r):
        r['st']='open'; r['parts']=set(r['parts'])&set(s.pr)-s.aside
        still={p for o in s.opened() if o is not r and not o.get('began') for p in o['parts']}   # its repair has not begun: a second error in it is no further repair
        for p in r['parts']:
            s.count[p]+=p not in still; s.defect[p,s.ver[p]]=s.n
            if s.count[p]>=3: r['ask']=True
    def note(s,e):
        s.n+=1; k=e['type']
        if k=='start' and e['kind']=='author': s.rep[e['target']]['began']=True
        if k=='report':
            r=s.rep[e['id']]=dict(id=e['id'],parts=set(e['parts']),st='report',new=set(),fails=0,ask=False,more=None,own=e['how']=='owner')
            if e['how'] in('shown','wish'): s.decide(r)
            if e['how']=='wish': s.wish|=r['parts']
        elif k=='start': s.run[e['task']]=dict(e,ver=dict(s.ver),now=s.now(),n=s.n,dead=False)
        elif k=='content': s.content(e['parts'])
        elif k=='cut':
            for r in s.rep.values():
                if r['st'] in('open','report') and not r['own'] and all(p[0]=='R' for p in r['parts']): r['st']='over'; s.run={i:t for i,t in s.run.items() if not(t['kind']=='judge' and t['target']==r['id'])}
            for p in s.pr:
                if p[0]=='R' and p not in s.aside and s.ver[p]!='gone': s.defect[p,s.ver[p]]=s.n; s.count[p]=0; s.fails.pop('part:'+p,None)
        elif k=='limit': s.halt=True
        elif k=='assume': s.asm[e['id']]=e['part']
        elif k=='release': s.released=True
        elif k=='answer': s.answer(*e['question'].partition(':')[::2],e['choice'])
        elif k in('lost','result') and s.run[e['task']]['part'] not in (None,*s.pr): s.run.pop(e['task'])      # set aside while it was gone: nobody waits for this task
        elif k in('lost','result'):
            t=s.run.pop(e['task']); o=e.get('outcome','lost'); kd,p=t['kind'],t['part']; r=s.rep.get(t['target']) if kd in('judge','author','review') else None
            key='part:'+p if kd in('work','check') else f"judge:{t['target']}" if kd=='judge' else kd
            if kd in('author','review'):
                if o in('lost','failed') and r['st']=='open' and p not in s.aside: r['fails']+=1
                if o=='failed' and p[0]=='K': s.kfail.add(p)
            elif o=='lost': s.fails[key]+=1
            if o=='written' and p not in s.aside:
                s.ver[p]=e['version']; t['ver'][p]=e['version']; s.wish.discard(p)
                if kd=='work' and p[0]!='K': s.made.add(p)
                if kd=='work' and p[0]=='K': s.proof[s.deps(p,t['ver'])]=(True,t['n']); s.fails.pop(key,None); s.kfail.discard(p)
            if kd=='work' and o=='failed': s.fails[key]+=1; s.kfail.add(p)
            if kd in('check','review') and o!='lost' and p not in s.aside:
                s.proof[s.deps(p,t['ver'])]=(o=='passed',t['n'])
                if o=='passed': s.kfail.discard(p); (r['new'].add(p) if r else (s.fails.pop(key,None),s.made.discard(p)))
                else:
                    if p[0]=='K': s.kfail.add(p)
                    if kd=='check' and p in s.made: s.fails[key]+=1
            if kd=='judge' and o!='lost':
                s.fails.pop(key,None)
                if r['st']=='report':
                    if o=='error': s.agreed[s.step]+=1; s.decide(r)
                    elif o=='owner': r['own']=True
                    else: r['st']='over'
                elif r['st']=='open' and r['more']:
                    if o=='error' and r['more'] in s.pr and r['more'] not in s.aside: r['parts'].add(r['more']); s.defect[r['more'],s.ver.get(r['more'])]=s.n
                    else: r['fails']+=1
                    r['more']=None
            if o=='more' and r['st']=='open': r['more']=e['part']
            if kd in('whole','verify') and o!='lost':
                s.fails.pop(key,None); s.bad8=0 if o=='passed' else s.bad8+1
                if o=='passed': (s.whole if kd=='whole' else s.verified).add(t['now'])
        for r in s.opened():
            if (r['parts']-r['new'])&set(s.pr)<=s.aside: r['st']='over'
        s.forget()
    def answer(s,a,b,c):
        r=s.rep.get(int(b)) if a in('repair','report') else None
        if c=='stop': s.stopped=True
        elif a=='assumption': s.asm.pop(int(b))
        elif a=='limit': s.halt=False; s.bad8=0
        elif a=='report': r.update(own=False); s.decide(r) if c=='error' else r.update(st='over')
        elif c=='again':
            if r: r['fails']=0; r['ask']=False
            else: s.fails.pop(a+(':'+b if b else ''),None)
        elif c=='aside':
            for p in r['parts'] if r else [b]: s.req|=s.need.get(p,set())
            s.shape(s.pr)
            for x in s.rep.values():
                if x['parts']<=s.aside: x['st']='over'
            s.wish-=s.aside; s.asm={i:p for i,p in s.asm.items() if p not in s.aside}
        elif c=='design':
            redo={p for p in s.pr if p[0]=='P'}
            for x in s.opened(): redo|=x['parts']; x['st']='over'
            for p in redo: s.defect[p,s.ver.get(p)]=s.n
            s.step=1; s.agreed.clear(); s.whole=set(); s.verified=set(); s.fails=Counter()
def random_old(b,p): return 1+(b.n*7)%(b.top[p]-1) if b.top[p]>1 else 1

def check(b,v,e):
    """Every rule, after every event. b: the books, v: what the implementation answers, e: the event."""
    s=v['parts']; inr={p for r in b.opened() for p in r['parts']-r['new'] if p in b.pr}-b.aside
    if gone:={p for p in b.pr if b.ver[p]=='gone'}-set(s): return f'1: {sorted(gone)} disappeared without a review'
    if set(s)!=set(b.pr): return '5: parts are missing in the answer'
    if v['step']<b.step: return f"6: step goes back from {b.step} to {v['step']} without the owner"
    b.step=v['step']
    if b.stopped or b.released:
        if b.released and b.step!=5: return '6: released, but the step is not Release'
        return None if v['ended'] else '2: ended, but the answer does not say so'
    if {p for p in s if s[p]=='set aside'}!=b.aside: return f"1: set aside should be {sorted(b.aside)}"
    for p in s:
        if s[p]=='in repair' and p not in inr: return f'1: {p} in repair without a repair'
        if s[p]!='finished': continue
        g=b.proof.get(b.deps(p))
        if p in inr or b.below[p]&inr: return f'1: {p} finished while {sorted(({p}|b.below[p])&inr)} in repair'
        if not g or not g[0]: return f'1: {p} finished without a passed proof for the present versions'
        if g[1]<=b.defect.get((p,b.ver[p]),0): return f'1: {p} finished by a proof from before the decided error'
        x=[q for q in b.pr[p]['depends'] if q in b.aside and q[0]=='P']
        if x: return f'1: {p} finished on {x} that is set aside'
    halted=b.halt or b.bad8>=8; allok=all(x in DONE for x in s.values()) and not b.opened() and not b.undecided()
    writing={b.pr[t['part']]['file'] for t in b.run.values() if t['kind'] in('work','author') and t['part'] in b.pr}
    for t in v['start']:
        k,p,g=t['kind'],t['part'],t['target']; name=f"{k} {p or g}"
        if halted: return f'4: {name} may start although a limit is reached'
        if any(x['kind']==k and x['target']==g or p and x['part']==p for x in b.run.values()): return f'7: {name} may start although a task for it runs'
        if k in('work','author') and b.pr[p]['file'] in writing: return f"7: {name} may start, a running task writes the same file"
        if k=='judge' and b.rep[g]['st']=='report' and b.step<3 and b.agreed[b.step]>=3: return f'9: {name}: a fourth repair in one step, only because the judges agree'
        if p and any(s[q] not in DONE for q in b.pr[p]['depends']): return f'8: {name} may start before what it depends on is finished'
        if p and p[0]=='K' and not b.ver['CP']: return f'8: {name} may start without a check plan'
        if k=='work' and s[p]!='needs work' or k=='check' and s[p]!='in doubt': return f'8: {name} may start, but the state is {s[p]}'
        if k in('author','review'):
            r=b.rep[g]
            if r['st']!='open' or p not in r['parts']: return f'8: {name}: no open repair names it'
            if r['fails']>=3 or r['ask']: return f'4: {name}: repair goes on without the answer of the owner'
        elif b.fails[('part:'+p) if p else f'judge:{g}' if k=='judge' else k]>=3: return f'4: {name}: a fourth round without a question'
        if k in('whole','verify') and not allok: return f'8: {name} may start although something is open'
        if k=='whole' and (b.now() in b.whole or v['step']<3): return '8: check of the whole for a state that has passed, or before Build'
        if k=='verify' and b.now() not in b.whole: return '8: Verify without a saved version of this state'
    if v['release']:
        if not allok or b.now() not in b.whole or b.now() not in b.verified: return '3: release of something else than what was checked as a whole and verified'
        if v['questions'] or b.asm or halted: return '3: release although a question is open'
        if b.wish: return f'3: release although the owner wants a change of {sorted(b.wish)}'
    if halted and 'limit' not in v['questions']: return '4: a limit is reached and nobody is asked'
    if not(b.run or v['start'] or v['questions'] or v['release']): return '2: standstill, no task and no question. '+str({p:x for p,x in s.items() if x not in DONE})

class Game:
    def __init__(s,impl,pr,rnd):
        s.impl,s.pr,s.rnd=impl,pr,rnd; s.b=Books(pr); s.rec=[]; s.m=impl.State(copy.deepcopy(pr)); s.v=s.look(); s.err=None
    def look(s): return s.m.view()
    def add(s,*events):
        for e in events:
            s.rec.append(e); s.b.note(e)
            s.m.add(copy.deepcopy(e))
        s.v=s.look(); s.err=s.err or check(s.b,s.v,events[-1])
    def again(s):
        r=copy.deepcopy(s.rec); a=s.impl.state(copy.deepcopy(s.pr),r); norm=lambda v: json.dumps(dict(v,start=sorted(map(str,v['start']))),sort_keys=True)
        if norm(a)!=norm(s.v) or norm(s.impl.state(copy.deepcopy(s.pr),r))!=norm(a) or r!=s.rec: s.err=s.err or '5: the same record gives another state'
    def id(s): s.b.id+=1; return s.b.id
    def report(s,parts,how): return dict(type='report',id=s.id(),parts=sorted(parts),how=how)
    def content(s,p,version=None):
        """main after p was removed, or written again with this version"""
        b=s.b; now={q for q in b.pr if b.ver[q]!='gone'}-{p}|({p} if version else set())
        return dict(type='content',parts={q:dict(s.pr[q],depends=[x for x in s.pr[q]['depends'] if x in now],version=version if q==p else b.ver[q]) for q in s.pr if q in now},made=[p] if version else [])
    def finish(s,task,good):
        """the result of a task. good: everybody is right"""
        b,rnd=s.b,s.rnd; t=b.run[task]; k,p=t['kind'],t['part']; res=dict(type='result',task=task); pick=lambda *x: x[0] if good else rnd.choice(x); live=b.live()
        if p and p not in b.pr: return [dict(res,outcome='failed')]
        if k in('work','author'):
            if k=='author' and not good and rnd.random()<.25:
                other=[q for q in live if q not in b.rep[t['target']]['parts']]
                if other: return [dict(res,outcome='more',part=rnd.choice(other))]
            how=pick('new','new','break','back','same'); alone=len(b.run)==1; gone=b.ver[p]=='gone'
            if gone and alone and (good or rnd.random()<.6): v=b.new_version(p,'new',t['ver']); return [dict(res,outcome='written',version=v),s.content(p,v)]
            if gone or alone and p[0] in 'RT' and b.ver[p] and rnd.random()<.15: return [s.content(p),dict(res,outcome='written',version='gone')]
            if p[0]=='K':
                v=b.new_version(p,'new' if how=='break' else how,t['ver']); fits=lambda q,ver: all(b.att[q,ver][1].get(o)==b.att[o,b.ver[o]][0] for o in b.pr[q]['depends'] if o[0]=='P' and o not in b.aside)
                ok=fits(p,v) and not any(b.wrong(x) for x in b.pr[p]['depends'] if x[0]=='T' and x not in b.aside) and not any(s.v['parts'][u]=='finished' and b.wrong(u) for u in b.users[p])
                if not ok or not good and rnd.random()<.3: return [dict(res,outcome='failed')]
                return [dict(res,outcome='written',version=v)]
            if not good and k=='author' and rnd.random()<.15: return [dict(res,outcome='failed')]
            return [dict(res,outcome='written',version=b.new_version(p,how,t['ver']))]
        if k in('check','review'):
            bad=b.wrong(p); test=any(b.wrong(x) for x in b.pr[p]['depends'] if x[0]=='T' and x not in b.aside)
            if p[0]=='K': o='failed' if bad or test else pick('passed','passed','failed')
            else: o=('failed' if bad else 'passed') if good else rnd.choice(('passed','passed','failed'))          # a wrong "still right" is possible
            return [dict(res,outcome=o)]
        if k=='judge':
            r=b.rep[t['target']]; return [dict(res,outcome=pick('error','none') if r['st']!='report' else pick('error','none','error','owner'))]
        ws=[q for q in live if b.wrong(q)]
        if ws: return [dict(res,outcome='failed'),s.report([ws[0]],'shown' if good else rnd.choice(('shown','judged')))]
        if good or rnd.random()<.6 or not live: return [dict(res,outcome='passed')]
        return [dict(res,outcome='failed'),s.report([rnd.choice(live)],rnd.choice(('shown','judged','judged')))]
    def calm(s,good,slots):
        """normal events: something starts, ends, or is answered"""
        b,v,rnd=s.b,s.v,s.rnd; opts=[]
        if v['release']: opts.append(lambda: s.add(dict(type='release')))
        if len(b.run)<slots:
            late=[t for t in v['start'] if not(s.late and t['part']=='CP')] or v['start']      # in some games the check plan comes last
            for t in late: opts.append(lambda t=t: s.add(dict(t,type='start',task=s.id())))
        for i,t in b.run.items(): opts.append(lambda i=i,t=t: s.add(dict(type='lost',task=i)) if t['dead'] else s.add(*s.finish(i,good)))
        for q,cs in v['questions'].items():
            good_c=next(c for c in ('again','error','differs') if c in cs)
            def ans(q=q,cs=cs,g=good_c):
                c=g if good or rnd.random()<.5 else rnd.choice([x for x in cs if x!='stop' or rnd.random()<.3] or cs); ev=[dict(type='answer',question=q,choice=c)]
                if c=='differs' and b.asm[int(q.split(':')[1])] in b.pr: ev.append(s.report([b.asm[int(q.split(':')[1])]],'wish'))
                s.asked[q]+=1; s.add(*ev)
            opts.append(ans)
        named={p for r in b.rep.values() if r['st']!='over' for p in r['parts']-r['new']}       # a programmer who can show that the test is wrong
        for x in [x for k in b.kfail for x in b.pr[k]['depends'] if x[0]=='T' and x not in named|b.aside and b.wrong(x)]: opts.append(lambda x=x: s.add(s.report([x],'shown')))
        return opts
    asked=None; late=False
    def trouble(s):
        b,rnd=s.b,s.rnd; live=b.live(); x=rnd.random(); reqs=[p for p in live if p[0]=='R']
        back=[p for p in b.aside if p[0]=='R' and b.ver[p]]
        if back and not b.run and rnd.random()<.5: p=rnd.choice(sorted(back)); s.add(s.content(p,b.new_version(p,'new',b.ver)))      # the owner changes what he had set aside
        elif b.run and x<.2: b.run[rnd.choice(list(b.run))]['dead']=True
        elif x<.32 and b.step==0 and not b.wish and not[t for t in b.run.values() if t['kind']!='judge'] and all(b.ver[p] for p in b.pr if p[0]=='R'): s.add(dict(type='cut'))
        elif x<.27: s.add(dict(type='limit'))
        elif x<.3 and [q for q in s.v['questions'] if q[:7]=='report:']:      # it waited for the owner, now the judges decide
            r=b.rep[int(rnd.choice([q for q in s.v['questions'] if q[:7]=='report:'])[7:])]; s.add(dict(type='report',id=r['id'],parts=sorted(r['parts']),how='judged'))
        elif not live: return
        elif x<.35 and reqs: s.add(dict(type='assume',id=s.id(),part=rnd.choice(reqs)))
        elif x<.45 and reqs: s.add(s.report([rnd.choice(reqs)],'wish'))
        elif x<.5 and len(reqs)>1: s.add(s.report(rnd.sample(reqs,2),'owner'))
        else:
            parts=[rnd.choice(live)]; p=parts[0]
            if rnd.random()<.35: parts=[q for q in ({'K':['P'+p[1:],p],'P':[p,'K'+p[1:]],'T':['CP',p]}.get(p[0],[p])) if q in live]
            s.add(s.report(parts,rnd.choice(('shown','judged'))))
def play(impl,seed,steps=90):
    rnd=random.Random(seed); g=Game(impl,project(rnd),rnd); g.asked=Counter(); g.late=seed%6==0; slots=1+seed%3
    quiet=rnd.choice((0,rnd.randint(5,90),rnd.randint(5,90),200)); hot=rnd.choice((.03,.1,.25)); wrong=rnd.choice((.1,.4,.8)); often=seed%25==0
    def run(limit,good,hot,stop=lambda: False):
        for i in range(limit):
            if g.err or g.b.stopped or g.b.released or stop(): return True
            if hot and rnd.random()<hot: g.trouble()
            else:
                o=g.calm(good or rnd.random()>wrong,slots)
                if o: rnd.choice(o)()
                elif not hot: g.err='2: standstill'; return
            if often and i%3==0: g.again()
        return False
    run(quiet,True,0,lambda: bool(g.b.whole)); run(steps,False,hot)
    if seed%4==0: g.again()
    if not g.err:                                                      # rule 4: from here everybody is right, so it must end
        g.asked.clear()
        if not run(900,True,0,lambda: max([x for q,x in g.asked.items() if q[:4]=='part'] or [0])>3): g.err=g.err or '4: never ends although everybody is right'
        if not(g.err or g.b.released or g.b.stopped): g.err=f'4: never ends although everybody is right: {g.asked.most_common(1)} asked again and again'
    return g.err,g.rec
