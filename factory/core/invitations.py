"""A team invites an expert by itself, from a list that the owner made.

STATE/experts.json is the standing permission: who may be asked, about what, by which team, how often, and which files they may see. The
owner writes it by hand and no agent can read or change it. For a request of a team the program picks a person from the list, approves the
interview, makes the private link and gives a finished mail to the owner's own program (`send`). After `wait_days` without a start it
reminds once, and after as many days again it asks the next person. When nobody is left, the question goes to the owner, as without a list.

A team learns only the ids, roles and fields. A mail holds no word of an agent: it names a field from the list.
"""
import contextlib
import email.message
import fcntl
import json
import re
import subprocess
import time
import urllib.error
import urllib.request

from . import db, interviews, points, runner

FIELDS = {"id": str, "role": str, "address": str, "fields": list, "teams": list, "files": list, "language": str, "minutes": int, "talks_a_month": int}
NEED = ("id", "role", "address", "fields")
SILENT = "nobody answered the invitation"
MONTH, DAY, AGAIN_S = 30 * 86400, 86400, 3600
MAILS = 3   # tries of one mail that the owner's program could not send
WORDS = {
    "en": ("Your knowledge about {field} is asked for", "Reminder: your knowledge about {field} is asked for", """Hello,

{sender} works with a team of AI agents on a project. The team lacks knowledge about {field} and asks for a talk with you as {role}.

An AI interviewer asks in writing, in the browser. It has {n}, and the talk takes about {minutes} minutes. You can stop and go on later. Before the start the page says what is asked, what is stored and where the text goes. Only what you confirm at the end goes to the team.

Your private link, valid for {days} days. Please do not pass it on:
{link}
{again}
You do not want to? Open the link and decline there, or do nothing.
""", "This link replaces the one in an earlier mail.\n", ("1 question", "{} questions")),
    "de": ("Ihr Wissen über {field} ist gefragt", "Erinnerung: Ihr Wissen über {field} ist gefragt", """Guten Tag,

{sender} arbeitet mit einem Team von KI-Agenten an einem Projekt. Dem Team fehlt Wissen über {field}, und es bittet Sie als {role} um ein Gespräch.

Ein KI-Interviewer fragt schriftlich im Browser. Er hat {n}, und das Gespräch dauert etwa {minutes} Minuten. Sie können unterbrechen und später weitermachen. Vor dem Beginn sagt die Seite, was gefragt wird, was gespeichert wird und wohin der Text geht. Nur was Sie am Ende bestätigen, geht an das Team.

Ihr privater Link, gültig für {days} Tage. Bitte geben Sie ihn nicht weiter:
{link}
{again}
Sie möchten nicht? Öffnen Sie den Link und lehnen Sie dort ab, oder tun Sie nichts.
""", "Dieser Link ersetzt den aus einer früheren Mail.\n", ("1 Frage", "{} Fragen"))}


def path():
    return db.STATE / "experts.json"


def load():
    """(the list, what is wrong with it). With one fault nothing is sent: a permission that is half understood is none.
    @relation(SF-INT-017, scope=function)"""
    try:
        conf = json.loads(path().read_text())
    except FileNotFoundError:
        return None, []
    except (OSError, ValueError) as e:
        return None, [f"it cannot be read: {type(e).__name__}"]
    if not isinstance(conf, dict) or not isinstance(conf.get("experts"), list) or not all(isinstance(x, dict) for x in conf["experts"]):
        return None, ["it needs `experts`, a list of people"]
    texts = lambda v: isinstance(v, list) and all(isinstance(x, str) and x.strip() for x in v)
    bad = [f"unknown entry `{k}`" for k in conf if k not in ("sender", "page", "send", "wait_days", "experts")]
    if path().stat().st_mode & 0o077:
        bad.append("others on this computer can read it: `chmod 600`")
    if not isinstance(conf.get("sender"), str) or not conf["sender"].strip():
        bad.append("`sender` says who invites, for example \"The research group of ...\"")
    if not re.fullmatch(r"https?://[^\s/#?]+(/[^\s#?]*)?", str(conf.get("page") or "")):
        bad.append("`page` is the address where an expert reaches the interview page")
    if not texts(conf.get("send")) or not conf["send"]:
        bad.append("`send` is the program that sends a mail, as a list: [\"msmtp\", \"--\"]")
    if type(conf.setdefault("wait_days", 3)) is not int or not 1 <= conf["wait_days"] <= 7:
        bad.append("`wait_days` is 1 to 7")
    for n, x in enumerate(conf["experts"], 1):
        at = f"expert {n}"
        bad += [f"{at}: `{k}` is missing" for k in NEED if not x.get(k)] + [f"{at}: unknown entry `{k}`" for k in x if k not in FIELDS]
        bad += [f"{at}: `{k}` has the wrong form" for k, t in FIELDS.items() if k in x and (type(x[k]) is not t or t is list and not texts(x[k]))]
        x.setdefault("language", "en"), x.setdefault("minutes", 25), x.setdefault("talks_a_month", 2), x.setdefault("files", [])
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", str(x.get("id"))):   # also a list or a number ends here
            bad.append(f"{at}: `id` has small letters, digits and -")
        if not re.fullmatch(r"[^\s@<>,;-][^\s@<>,;]*@[^\s@<>,;]+", str(x.get("address"))):
            bad.append(f"{at}: `address` is no mail address")
        if str(x["language"]) not in WORDS or type(x["minutes"]) is int and not 5 <= x["minutes"] <= 240 or len(str(x.get("role"))) > 80:
            bad.append(f"{at}: `language` is {' or '.join(WORDS)}, `minutes` are 5 to 240, `role` has at most 80 letters")
    for k in ("id", "address"):   # the limit of requests counts for each id
        if len({str(x.get(k)).lower() for x in conf["experts"]}) != len(conf["experts"]):
            bad.append(f"two experts have the same `{k}`")
    return conf, bad


def _team(proj):
    return proj["pack"] or "research"


def known(proj):
    """For the prompt of a team: whom it may ask for. No address."""
    conf, bad = load()
    return [] if not conf or bad else [{k: x[k] for k in ("id", "role", "fields")} for x in conf["experts"] if _team(proj) in x.get("teams", [_team(proj)])]


def _asked(con, who, now):
    """How many first mails went to this person in 30 days. One whose fate is not known counts."""
    n = lambda kind: con.execute("SELECT COUNT(*) FROM events WHERE kind=? AND created>? AND json_extract(body,'$.expert')=? AND json_extract(body,'$.reminder')=0", (kind, now - MONTH, who)).fetchone()[0]
    return n("interview_invited") - n("interview_not_sent")


def pick(con, conf, iv, proj, now):
    """The person for this request: the one the team named, then those who know the field. None when nobody fits, or all were asked."""
    may = [x for x in conf["experts"] if _team(proj) in x.get("teams", [_team(proj)])]
    named = next((x for x in may if x["id"] == iv.get("expert")), None)
    low = lambda words: {" ".join(w.lower().split()) for w in words}
    want = low([iv["field"], *(named["fields"] if named else [])])
    left = [x for x in ([named] if named else []) + [x for x in may if x is not named and low(x["fields"]) & want] if x["id"] not in iv.get("tried", [])]
    return next((x for x in left if _asked(con, x["id"], now) < x["talks_a_month"]), None)


def files_for(proj, wanted, allowed):
    """Of the files that the team named, those that this person may see and that can be released."""
    out, base = [], [a.strip().strip("/") for a in allowed]
    for s in wanted:
        s = s.strip().rstrip("/")
        if any(a == "." or s == a or s.startswith(a + "/") for a in base):
            with contextlib.suppress(ValueError):
                interviews.released(proj["repo"], "HEAD", [*out, s])   # all together: there is a limit for the sum
                out.append(s)
    return out


def field_of(x, iv):
    """The field as the owner wrote it in the list. The words of the agent stay out of the mail."""
    want = " ".join(iv["field"].lower().split())
    return next((f for f in x["fields"] if " ".join(f.lower().split()) == want), x["fields"][0])


def mail(conf, x, iv, token, reminder, again_=False):
    first, again, text, replaces, (one, many) = WORDS[x["language"]]
    n = len(iv["topics"])
    field = " ".join(field_of(x, iv).split())
    m = email.message.EmailMessage()
    m["To"], m["Subject"] = x["address"], (again if reminder else first).format(field=field)
    m.set_content(text.format(sender=conf["sender"].strip(), field=field, role=x["role"], n=one if n == 1 else many.format(n), minutes=x["minutes"], days=interviews.LINK_S // DAY,
                              link=f"{conf['page'].rstrip('/')}/i/#{token}", again=replaces if reminder or again_ else ""))
    return m.as_bytes()


def _send(conf, x, data):
    """(True: sent, False: not sent, None: not known; why). The link goes through the pipe and never into the list of processes."""
    try:
        r = subprocess.run([*conf["send"], x["address"]], input=data, capture_output=True, timeout=60)
        return r.returncode == 0, "" if r.returncode == 0 else f"the program ended with {r.returncode}"   # its words may hold the address
    except subprocess.TimeoutExpired:
        return None, "the program did not end in 60 seconds"
    except OSError as e:
        return False, type(e).__name__


def reachable(page):
    try:
        with urllib.request.urlopen(page.rstrip("/") + "/i/", timeout=8) as r:
            return r.status == 200
    except (OSError, ValueError, urllib.error.URLError):
        return False


def invite(con, conf, iv, x, now, reminder=False):
    """Approval, link and mail for one person. It is written down before the mail goes out, as "not known": after a crash nobody gets it
    twice, and the reminder brings a new link. Only a mail that surely did not go out is tried again.
    @relation(SF-INT-017, scope=function)"""
    rid, was = iv["record"], iv["status"]
    with interviews._tx(con):
        iv, proj = interviews.get(con, rid), interviews._proj(con, iv["project"])
        if iv["status"] != was or proj["status"] != "active":   # they began, or somebody closed it, since the pass read the list
            return None, "it moved on meanwhile"
        if iv["status"] == "requested":
            res = interviews.approve_by_list(con, rid, x["role"], x["minutes"], x["language"], files_for(proj, iv["sources"], x["files"]), f"experts.json: {x['id']}")
            if res["status"] != "applied":
                return False, res.get("why", res["status"])
        token = interviews.link(con, rid, "runner")
        old = iv.get("invited") or {}
        tries = old.get("tries", 0) + 1 if old.get("reminder", False) == reminder else 1
        inv = {"expert": x["id"], "first": old.get("first") or now, "at": now, "reminder": reminder, "ok": None, "tries": tries}
        interviews._change(con, rid, "interview", invited=inv)
        db.event(con, "interview_invited", iv["project"], record=rid, expert=x["id"], reminder=int(reminder))
    ok, why = _send(conf, x, mail(conf, x, iv, token, reminder, tries > 1))
    with interviews._tx(con):
        lost = ok is False and interviews.get(con, rid)["status"] == "approved"   # nobody has this link
        interviews._change(con, rid, "interview", invited=dict(inv, ok=ok), **({"link_sha": None} if lost else {}))
        if ok is not True:
            db.event(con, "interview_not_sent" if ok is False else "interview_mail_unknown", iv["project"], record=rid, expert=x["id"], reminder=int(reminder), why=why)
    return ok, why


def show(con):
    """`factory interview experts`: the list as the program understands it. Returns the exit code."""
    conf, bad = load()
    if not conf and not bad:
        print(f"no list at {path()}: every request for an interview comes to you (docs/INTERVIEWS.md)")
        return 0
    for x in (conf or {}).get("experts", []):
        print(f"{x.get('id')}  {x.get('role')}: {', '.join(map(str, x.get('fields') or []))}. Teams: {', '.join(map(str, x.get('teams') or ['all']))}. Files: {', '.join(map(str, x.get('files') or ['none']))}. "
              f"Asked {_asked(con, x.get('id'), time.time())} of {x.get('talks_a_month')} times in 30 days")
    print("\n".join(f"WRONG {b}" for b in bad) if bad else f"All right. The page {conf['page']} {'answers' if reachable(conf['page']) else 'does not answer: nobody is invited until it does'}")
    return int(bool(bad))


def next_person(con, iv):
    """Nobody came: the request is asked again, and the next pass finds the next person or leaves it to the owner."""
    with interviews._tx(con):
        now = interviews.get(con, iv["record"])
        if now["status"] != "approved":   # they began meanwhile
            return None
        _, again = interviews._end(con, now, SILENT, "runner", "invitation")
        return again


def sweep(con, now, tell=None):
    """One pass, made by the interview page every minute and by the supervisor. Two passes at once would write to a person twice, so the
    second one leaves. tell(project, key, created, title, text): one message to the owner for each key. Returns what it did.
    @relation(SF-INT-017, scope=function)"""
    if runner.STOP.exists():
        return []
    if not tell:
        from . import supervisor
        tell = lambda *a: supervisor.tell(con, now, *a)
    with open(db.STATE / "experts.lock", "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return []
        return _sweep(con, now, tell)


def _sweep(con, now, tell):
    """What one pass does, alone.
    @relation(SF-INT-017, SF-INT-018, scope=function)"""
    conf, bad = load()
    if bad:
        tell(None, f"experts:{int(path().stat().st_mtime)}", now, "factory: nobody is invited", "The list of experts is not right: " + "; ".join(bad)[:400] + ". Links that are out still work")
        return []
    if not conf:   # no list, no permission: who was invited by it has no link any more
        conf = {"experts": [], "wait_days": 1}
    did = _pass(con, conf, now, tell)
    if any(d.endswith((" silent", " not sent", " ended")) for d in did):   # at once to the next person, before the owner is asked
        did += _pass(con, conf, now, tell)
    return did


def _pass(con, conf, now, tell):
    did, up, wait = [], None, conf["wait_days"] * DAY
    for iv in reversed(interviews.listed(con)):
        old, proj = iv.get("invited"), interviews._proj(con, iv["project"])
        if iv["status"] not in ("requested", "approved") or proj["status"] in points.ENDED or (iv["status"] == "requested" and iv["asked_by"] == "owner") or (iv["status"] == "approved" and not old):
            continue
        rid, live = iv["record"], proj["status"] == "active"   # a project that rests sends nothing
        if iv["status"] == "requested" and not live:
            continue
        if iv["status"] == "requested":
            x, reminder = pick(con, conf, iv, proj, now), False
            if not x:
                continue   # the owner has the question
        else:
            x = next((x for x in conf["experts"] if x["id"] == old["expert"] and _team(proj) in x.get("teams", [_team(proj)])), None)
            if not x:   # taken off the list: the link ends with the permission
                did.append(f"{rid} ended")
                next_person(con, iv)
                continue
            if not live:
                continue
            if old["ok"] is False:
                if now - old["at"] < AGAIN_S:
                    continue
                if old["tries"] >= MAILS:
                    tell(iv["project"], f"invite:{rid}", old["at"], "factory: an invitation could not be sent", f"Interview {rid} for {x['role']}: the program in `send` failed {MAILS} times. The question goes on to the next person or to you")
                    next_person(con, iv)
                    did.append(f"{rid} not sent")
                    continue
                reminder = old["reminder"]
            elif now - old["at"] < wait:   # after a time without power the reminder gets its full days too
                continue
            elif old["reminder"]:
                next_person(con, iv)
                did.append(f"{rid} silent")
                continue
            else:
                reminder = True
        up = reachable(conf["page"]) if up is None else up
        if not up:
            tell(iv["project"], f"page:{int(now // DAY)}", now, "factory: nobody can be invited", f"The interview page does not answer at {conf['page']}. Start it with `factory interview serve`")
            break
        ok, why = invite(con, conf, iv, x, now, reminder)
        if ok is None and why == "it moved on meanwhile":
            continue
        did.append(f"{rid} {'failed' if ok is False else 'reminded' if reminder else 'invited'}")
        if ok is not False and not reminder:
            tell(iv["project"], f"invited:{rid}", now, f"factory: {iv['project']} invited an expert", f"{x['role']} is asked about {iv['field']}. To stop it: factory interview close {rid}")
    return did
