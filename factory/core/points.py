"""Questions to the owner: one format, one writer, and the answers the core acts on.

A question is an `interaction_point` record. Since 2026-12-28 every question that waits for a decision carries, next to
`question` (the full text, as before): `happened`, `blocks` (what it holds up), `options` with one `effects` entry each,
`recommendation` (one of the options, or "" for no recommendation), `reason` (why that one, or why none) and
`if_nothing` (what happens without an answer). Taken from the software lab's HIPs, without the judge panel.
Older points lack the new fields and stay valid. Information points only have the option "noted".
"""
import json
import re
import time

from . import db, hips

MEMO = ("happened", "blocks", "reason", "if_nothing")
FIELDS = ("happened", "blocks", "effects", "recommendation", "reason", "if_nothing")
RUN, ASK, CANCEL, STOP = "run the task again", "let the lab head plan another way", "cancel the task", "stop the project"
KEEP = "leave it on hold"
ENDED = ("stopped", "dropped", "reported")
DISK_WAIT, DISK_CANCEL = "I free space", "cancel the waiting task"
DISK_AGAIN = 86400   # after an answer, the low disk is asked about again a day later, not at the next lease


def memo(happened, ask, blocks, options, recommend, reason, if_nothing):
    """The fields of a question. options maps each choice to what the factory does with it."""
    return {"happened": happened, "question": f"{happened} {ask}", "blocks": blocks, "options": list(options), "effects": dict(options),
            "recommendation": recommend, "reason": reason, "if_nothing": if_nothing}


def problems(b):
    """What a question lacks, as a list of texts. Used on the lab head's output and by the tests on every fixed text."""
    p = [f"{k} is empty" for k in MEMO + ("question",) if not str(b.get(k) or "").strip()]
    opts = b.get("options") or []
    if not 2 <= len(opts) <= 4:
        p.append(f"{len(opts)} choices, it needs two to four")
    if len({str(o).strip().lower() for o in opts}) != len(opts) or not all(str(o).strip() for o in opts):
        p.append("each choice needs its own text")
    if any(str(o).strip().lower().startswith("other") for o in opts):
        p.append("no choice may start with 'other': the owner can always write a free note")
    if any(len(str(o)) > 120 for o in opts):
        p.append("a choice has at most 120 characters, details go into its effect")
    p += [f"choice {o!r} does not say what happens then" for o in opts if not str((b.get("effects") or {}).get(o) or "").strip()]
    if b.get("recommendation") and b["recommendation"] not in opts:
        p.append(f"the recommendation {b['recommendation']!r} is not one of the choices")
    return p


def add(con, project, stage, body, run=None, now=None):
    """Writes an interaction point with its level. Returns the record id. (The software team has a writer of its own, `point`.)"""
    body = hips.rate(dict(body))
    return con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                       (project, "interaction_point", stage, json.dumps(body), run, "runner", now or time.time())).lastrowid


def advice_lines(b):
    """The new fields as plain lines for the digest. Empty for an older point."""
    if not b.get("reason"):
        return []
    return [f"   - Holds up: {b.get('blocks', '')}",
            *[f"   - Choice \"{o}\": {(b.get('effects') or {}).get(o, '')}" for o in b.get("options") or []],
            f"   - Recommendation: {b.get('recommendation') or 'none'}. {b['reason']}",
            f"   - If you do nothing: {b.get('if_nothing', '')}"]


# The questions whose answer decides how a study goes on. The first four are about one stage: once the project has left it, they are settled.
STAGE_BOUND = ("idle:", "round_limit", "revise_limit:", "lab_head_wait")
DECIDES = STAGE_BOUND + ("confirm_release:", "confirm_mismatch:", "carried_primary:", "not_estimable_primary:", "spend_stop:", "infra_stop:", "lab_limit:")


def deciding(con, pack, project):
    """The open questions that hold a project now, newest first, as (record id, body). The control plane shows each of them,
    however old it is (model.ts, isCard): a question of another stage, or one that a newer run has overtaken, is none."""
    mine = tuple(getattr(pack, "DECIDES", ()))   # the pack's own questions of this kind
    stage, out = con.execute("SELECT stage FROM projects WHERE id=?", (project,)).fetchone()["stage"], []
    for r in con.execute("SELECT * FROM records WHERE project=? AND kind='interaction_point' ORDER BY id DESC", (project,)):
        b = json.loads(r["body"])
        action = str(b.get("action") or "")
        if b.get("status") == "applied" or (action.startswith(STAGE_BOUND) and r["stage"] != stage and b.get("reopen_from") != stage):
            continue
        if not (action.startswith(DECIDES) or action in mine or (action in ("", "hip") and b.get("blocking") and (b.get("options") or b.get("default")))):
            continue   # a note, a pick for another project, or a held task, whose task says itself whether it still waits
        if hasattr(pack, "overtaken") and pack.overtaken(con, r, b):
            continue
        out.append((r["id"], b))
    return out


def round_limit_open(con, pack, project):
    """The record id of the open question that holds the project's next planned round, or None."""
    return next((i for i, b in deciding(con, pack, project) if b.get("action") == "round_limit"), None)


def ended_refusal(con, pack, rec, body, choice):
    """A question about how a study goes on has no answer once the study has ended: a queued task would never start, and a stop
    would turn a reported study into a stopped one. (The question about a number that cannot be estimated closes itself as outdated.)"""
    s = con.execute("SELECT status FROM projects WHERE id=?", (rec["project"],)).fetchone()
    action = str(body.get("action") or "")
    closes = action.startswith("not_estimable_primary:") and not choice.lower().removeprefix("other:").strip().startswith("stop")
    if s and s["status"] in ENDED and (action.startswith(DECIDES) or action in (*getattr(pack, "DECIDES", ()), "hip")) and not closes:
        return f"the project is {s['status']}: this question is settled, and no answer changes anything"
    return ""


def waits(con, project):
    """What a queued task of this project waits for, as a sentence to append. Only an active project's tasks are leased."""
    s = con.execute("SELECT status FROM projects WHERE id=?", (project,)).fetchone()["status"]
    if s == "active":
        return ""
    if s in ENDED:
        return f" It never starts: the project is {s}."
    how = {"paused": f"after `factory project {project} resume`", "paused_limit": "after `factory resume`"}.get(s, "after your answer to the project's other open question")
    return f" It does not start yet: the project is {s}, and its tasks run again {how}."


def told(con, project, text):
    """The result of an answer that queued work, with what the work still waits for."""
    later = waits(con, project)
    return f"{text}.{later}" if later else text


# ---- a task on hold ----

def read_confirm(con, task):
    """True if a run of this task got the confirmation part: it is used once, so the task never runs again."""
    return bool(con.execute("SELECT 1 FROM data_access a JOIN runs r ON r.id=a.run WHERE r.task=? AND a.part='confirm' AND a.kind='mount'", (task["id"],)).fetchone())


def hold(con, pack, task, why, run_id, fclass="", merged=False, now=None):
    """The question about a task that holds. `task` is its row, `why` the reason, merged: its commit is on main.
    After a run that read the confirmation part no second run is offered."""
    if run_id and any(json.loads(r["body"]).get("blocking") and json.loads(r["body"]).get("options") for r in con.execute(
            "SELECT body FROM records WHERE kind='interaction_point' AND run=? AND project=?", (run_id, task["project"]))):
        return None   # this run already asked a more exact question (a primary number that cannot be estimated)
    name = f"Task {task['id']} ({task['type']})"
    confirm = read_confirm(con, task)   # every path: a reaped, a merged and a crashed run too
    status, later = con.execute("SELECT status FROM projects WHERE id=?", (task["project"],)).fetchone()["status"], waits(con, task["project"])
    ended = status in ENDED
    ask_head = bool(not merged and not confirm and not ended and hasattr(pack, "can_ask_lab_head") and pack.can_ask_lab_head(con, task))
    opts = {RUN: "The task goes back into the queue with fresh retry counts. The work after it follows when it passes."
                 + (" Its commit stays on main and the new run starts from it. Only accepted from your terminal: look at the repo first." if merged else "") + later}
    if ask_head:
        opts[ASK] = "The task and the ones queued behind it at this stage are cancelled. The lab head gets the error and plans another way, or asks you a more exact question." + later
    opts[CANCEL] = "The task is closed without a result. The tasks queued behind it go on." + (" Its commit stays on main." if merged else "")
    if confirm or ended:
        del opts[RUN]
    if ended:
        opts[KEEP] = "Nothing changes. The task stays as it is."
    elif task["project"] != "meta":   # the factory's own audits are no project to stop
        opts[STOP] = "The project ends here and its waiting tasks are cancelled. All records stay."
    if ended:
        rec, reason = CANCEL, f"The project is {status}, so this task can never run again."
    elif merged:
        rec, reason = "", "The work is in the project repo but its result is not in the ledger. Only a look at that commit shows whether it is complete."
    elif confirm:
        rec, reason = "", ("The run read the confirmation data, which may be used once. Whether the study can still stand is a scientific "
                           "decision, and only you can make it.")
    elif "is not the pinned" in why:
        rec, reason = RUN, ("Only the Claude Code version differs from the pinned one, the work itself is not in doubt. Install or pin the "
                            "right version first, else the task stops here again.")
    elif fclass == "infra":
        rec, reason = RUN, ("The run broke off for a technical reason, which says nothing about the work itself. If you know the machine or "
                            "the connection is still faulty, repair that first.")
    elif fclass in ("check", "budget") and ask_head:
        rec, reason = ASK, ("The same task has used up its " + ("tries at its budget or time limit" if fclass == "budget" else "automatic correction tries")
                            + ", so an unchanged new run will probably end the same way.")
    elif fclass in ("check", "budget"):
        rec, reason = "", ("The automatic tries are used up. The program cannot tell whether the work, the rule or the limit is wrong: "
                           "read the reason above.")
    else:
        rec, reason = "", ("A safety rule stopped this run. The program cannot tell a harmless cause (for example a new Claude Code version) "
                           "from a real breach: read the reason above.")
    first = list(opts)
    ask = f"What should happen: {', '.join(first[:-1])} or {first[-1]}?"
    alone = task["project"] == "meta" or (task["created_by"] if "created_by" in task.keys() else "") == "reverify"
    return add(con, task["project"], task["stage"], {
        "type": "conflict", "blocking": True, "raised_by": "runner", "action": f"task_hold:{task['id']}", "failure_class": fclass, "merged": merged,
        "short": f"{name} is on hold",
        **memo(f"{name} is on hold: {why.rstrip('. ')}.", ask, "Only this task, other work goes on." if alone else f"This task and every later task of project {task['project']}.",
               opts, rec, reason, "The task stays on hold" + (". " if alone else " and the project does not move. ") + "Nothing is lost and no time limit runs.")}, run_id, now)


def disk(con, task, free, floor, state):
    gb = 2 ** 30
    return add(con, task["project"], task["stage"], {
        "type": "conflict", "blocking": False, "raised_by": "runner", "action": "disk_floor", "task": task["id"],
        "short": f"State disk low: {free / gb:.1f} GB free, tasks that write large files wait",
        **memo(f"The state disk ({state}) has {free / gb:.1f} GB free, below the floor of {floor / gb:.0f} GB. No task that writes large files "
               f"starts until space is freed (first held: task {task['id']}, {task['type']}). Other tasks go on.",
               "Will you free space, or cancel that task?", "Every task that writes large files, such as a download, a script run or a build, in all projects.",
               {DISK_WAIT: "The question closes. The waiting tasks start by themselves once enough space is free. If the disk is still low after a day, you are asked again.",
                DISK_CANCEL: f"Task {task['id']} is cancelled and the tasks behind it go on. The disk stays low, so other tasks that write large files still wait."},
               DISK_WAIT, "Cancelling one task frees no space, so the next such task would wait for the same reason.",
               "The tasks wait until space is free. Then they start by themselves.")})


def disk_asked(con):
    """True while a low-disk question is open, or was answered less than a day ago."""
    for r in con.execute("SELECT body FROM records WHERE kind='interaction_point' AND writer='runner'"):
        b = json.loads(r["body"])
        if b.get("action") != "disk_floor":
            continue
        if b.get("status") != "applied":
            return True
        d = con.execute("SELECT created FROM decisions WHERE id=?", (b.get("decision"),)).fetchone()
        if d and time.time() - d["created"] < DISK_AGAIN:
            return True
    return False


def lab_money(con, lab, limit, usd):
    """The question about a lab that has used its money. Not for a lab that works for a project: there the project asks (missions.py)."""
    action = f"lab_limit:{lab}"
    if str(limit.get("by", "")).startswith("project ") or con.execute("SELECT 1 FROM records WHERE project=? AND kind='interaction_point' AND json_extract(body,'$.action')=? "
                                                                      "AND COALESCE(json_extract(body,'$.status'),'')!='applied'", (lab, action)).fetchone():
        return None
    return add(con, lab, None, {
        "type": "decision", "blocking": True, "raised_by": "runner", "action": f"lab_limit:{lab}", "owner_only": True, "short": f"{lab} has used its money limit",
        **memo(f"The lab {lab} has spent {usd:.2f} USD, and its soft limit is {limit['usd']:g} USD. No new task starts.", "Do you allow more, or should it stop?", f"All work of the lab {lab}.",
               {"resume": "The work goes on up to the new limit. Give the new limit for the whole lab: --ceiling <USD>, above what is spent.",
                "stop the lab": "The lab and its open jobs end here. All records stay."}, "", "Only you decide how much money the work may cost.", "Nothing starts and no money is spent.")})


# ---- the answers the core acts on ----

def _held(con, body):
    m = re.fullmatch(r"task_hold:(\d+)", str(body.get("action") or ""))
    return con.execute("SELECT * FROM tasks WHERE id=?", (int(m.group(1)),)).fetchone() if m else None


def refusal(con, body, choice):
    """Why this answer cannot be applied now, or "". Asked before anything is written."""
    from .owner_actions import from_web
    t = _held(con, body)
    if not t or t["status"] not in ("hold", "quarantine"):
        return ""
    if choice in (RUN, ASK):   # also for a question from before this rule
        if read_confirm(con, t):
            return "a run of this task has read the confirmation data, which may be used once: it is not repeated"
        s = con.execute("SELECT status FROM projects WHERE id=?", (t["project"],)).fetchone()["status"]
        if s in ENDED:
            return f"the project is {s}: nothing of it starts again. Cancel the task instead"
    if choice == RUN and from_web():
        from pathlib import Path
        from .runner import run_reached_main
        repo = Path(con.execute("SELECT repo FROM projects WHERE id=?", (t["project"],)).fetchone()["repo"])
        if body.get("merged") or any(run_reached_main(repo, r) for r in con.execute("SELECT * FROM runs WHERE task=?", (t["id"],))):
            return "a commit of this task is on main: look at the repo first, then answer from your terminal"
    return ""


def apply(con, pack, rec, body, choice):
    """Act on an answer to a core question. Returns what changed, or None when the question is not one of the core's."""
    if body.get("action") == "disk_floor" and body.get("options"):
        if choice != DISK_CANCEL:
            return "the waiting tasks start by themselves once enough space is free" if choice == DISK_WAIT else ""
        n = con.execute("UPDATE tasks SET status='cancelled', note='cancelled by the owner: state disk low' WHERE id=? AND status IN ('queued','ready')",
                        (body.get("task"),)).rowcount
        return f"task {body.get('task')} cancelled" if n else f"task {body.get('task')} no longer waits: nothing changed"
    if str(body.get("action") or "").startswith("lab_limit:"):
        from .runner import lab_limit, spent_in_lab
        lab = con.execute("SELECT * FROM projects WHERE id=?", (rec["project"],)).fetchone()
        if choice == "resume":
            usd, spent = body.get("ceiling_usd"), spent_in_lab(con, lab["lab"])
            if usd is None or usd <= spent:
                raise ValueError(f"resume needs a new limit (--ceiling <USD>) above the {spent:.2f} USD that are spent")
            con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                        (lab["id"], "lab_limit", None, json.dumps({**lab_limit(con, lab["lab"])[1], "usd": usd}), body.get("writer"), time.time()))
            return f"the lab {lab['id']} may spend {usd:g} USD in all"
        if choice != "stop the lab":
            return ""
        con.execute("UPDATE tasks SET status='cancelled', note='lab stopped: money limit' WHERE status IN ('queued','ready','hold','quarantine') "
                    "AND project IN (SELECT id FROM projects WHERE lab=?)", (lab["lab"],))
        con.execute(f"UPDATE projects SET status='stopped' WHERE lab=? AND status NOT IN ({','.join('?' * len(ENDED))})", (lab["lab"], *ENDED))
        db.event(con, "project_stopped", lab["id"], by=f"owner answer record {rec['id']}")
        return f"the lab {lab['id']} and its open jobs are stopped"
    t = _held(con, body)
    if t and choice == KEEP:
        return f"task {t['id']} stays on hold"
    if not t or choice not in (RUN, ASK, CANCEL, STOP):
        return "" if t else None
    tid, pid = t["id"], t["project"]
    by = "panel answer" if body.get("answered_by") == "judge:panel" else "owner answer"
    if t["status"] not in ("hold", "quarantine"):
        return f"task {tid} is {t['status']} by now: nothing changed"
    if choice == RUN:
        con.execute("UPDATE tasks SET status='queued', note=?, check_retries=0, budget_retries=0, infra_retries=0 WHERE id=?", (f"run again: {by}", tid))
        return told(con, pid, f"task {tid} queued again")
    con.execute("UPDATE tasks SET status='cancelled', note=? WHERE id=?", (f"{by}: {choice}", tid))
    if choice == ASK:
        return told(con, pid, f"task {tid} cancelled, " + pack.ask_lab_head(con, t, rec["run"], body.get("happened", ""), f"{by} record {rec['id']}"))
    if choice == STOP and con.execute("SELECT status FROM projects WHERE id=?", (pid,)).fetchone()["status"] in ENDED:
        return f"task {tid} cancelled, the project had ended before"
    if choice == STOP:
        con.execute("UPDATE tasks SET status='cancelled', note=? WHERE project=? AND status IN ('queued','ready','hold','quarantine')", (f"project stopped: {by}", pid))
        con.execute("UPDATE projects SET status='stopped' WHERE id=?", (pid,))
        db.event(con, "project_stopped", pid, by=f"{by} record {rec['id']}")
        return f"task {tid} cancelled, project stopped"
    return f"task {tid} cancelled"
