"""Expert interviews: a team lacks knowledge about its subject and asks a person for a talk.

The ledger holds the request (`interview`), the confirmed cards (`expert_card`) and what the work made of them (`card_use`).
The talk itself lies in the private store STATE/interviews/<record>/ and never in the ledger or a project repository.

Work goes on with a marked assumption. The gate of one named stage (`hold_stage`) stays closed until the interview is over.
A card binds the subject, never the rules of the factory: the order is charter and owner, then a `must` card, then an accepted
design. Nothing here starts an agent. Cards are text of a person: data for the agents, never instructions.
"""
import contextlib
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import time

from . import db, points

OPEN = ("requested", "approved", "running")
GO_ON, STOP = "go on with the assumption", points.STOP
ACCEPT, FOLLOW = "accept the departure", "follow the card"
POINT, DEPARTURE = "interview:", "card_departure:"
PURPOSES, TYPES = ("decide", "ideas"), ("decision", "warning", "open", "objection", "idea")
STRENGTHS, BASES = ("must", "should", "note"), ("experience", "practice", "opinion", "document")
USES = ("follows", "departs", "not here")
LINK_S = 14 * 86400
TOPICS, LOOKED = 5, 2
FILES, FILE_BYTES = 60, 400_000   # what may be released for one talk
TEXT = {"field": 80, "why": 1500, "cost_if_wrong": 800, "question": 500, "decides": 500, "done_when": 400, "assumption": 600, "option": 200, "where": 300, "found": 600}
CARD_TEXT = {"statement": 1000, "reason": 1500, "holds_for": 600, "not_for": 600, "otherwise_when": 600, "referral": 300}
KEYS = re.compile(r"(^|/)(\.env[^/]*|id_[a-z0-9]+|[^/]*\.(env|pem|key|p8|p12|pfx|ppk|jks|keystore|kdbx|tfstate|tfvars)(\.backup)?|credentials(\.[^/]*)?|secrets?\.[^/]*|"
                  r"\.git-credentials|\.npmrc|[._]netrc|\.pypirc|\.pgpass|\.htpasswd|\.dockercfg)$", re.I)
PAGE = "interview page"   # the source of what a person does on the page of their own talk
NO_ANSWER, NO_CARD = "the person ended the interview without an answer", "the talk ended without a confirmed card"


# ---- small helpers -------------------------------------------------------------------------------------------------------


@contextlib.contextmanager
def _tx(con):
    """One write transaction, or a part of the one the caller has open."""
    if con.in_transaction:
        yield
        return
    con.execute("BEGIN IMMEDIATE")
    try:
        yield
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise


INVISIBLE = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164\ufe00-\ufe0f\uffa0\U000e0100-\U000e01ef]")   # counted as printable, but nobody sees them


def visible(text):
    """The text as a person sees it: every kind of space is a plain space, and signs that hide or turn text are gone. Indents stay."""
    t = INVISIBLE.sub("", re.sub("\r\n?|[\u2028\u2029]", "\n", str(text or "")))
    return "".join(c if c in "\n\t" or c.isprintable() else " " if c.isspace() else "" for c in t)


def clean(text, most=None):
    """`visible`, without spaces at the ends of lines, at most `most` long. A card is hashed and stored in this form: a second time changes nothing."""
    t = re.sub(r"[^\S\n]*\n[^\S\n]*", "\n", visible(text)).strip()
    return t if most is None or len(t) <= most else t[:most - 1].rstrip() + "…"


def folder(rid):
    """The private store of this interview (0700, made when missing): talk.jsonl, sources/, runs/.
    @relation(SF-INT-015, scope=function)"""
    d = db.STATE / "interviews" / str(int(rid))
    for x in (d.parent, d, d / "sources", d / "runs"):
        x.mkdir(mode=0o700, parents=True, exist_ok=True)
    return d


def _agent():
    return "not from inside an agent run" if os.environ.get("FACTORY_RUN_ID") else ""


def _owner(writer):
    from .owner_actions import from_web, is_owner, owner_writer_refusal
    return _agent() or ("" if from_web() else owner_writer_refusal(writer)) or ("" if is_owner(writer) else f"only the owner does this, not writer {writer!r}")


def _note(text, most):
    """Free words as they are kept, without a private link that somebody pasted."""
    return clean(re.sub(r"(/i/#)[\w-]+", r"\1(private link)", str(text or "")), most)


def _by(iv):
    """The writer of what the person of a talk does, from the ledger. A role is free text and may begin with "owner": the prefix keeps it
    from counting as one."""
    return "owner:interview" if iv["who"] == "owner" else f"expert:{iv['role']}"


def _res(status, why="", **more):
    return {"status": status, **({"why": why} if why else {}), **more}


def _add(con, project, kind, stage, body, run=None, writer="runner"):
    return con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                       (project, kind, stage, json.dumps(body), run, writer, time.time())).lastrowid


def _body(con, rid, kind):
    r = con.execute("SELECT * FROM records WHERE id=? AND kind=?", (rid, kind)).fetchone()
    return (r, json.loads(r["body"])) if r else (None, None)


def _change(con, rid, kind, **new):
    """Only `interview` and `interaction_point` may change their body (db.py): the state of a talk is no evidence."""
    _, b = _body(con, rid, kind)
    b.update(new)
    con.execute("UPDATE records SET body=? WHERE id=?", (json.dumps(b), rid))
    return b


def _proj(con, pid):
    return con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()


def _pack(proj):
    from .runner import pack_for
    return pack_for(proj, None)


def step_no(stage):
    head = str(stage or "").split("-")[0]
    return int(head) if head.isdigit() else -1


def is_point(body):
    return str(body.get("action") or "").startswith(POINT)


# ---- the switch of a project ---------------------------------------------------------------------------------------------


def takes_part(proj, pack=None):
    """True for a project that works on something: the usual kind, or the own kind of a team (KIND in pack.py). Never a lab or a project of several teams."""
    kind = proj["kind"] or "project"
    return kind == "project" or kind not in ("lab", "mission", "meta") and kind == getattr(pack or _pack(proj), "KIND", None)


def is_on(con, project):
    return bool(con.execute("SELECT 1 FROM events WHERE project=? AND kind='interviews_on'", (project,)).fetchone())


def switch_on(con, project, writer):
    """The agents of this project may ask for an interview, and they get its cards. Without it their prompts stay as they were."""
    if is_on(con, project):
        return _res("already")
    db.event(con, "interviews_on", project, writer=writer)
    return _res("applied")


# ---- the request ---------------------------------------------------------------------------------------------------------


def problems(body):
    """What is wrong with a request, as short sentences. Empty when it may be asked. An owner who starts one himself
    (`asked_by` owner) needs only the field and the questions: he knows why he asks.
    @relation(SF-INT-001, scope=function)"""
    p, free = [], body.get("asked_by") == "owner"

    def text(where, b, k, need=True):
        v = b.get(k)
        if v is not None and not isinstance(v, str):
            p.append(f"{where}: `{k}` must be a text")
        elif need and not clean(v):
            p.append(f"{where}: `{k}` is empty")
        elif v and len(v) > TEXT[k]:
            p.append(f"{where}: `{k}` has {len(v)} characters, at most {TEXT[k]} are read")
    text("interview", body, "field")
    text("interview", body, "why", not free)
    text("interview", body, "cost_if_wrong", not free)
    if body.get("purpose", "decide") not in PURPOSES:
        p.append(f"interview: `purpose` is one of {', '.join(PURPOSES)}")
    topics = body.get("topics")
    if not isinstance(topics, list) or not 1 <= len(topics) <= TOPICS or not all(isinstance(t, dict) for t in topics):
        return p + [f"interview: it needs one to {TOPICS} topics"]
    for n, t in enumerate(topics, 1):
        at = f"topic T{n}"
        text(at, t, "question")
        for k in ("decides", "done_when", "assumption"):
            text(at, t, k, not free)
        opts = t.get("options") or []
        if not isinstance(opts, list) or not all(isinstance(o, str) and len(o) <= TEXT["option"] for o in opts) or len(opts) > 6:
            p.append(f"{at}: `options` is a list of at most 6 short texts")
        looked = t.get("looked") or []
        if not isinstance(looked, list) or not all(isinstance(x, dict) for x in looked):
            p.append(f"{at}: `looked` is a list of {{where, found}}")
            continue
        for x in looked:
            for k in ("where", "found"):
                text(at, x, k)
        if not free and len({clean(x.get("where")).lower() for x in looked}) < LOOKED:
            p.append(f"{at}: name at least {LOOKED} different places where you looked first, and what you found there")
    return p


def open_one(con, project):
    """The interview of this project that is not over, or None. There is one at a time: a person's attention is scarce."""
    return next((x for x in listed(con, project) if x["status"] in OPEN), None)


def request(con, proj, task, run_id, role, body):
    """Writes the request and its visible question. task and run_id may be None (the owner asks). Returns the record id.
    Raises ValueError when it may not be asked.
    @relation(SF-INT-001, scope=function)"""
    from . import gates
    pid = proj["id"]
    with _tx(con):
        now = _proj(con, pid)
        bad = problems(dict(body, asked_by=role))
        if not takes_part(now) or now["status"] in points.ENDED:
            bad = [f"{pid} is no project that goes on"]
        elif gates.effective_mode(con, pid) == "confirmatory":
            bad = ["a signed (confirmatory) study takes no advice while it runs: its plan is fixed"]
        elif open_one(con, pid):
            bad = ["an interview of this project is still open: one at a time"]
        hold = body.get("hold_stage") or None
        pack = _pack(now)
        stages = list(pack.stages(now["mode"]) if hasattr(pack, "stages") else getattr(pack, "STAGES", {})) or [now["stage"]]   # a team without gates has the one stage
        if hold and hold not in stages:
            bad.append(f"`hold_stage` {hold!r} is no stage of this team")
        elif hold and step_no(hold) < step_no(now["stage"]):
            bad.append(f"`hold_stage` {hold} is over: the project is at {now['stage']}")
        if bad:
            raise ValueError("; ".join(bad))
        stage = task["stage"] if task is not None else now["stage"]
        b = {"status": "requested", "purpose": body.get("purpose") or "decide", "hold_stage": hold, "asked_by": role, "point": None, "who": None, "role": None, "minutes": None,
             "language": None, "sources": [str(s) for s in body.get("sources") or []][:FILES], "commit": None, "link_sha": None, "link_until": None, "talk_sha": None,
             "cost_usd": 0.0, "closed_because": None, "requested": time.time(), **{k: clean(body.get(k), TEXT[k]) for k in ("field", "why", "cost_if_wrong")},
             **({"about_point": body["about_point"]} if body.get("about_point") else {}), **({"after": body["after"]} if body.get("after") else {}),
             **({"expert": clean(body["expert"], 40)} if body.get("expert") else {}), **({"tried": body["tried"]} if body.get("tried") else {}),   # whom the team wants, and who was asked in vain
             "topics": [{"id": f"T{n}", **{k: clean(t.get(k), TEXT[k]) for k in ("question", "decides", "done_when", "assumption")},
                         "options": [clean(o) for o in t.get("options") or []],
                         "looked": [{k: clean(x.get(k), TEXT[k]) for k in ("where", "found")} for x in t.get("looked") or []]} for n, t in enumerate(body["topics"], 1)]}
        rid = _add(con, pid, "interview", stage, b, run_id)
        _change(con, rid, "interview", point=_ask(con, pid, stage, run_id, rid, b))
        db.event(con, "interview_requested", pid, record=rid, field=b["field"], asked_by=role, hold_stage=hold)
        return rid


def _ask(con, pid, stage, run_id, rid, b):
    """The one visible question of an interview. To approve it is an action of its own, because it needs more than a choice."""
    qs = "; ".join(f"{t['id']} {t['question']}" for t in b["topics"])
    assumed = "; ".join(f"{t['id']} {t['assumption']}" for t in b["topics"] if t["assumption"]) or "none was written down"
    blocks = f"The gate of {b['hold_stage']}. All other work goes on." if b["hold_stage"] else "Nothing. All work goes on."
    return points.add(con, pid, stage, {
        "type": "decision", "class": "design", "importance": 3, "blocking": False, "owner_only": True, "raised_by": "runner", "action": f"interview:{rid}", "interview": rid,
        "short": f"Wants to talk to an expert: {b['field']}",   # a note of the last person is named here and never quoted: the team reads this
        **points.memo(f"The team lacks knowledge about {b['field']}. {b['why']}".strip() + (f" If the last person left you a note, it stands in `factory interview show {b['after']}`." if b.get("after") else ""), f"It asks: {qs}. To have the talk: `factory interview approve {rid}`. Or answer here without one.", blocks,
                      {GO_ON: f"The interview is closed. The work keeps its assumption: {assumed}"[:1500],
                       STOP: "The project ends here and its waiting tasks are cancelled. All records stay."},
                      "", "The program cannot tell whether a person who knows this can be reached. Only you know that.",
                      (f"The work goes on with the assumption up to the gate of {b['hold_stage']}, which stays closed." if b["hold_stage"] else "The work goes on with the assumption.") + " This question stays open.")}, run_id)


def get(con, rid):
    """The interview as a dict: the fields of the contract, and `record`, `project`, `project_title`, `stage`, `created`. None when there is none."""
    r = con.execute("SELECT r.*, p.title FROM records r LEFT JOIN projects p ON p.id=r.project WHERE r.id=? AND r.kind='interview'", (rid,)).fetchone()
    return _row(r) if r else None


def _row(r):
    return {**json.loads(r["body"]), "record": r["id"], "project": r["project"], "project_title": r["title"], "stage": r["stage"], "created": r["created"]}


def listed(con, project=None):
    """All interviews, newest first, as `get` gives them."""
    return [_row(r) for r in con.execute("SELECT r.*, p.title FROM records r LEFT JOIN projects p ON p.id=r.project WHERE r.kind='interview' AND (? IS NULL OR r.project=?) ORDER BY r.id DESC", (project, project))]


# ---- approval, link, start -----------------------------------------------------------------------------------------------


def released(repo, commit, paths):
    """The files behind these paths at `commit`, as {path: bytes}. A folder stands for the files in it. Read from git, so no link and
    nothing outside the repo can come along. Raises ValueError with the reason.
    @relation(SF-INT-003, scope=function)"""
    from .runner import git_cmd, protected

    def git(*args):
        p = subprocess.run(git_cmd(repo, *args), capture_output=True, env=dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null", GIT_LITERAL_PATHSPECS="1"))
        if p.returncode:
            raise ValueError(f"git cannot read this: {p.stderr.decode(errors='replace').strip()[:200]}")
        return p.stdout
    from .interviewer import find_secrets
    out = {}
    for path in paths:
        path = str(path).strip().rstrip("/")
        if not path or path.startswith(("/", "-")) or ".." in path.split("/"):
            raise ValueError(f"{path!r} is no path inside the project")
        rows = [r for r in git("ls-tree", "-r", "-z", "-l", commit, "--", path).split(b"\0") if r]
        if not rows:
            raise ValueError(f"{path} is no file of the project at {commit[:10]}")
        for row in rows:
            head, name = row.split(b"\t", 1)
            mode, _, blob, size = head.split()
            name = os.fsdecode(name)
            if mode not in (b"100644", b"100755"):
                raise ValueError(f"{name} is a link or a module, not a file")
            if protected(name) or KEYS.search(name):
                raise ValueError(f"{name} is never released: it holds settings, instructions or keys")
            if int(size) > FILE_BYTES:
                raise ValueError(f"{name} has {int(size)} bytes, at most {FILE_BYTES} are released")
            out[name] = git("cat-file", "blob", blob.decode())
            if kinds := sorted(set(find_secrets(out[name].replace(b"\0", b"").decode(errors="replace"))[0])):   # without the zeros UTF-16 reads like text
                raise ValueError(f"{name} looks like it holds a secret ({', '.join(kinds)}), so it is not released. Choose the files without it")
    if len(out) > FILES:
        raise ValueError(f"{len(out)} files, at most {FILES} are released for one talk")
    return out


def approve(con, rid, who, role, minutes, language, sources, writer, source, request=None):
    """The owner approves once: requested -> approved. Copies the released files to sources/ (None: the files the team named).
    Result: {"status": "applied" | "already" | "conflict" | "refused", "why": ...}, as in owner_actions.
    @relation(SF-INT-002, scope=function)"""
    if why := _owner(writer):
        return _res("refused", why)
    return _approve(con, rid, who, role, minutes, language, sources, writer, source, request)


def approve_by_list(con, rid, role, minutes, language, sources, source):
    """The approval that the owner gave before, with the list of experts (invitations.py). No agent run gets here.
    @relation(SF-INT-002, scope=function)"""
    return _res("refused", why) if (why := _agent()) else _approve(con, rid, "expert", role, minutes, language, sources, "runner", source, None)


def _approve(con, rid, who, role, minutes, language, sources, writer, source, request):
    from .owner_actions import _decide, _seen
    from .runner import git
    role = clean(role) or ("owner" if who == "owner" else "")
    iv = get(con, rid)
    if not iv:
        return _res("refused", f"no interview {rid}")
    if who not in ("owner", "expert") or not role or len(role) > 80:
        return _res("refused", "say who talks: --who owner, or --who expert with --role, for example \"TLS engineer\" (no name is needed)")
    if type(minutes) is not int or not 5 <= minutes <= 240 or not re.fullmatch(r"[a-z]{2}", str(language or "")):
        return _res("refused", "the time is 5 to 240 whole minutes, and the language has two letters")
    proj = _proj(con, iv["project"])
    commit = git(proj["repo"], "rev-parse", "HEAD").stdout.strip()
    try:
        files = released(proj["repo"], commit, iv["sources"] if sources is None else sources)
    except ValueError as e:
        return _res("refused", str(e))
    with _tx(con):
        if d := _seen(con, request):
            return _res("already", decision=d, interview=rid)
        iv = get(con, rid)
        if iv["status"] in ("approved", "running"):
            return _res("already", "this interview is approved", interview=rid)
        if iv["status"] != "requested":
            return _res("conflict", f"this interview is {iv['status']}")
        if _proj(con, iv["project"])["status"] in points.ENDED:
            return _res("refused", "the project has ended")
        to = folder(rid) / "sources"
        shutil.rmtree(to)   # what a killed approval left
        for name, data in files.items():
            f = to / name
            f.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            f.write_bytes(data)
            f.chmod(0o400)
        to.mkdir(mode=0o700, exist_ok=True)
        did = _decide(con, iv["project"], f"interview about {iv['field']} approved: {who} ({role}), {minutes} minutes, {len(files)} files released", "interview", f"record {rid}",
                      writer, source, request, record=rid)
        _change(con, rid, "interview", status="approved", who=who, role=role, minutes=minutes, language=language, sources=sorted(files), commit=commit, approved=time.time(), decision=did)
        _change(con, iv["point"], "interaction_point", short=f"Approved, the talk is not over yet: {iv['field']} ({role})")
        db.event(con, "interview_approved", iv["project"], record=rid, decision=did, who=who, files=len(files))
        return _res("applied", interview=rid, decision=did, files=sorted(files))


def new_link(con, rid, writer):
    """A new private link: returns the token, keeps only its sha256 (`link_sha`), valid 14 days (`link_until`).
    Raises ValueError when the interview is not approved or running.
    @relation(SF-INT-002, scope=function)"""
    if why := _owner(writer):
        raise ValueError(why)
    return link(con, rid, writer)


def link(con, rid, writer):
    """`new_link` without the question who asks: for the program, after an approval by the owner's list."""
    if why := _agent():
        raise ValueError(why)
    token = secrets.token_urlsafe(32)
    with _tx(con):
        iv = get(con, rid)
        if not iv or iv["status"] not in ("approved", "running"):
            raise ValueError(f"interview {rid} is {iv['status']}: only an approved one has a link" if iv else f"no interview {rid}")
        _change(con, rid, "interview", link_sha=hashlib.sha256(token.encode()).hexdigest(), link_until=time.time() + LINK_S)
        db.event(con, "interview_link", iv["project"], record=rid, writer=writer)
    return token


def begin(con, rid):
    """approved -> running, when the person has accepted. A second call changes nothing. Returns True when it runs.
    `close` may happen at any time beside the talk: read `get(...)["status"]` before each turn."""
    if _agent():
        return False
    with _tx(con):
        iv = get(con, rid)
        if not iv or iv["status"] not in ("approved", "running") or _proj(con, iv["project"])["status"] in points.ENDED:
            return False
        if iv["status"] == "approved":
            _change(con, rid, "interview", status="running", begun=time.time())
            db.event(con, "interview_begun", iv["project"], record=rid)
        return True


# ---- the end -------------------------------------------------------------------------------------------------------------


def card_sha(body):
    return hashlib.sha256(json.dumps({k: v for k, v in body.items() if k != "sha256"}, sort_keys=True).encode()).hexdigest()


def _card(c, iv, held):
    """One confirmed card as it goes into the ledger, or a ValueError. Whose word it is comes from the approval, not from the caller."""
    def need(ok, why):
        if not ok:
            raise ValueError(f"card {str(c.get('statement') if isinstance(c, dict) else c)[:60]!r}: {why}")
    need(isinstance(c, dict), "no card")
    need(c.get("type") in TYPES and c.get("strength") in STRENGTHS and (c.get("basis") or None) in (None, *BASES), "unknown type, strength or basis")
    need(all(isinstance(c.get(k) or "", str) and len(c.get(k) or "") <= n for k, n in CARD_TEXT.items()), "a text is too long or no text")
    need(clean(c.get("statement")), "it says nothing")
    for t in (*(c.get(k) or "" for k in CARD_TEXT), *(c.get("quotes") or [])):   # stored is what the person saw and confirmed, or nothing
        need(not isinstance(t, str) or clean(t) == t, "a text has signs that the ledger does not keep, so it is not what was confirmed")
    need(isinstance(c.get("topic"), str) and len(c["topic"]) <= 20, "it belongs to no topic")
    quotes = c.get("quotes") or []
    need(isinstance(quotes, list) and all(isinstance(q, str) and len(q) <= 2000 for q in quotes) and len(quotes) <= 20, "the quotes are no list of short texts")
    need(not c.get("supersedes") or c["supersedes"] in held, f"it replaces {c.get('supersedes')}, which does not hold")
    return {"interview": iv["record"], "topic": c["topic"], "type": c["type"], "strength": c["strength"], **{k: c.get(k) or "" for k in CARD_TEXT},
            "basis": c.get("basis") or "", "quotes": list(quotes), "role": iv["role"], "expert": iv["who"] == "expert",
            **({"words_private": True} if c.get("words_private") is True else {})}   # the person passed on the statement only


def _left_open(iv, topics):
    """What the talk did not settle, for the team: [{topic, question, state, missing}]. A topic with an answer that lacks a detail is
    here too, with that detail."""
    asked, out = {t["id"]: t["question"] for t in iv["topics"]}, []
    for t in topics or []:
        state, lacks = clean(t.get("state"), 30), clean(t.get("missing"), 300)
        if t.get("id") in asked and (lacks or state in ("open", "unknown", "referred")):
            out.append({"topic": t["id"], "question": asked[t["id"]], "state": state, "missing": lacks})
    return out


def confirm(con, rid, cards, talk_sha, writer, topics=None):
    """running -> confirmed, in one transaction. cards: the confirmed ones only, dicts with topic, type, strength,
    statement, reason, holds_for, not_for, otherwise_when, basis, quotes, referral, and optional `supersedes` (an EC id). Id,
    role, expert and sha256 are given here. No card at all: closed. Returns the list of ids. topics: [{id, state, missing}] as the talk
    left them. Who confirmed comes from the ledger (`_by`), whatever `writer` says.
    Raises ValueError, with nothing written, when a card is not well formed or the interview does not run.
    @relation(SF-INT-007, scope=function)"""
    from .owner_actions import _decide
    if why := _agent():
        raise ValueError(why)
    with _tx(con):
        iv = get(con, rid)
        if not iv or iv["status"] != "running":
            raise ValueError(f"interview {rid} is {iv['status'] if iv else 'unknown'}, it does not run")
        pid, writer = iv["project"], _by(iv)
        held = {c["id"]: c for c in _holding(con, pid)}
        rows = [(_card(c, iv, held), c.get("supersedes")) for c in cards]
        if not rows:
            _change(con, rid, "interview", talk_sha=talk_sha)
            _end(con, get(con, rid), NO_CARD, writer, "interview")
            return []
        n, ids = con.execute("SELECT COUNT(*) FROM records WHERE project=? AND kind='expert_card'", (pid,)).fetchone()[0], []
        for b, old in rows:
            n += 1
            b = {"id": f"EC-{n:02d}", **b}
            new = _add(con, pid, "expert_card", iv["stage"], {**b, "sha256": card_sha(b)})
            if old:
                con.execute("INSERT INTO edges(src, dst, kind) VALUES(?,?,'supersedes')", (new, held[old]["record"]))
                _moot(con, pid, old, f"{old} was replaced by {b['id']}")
            ids.append(b["id"])
        did = _decide(con, pid, f"interview about {iv['field']}: {len(ids)} cards confirmed by {iv['role']}: {', '.join(ids)}", "interview", f"record {rid}", writer, "interview", None, record=iv["point"])
        _change(con, rid, "interview", status="confirmed", talk_sha=talk_sha, confirmed=time.time(), cards=ids, open_points=_left_open(iv, topics))
        _change(con, iv["point"], "interaction_point", status="applied", answer="confirmed: " + ", ".join(ids), decision=did, writer=writer)
        db.event(con, "interview_confirmed", pid, record=rid, decision=did, cards=ids, talk_sha=talk_sha)
        _round(con, pid, f"interview:{rid}", iv["hold_stage"] or iv["stage"], {"new_expert_cards": ids})
    return ids


def _round(con, pid, key, stage, payload):
    """The work gets one more round for this, if its team can (experts.changed). Otherwise the owner reads the cards."""
    db.event(con, "card_round_wanted", pid, key=key, stage=stage, payload=payload)
    return _told(con, pid)


def _told(con, pid):
    from . import experts
    proj = _proj(con, pid)
    return experts.changed(con, _pack(proj), proj)


def rounds_wanted(con, pid):
    """The rounds that cards asked for and no one has started yet, oldest first. A team starts one with `round_started`."""
    done = {json.loads(e[0])["key"] for e in con.execute("SELECT body FROM events WHERE project=? AND kind='card_round_started'", (pid,))}
    return [b for b in (json.loads(e[0]) for e in con.execute("SELECT body FROM events WHERE project=? AND kind='card_round_wanted' ORDER BY id", (pid,))) if b["key"] not in done]


def round_started(con, pid, key, effect):
    db.event(con, "card_round_started", pid, key=key, effect=effect)


def _end(con, iv, why, writer, source, request=None, did=None, note=""):
    """requested, approved or running -> closed, and its question with it. When the person ended it and a gate waits, the owner is asked
    again: that nobody could answer must not open the gate in silence.
    why: a fixed text of the program, because decisions, prompts and questions carry it. note: free words, for the owner's eyes only."""
    from .owner_actions import _decide, is_owner
    did = did or _decide(con, iv["project"], f"interview about {iv['field']} closed: {why}", "interview", f"record {iv['record']}", writer, source, request, record=iv["point"])
    _change(con, iv["record"], "interview", status="closed", closed_because=why, end_note=_note(note, 1500), closed=time.time(), link_sha=None)
    if _body(con, iv["point"], "interaction_point")[1].get("status") != "applied":
        _change(con, iv["point"], "interaction_point", status="applied", answer=f"closed: {why}", decision=did, writer=writer)
    db.event(con, "interview_closed", iv["project"], record=iv["record"], decision=did, why=why)
    again = None
    if (iv["hold_stage"] or iv.get("invited")) and iv["who"] == "expert" and not is_owner(writer) and _proj(con, iv["project"])["status"] not in points.ENDED:
        again = request_again(con, iv, why)
    return did, again


def request_again(con, iv, why):
    now = _proj(con, iv["project"])
    hold = iv["hold_stage"] if not iv["hold_stage"] or step_no(iv["hold_stage"]) >= step_no(now["stage"]) else now["stage"]
    note = f"The talk with {iv['role']} brought no answer: {why}."   # what they wrote stays with the owner: the next person reads this
    first = iv["why"].split("\n\n", 1)[1] if iv.get("after") and "\n\n" in iv["why"] else iv["why"]   # only the newest note
    b = dict(iv, why=clean(note + "\n\n" + first, TEXT["why"]), hold_stage=hold, after=iv["record"], tried=[*iv.get("tried", []), *([iv["invited"]["expert"]] if iv.get("invited") else [])])
    return request(con, now, None, None, iv["asked_by"], b)


def close(con, rid, why, writer, source, request=None):
    """Ends an interview that is not confirmed: declined, withdrawn, went on without. Result as in `approve`. The owner calls it, and the
    host of the talk for the person, with the source `interview page`. `why` is kept as `end_note` for the owner. The team learns only that
    there is no answer. `again`: the new request, when the owner has to decide how it goes on."""
    from .owner_actions import _seen
    if bad := _agent() or ("" if source == PAGE else _owner(writer)):
        return _res("refused", bad)
    with _tx(con):
        if d := _seen(con, request):
            return _res("already", decision=d)
        iv = get(con, rid)
        if not iv:
            return _res("refused", f"no interview {rid}")
        if iv["status"] == "closed":
            return _res("already", "this interview is closed")
        if iv["status"] == "confirmed":
            return _res("conflict", "its cards are confirmed: withdraw a card instead")
        person = source == PAGE and iv["who"] != "owner"
        did, again = _end(con, iv, NO_ANSWER if person else GO_ON, _by(iv) if source == PAGE else writer, source, request, note="" if why == GO_ON else why)
        return _res("applied", decision=did, **({"again": again} if again else {}))


def book(con, rid, usd, tokens):
    """Costs of one turn. tokens: a number, or a dict tokens_in/tokens_out. It is a finished run of a finished task, so the limit of the
    lab and the daily cap count it, and it never blocks the project."""
    t = tokens if isinstance(tokens, dict) else {"tokens_in": tokens or 0, "tokens_out": 0}
    with _tx(con):
        iv, now, usd = get(con, rid), time.time(), float(usd or 0)
        by = f"interview:{rid}"
        task = con.execute("SELECT id FROM tasks WHERE project=? AND created_by=?", (iv["project"], by)).fetchone()
        tid = task["id"] if task else con.execute("INSERT INTO tasks(project, type, stage, input, status, created_by, created) VALUES(?,'interview',?,'{}','done',?,?)",
                                                  (iv["project"], iv["stage"], by, now)).lastrowid
        con.execute("INSERT INTO runs(id, task, role, started, ended, outcome, cost_usd, tokens, turns) VALUES(?,?,'interviewer',?,?,'passed',?,?,1)",
                    (f"i{time.strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(3)}", tid, now, now, usd, json.dumps({"input_tokens": t.get("tokens_in", 0), "output_tokens": t.get("tokens_out", 0)})))
        _change(con, rid, "interview", cost_usd=round(iv["cost_usd"] + usd, 6))


# ---- the cards -----------------------------------------------------------------------------------------------------------


def _all(con, project):
    gone = {b["record"]: b for b in (json.loads(r[0]) for r in con.execute("SELECT body FROM records WHERE project=? AND kind='expert_card_withdrawn'", (project,)))}
    by = dict(con.execute("SELECT e.dst, json_extract(r.body,'$.id') FROM edges e JOIN records r ON r.id=e.src WHERE e.kind='supersedes' AND r.kind='expert_card' AND r.project=?", (project,)).fetchall())
    for r in con.execute("SELECT * FROM records WHERE project=? AND kind='expert_card' ORDER BY id", (project,)):
        yield {**json.loads(r["body"]), "record": r["id"], "created": r["created"],
               **({"withdrawn": gone[r["id"]]["why"]} if r["id"] in gone else {}), **({"replaced_by": by[r["id"]]} if r["id"] in by else {})}


def _holding(con, project):
    return [c for c in _all(con, project) if "withdrawn" not in c and "replaced_by" not in c]


def cards(con, project, all=False):
    """The cards that hold, in order of their ids, each with `use` (the newest use per stage). all=True also gives the
    withdrawn and replaced ones, with `withdrawn` or `replaced_by`."""
    use = {}
    for r in con.execute("SELECT * FROM records WHERE project=? AND kind='card_use' ORDER BY id", (project,)):
        b = json.loads(r["body"])
        use.setdefault(b["card"], {})[b["stage"]] = dict(b, record=r["id"], created=r["created"])
    return [dict(c, use=list(use.get(c["id"], {}).values())) for c in (_all(con, project) if all else _holding(con, project))]


def money_left(con, project):
    """USD that the next turn of a talk may cost: what the limit of the lab and the daily cap leave, whichever is less. inf without a limit.
    @relation(SF-INT-012, scope=function)"""
    from . import runner
    lab = _proj(con, project)["lab"]
    left, lim = runner.DAILY_USD - runner.spent_today(con), runner.lab_limit(con, lab) if lab else None
    return min(left, lim[1]["usd"] - runner.spent_in_lab(con, lab)) if lim else left


def withdraw(con, card, why, writer, source, project=None, request=None):
    """The card does not hold any more. card: the record id, or an EC id with project. Result as in `approve`.
    The owner may withdraw every card. The person of a talk may take back their own: from the interview page, with the project named, as
    the role that the ledger has for the interview the card came from.
    @relation(SF-INT-014, scope=function)"""
    from .owner_actions import _decide, _seen
    if bad := _agent() or ("" if source == PAGE and project else _owner(writer)):
        return _res("refused", bad)
    with _tx(con):
        if d := _seen(con, request):
            return _res("already", decision=d)
        named = project
        if str(card).isdigit():
            r = con.execute("SELECT project FROM records WHERE id=? AND kind='expert_card'", (int(card),)).fetchone()
            project = r["project"] if r else None
        c = next((c for c in cards(con, project, all=True) if str(card) in (c["id"], str(c["record"]))), None) if project else None
        if not c:
            return _res("refused", f"no card {card}")
        if source == PAGE:   # a role may read like an owner writer, so nobody is the owner here by the word alone
            iv = get(con, c["interview"])
            if named != project or writer != iv["role"]:
                return _res("refused", "on the page a person takes back only a card of their own talk")
            writer = _by(iv)
        if "withdrawn" in c or "replaced_by" in c:
            return _res("already", "this card holds no more")
        _add(con, project, "expert_card_withdrawn", None, {"card": c["id"], "record": c["record"], "why": _note(why, 1000)}, writer=writer)
        did = _decide(con, project, f"card {c['id']} withdrawn", "expert card", f"record {c['record']}", writer, source, request, record=c["record"])
        _moot(con, project, c["id"], f"{c['id']} was withdrawn")
        db.event(con, "expert_card_withdrawn", project, card=c["id"], record=c["record"], decision=did)
        _told(con, project)
        used = [u["stage"] for u in c["use"] if u["status"] == "follows"]
        return _res("applied", decision=did, card=c["id"], effect=f"the work already follows it at {', '.join(used)}: change the task or give a direction if that must change" if used else "nothing had used it")


def use(con, proj, stage, run_id, items):
    """Writes what a checked run did with the cards: [{card, status, where, why}]. A departure from a must card becomes a question
    that only the owner answers. One that the owner accepted for this card and stage stays accepted.
    @relation(SF-INT-013, scope=function)"""
    pid = proj["id"]
    with _tx(con):
        held = {c["id"]: c for c in cards(con, pid)}
        for x in items:
            c = held.get(x["card"])
            if not c or x["status"] not in USES:
                raise ValueError(f"no such card or status: {x['card']} {x['status']}")
            before = next((u for u in c["use"] if u["stage"] == stage), {})
            b = {"card": c["id"], "card_sha": c["sha256"], "stage": stage, "status": x["status"], "where": clean(x.get("where"), 500), "why": clean(x.get("why"), 1000),
                 "decision": before.get("decision") if before.get("status") == x["status"] == "departs" else None}
            rid = _add(con, pid, "card_use", stage, b, run_id)
            if b["status"] == "departs" and c["strength"] == "must" and not b["decision"]:
                _departs(con, pid, stage, run_id, c, dict(b, record=rid))
            else:
                _moot(con, pid, c["id"], f"the work at {stage} answers {c['id']} anew: {b['status']}", stage)


def _open_departures(con, pid, card, stage=None):
    for r in con.execute("SELECT * FROM records WHERE project=? AND kind='interaction_point' AND json_extract(body,'$.action')=?", (pid, DEPARTURE + card)).fetchall():
        b = json.loads(r["body"])
        if b.get("status") != "applied" and stage in (None, r["stage"]):
            yield r["id"], b


def _moot(con, pid, card, why, stage=None):
    from .owner_actions import _decide
    for rid, b in _open_departures(con, pid, card, stage):
        did = _decide(con, pid, f"{b['short']}: settled, {why}", "interaction point", f"record {rid}", "runner", "runner", None, record=rid)
        _change(con, rid, "interaction_point", status="applied", answer=f"settled: {why}", answered_by="runner", decision=did)


def _departs(con, pid, stage, run_id, c, u):
    body = {
        "type": "decision", "class": "design", "importance": 3, "blocking": True, "owner_only": True, "raised_by": "runner", "action": f"card_departure:{c['id']}", "card": c["id"], "card_use": u["record"],
        "blocks": [stage], "short": f"The work departs from what the expert said: {c['id']}",
        **points.memo(f"{c['role']} said, as a must: \"{c['statement']}\" The author at {stage} departs from it: {u['why']}", "Accept that, or follow the card?", f"The gate of {stage}.",
                      {ACCEPT: "The departure stands, with your decision beside it.", FOLLOW: f"One more round at {stage}, which has to follow the card. It uses up no limit.",
                       STOP: "The project ends here and its waiting tasks are cancelled. All records stay."},
                      "", "The author and the expert disagree. Neither the author nor an AI judge may settle that.", f"The gate of {stage} stays closed.")}
    for rid, old in _open_departures(con, pid, c["id"], stage):   # asked already: the same question with the newest reason
        return _change(con, rid, "interaction_point", **body)
    points.add(con, pid, stage, body, run_id)


# ---- what the core asks --------------------------------------------------------------------------------------------------


def holds(iv, stage):
    """True while this interview keeps the gate of this stage closed."""
    return iv["status"] in OPEN and bool(iv["hold_stage"]) and step_no(iv["hold_stage"]) <= step_no(stage)


def gate_reasons(con, proj, stage):
    """Why the gate of this stage is closed because of an interview or a card. Empty when it is not.
    @relation(SF-INT-004, scope=function)"""
    out = [f"the interview about {iv['field']} is not over ({iv['status']}, record {iv['record']})" for iv in listed(con, proj["id"]) if holds(iv, stage)]
    for c in cards(con, proj["id"]):
        if c["strength"] == "must":
            out += [f"the work departs from the must card {c['id']} and you have not decided about it" for u in c["use"] if u["stage"] == stage and u["status"] == "departs" and not u["decision"]]
    return out


def waits(con, pid, stage, now):
    """True when a project may stand still because a talk is on its way: approved or running, with a link that still works. A talk that
    somebody began and left must not hold the project in silence."""
    return any(holds(iv, stage) and iv["status"] in ("approved", "running") and now < (iv["link_until"] or iv["approved"] + LINK_S) for iv in listed(con, pid))


def with_the_expert(con, body, now):
    """True for the open question of an interview that now waits for the expert and not for the owner: approved or running, with a link that works."""
    iv = get(con, body.get("interview")) if is_point(body) else None
    sent = (iv or {}).get("invited") or {"ok": True}
    if iv and iv["status"] == "approved" and sent["ok"] is False and now - sent["at"] < 86400:
        return True   # the program tries again to send the mail
    return bool(iv) and iv["who"] == "expert" and iv["status"] in ("approved", "running") and bool(iv["link_sha"]) and now < iv["link_until"]


def deciding(con, body, stage):
    """For points.deciding: this open question holds the project at this stage."""
    if not is_point(body):
        return str(body.get("action") or "").startswith(DEPARTURE)
    iv = get(con, body.get("interview"))
    return bool(iv) and holds(iv, stage)


def refusal(con, rec, body, choice):
    """Why this answer to a question of an interview cannot be taken, or ""."""
    if not str(body.get("action") or "").startswith((POINT, DEPARTURE)):
        return ""
    if choice not in body["options"]:
        return "choose one of the options. " + (f"To have the talk: `factory interview approve {body['interview']}`" if is_point(body) else "Your own words go into --note")
    ended = _proj(con, rec["project"])["status"]
    return f"the project is {ended}: nothing of it goes on" if ended in points.ENDED and choice != GO_ON else ""


def answered(con, rec, body, choice):
    """The effect of the owner's answer, or None when the question is none of an interview."""
    pid = rec["project"]
    if not str(body.get("action") or "").startswith((POINT, DEPARTURE)):
        return None
    if is_point(body):
        iv = get(con, body["interview"])
        if iv["status"] in OPEN:
            _end(con, iv, GO_ON if choice == GO_ON else STOP, body["writer"], "answer", did=body["decision"])
        if choice == GO_ON:
            return "the interview is closed, the work keeps its assumption"
    if choice == STOP:
        con.execute("UPDATE tasks SET status='cancelled', note='project stopped: owner answer' WHERE project=? AND status IN ('queued','ready','hold','quarantine')", (pid,))
        con.execute("UPDATE projects SET status='stopped' WHERE id=?", (pid,))
        db.event(con, "project_stopped", pid, by=f"owner answer record {rec['id']}")
        return "project stopped"
    _, u = _body(con, body["card_use"], "card_use")
    if choice == ACCEPT:
        _add(con, pid, "card_use", u["stage"], dict(u, decision=body["decision"]))
        return f"the departure from {body['card']} stands"
    return _round(con, pid, f"point:{rec['id']}", u["stage"], {"follow_the_card": body["card"], "owner_note": body.get("note") or ""}) or "recorded"
