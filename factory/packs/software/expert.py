"""Expert interviews in the software team: what the core (core/experts.py) cannot know. Who asks and who reads stands in EXPERTS in pack.py.

docs/expert/cards.md is written from the ledger by the program and frozen. New cards start a round like a change by the owner, and an
answer to a card may name only requirements that exist. All of it only for projects with the event `interviews_on`.
"""
import os
import re
import subprocess
import tempfile
from pathlib import Path

from ...core import db, experts, interviews
from . import pack

CARDS_FILE = "docs/expert/cards.md"
CARDS_SKIP = "docs/expert/*"     # no part of a code hash: a card changes no program
FROZEN = "expert cards"          # its own reason, so no way back releases it


def check(con, proj, task, out):
    """An answer to a card may name only requirements that exist. The core checks the rest of it."""
    if task["type"] not in pack.EXPERTS["asks"] or not interviews.is_on(con, proj["id"]):
        return []
    known = {r["id"] for r in (pack.newest(con, proj["id"], "requirements")[1] or {}).get("requirements", []) + out.get("requirements", [])}   # an author may return only what it changed
    return [f"{x['card']}: `where` names {', '.join(lost)}, which is no requirement" for x in out.get("expert_cards") or [] if (lost := sorted(set(re.findall(r"\bREQ-\d+\b", x["where"])) - known))]


# ---- new and withdrawn cards -----------------------------------------------------------------------------------------------


def cards_changed(con, proj):
    """The core says that cards are new or withdrawn. It is called again after every run, because nothing may move while one works.
    One round for each cause, started like a change by the owner: the limits of the stage count anew from it."""
    pid = proj["id"]
    if pack.is_lab(proj) or not interviews.is_on(con, pid):
        return ""
    if con.execute("SELECT 1 FROM tasks WHERE project=? AND status='running'", (pid,)).fetchone():
        return "the cards reach the team when the running task ends"
    proj = con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()   # an answer may have moved it
    try:
        write_file(con, proj)
    except (OSError, subprocess.CalledProcessError) as e:   # the agents have the cards in their prompts; the next run's end tries again
        db.event(con, "expert_cards_error", pid, error=f"{type(e).__name__}: {e}"[:300])
    if proj["status"] in ("stopped", "dropped", "reported"):
        return f"the project is {proj['status']}: no work follows"
    if not (todo := interviews.rounds_wanted(con, pid)):
        return ""
    if pack.flow.on(con, pid):   # the author of that stage gets work, beside everything else
        for w in todo:
            kind = "requirement" if interviews.step_no(experts.answering_step(pack, w["stage"])) == 0 else "offer"
            pack.flow.change(con, proj, [], kind, {"error": "cards of an expert are new or withdrawn", "evidence": w["payload"], "rule": "Answer every card in `expert_cards` and change what has to follow from it."})
            interviews.round_started(con, pid, w["key"], f"work for the author of each {kind}")
        return "the author gets the cards"
    if pack.baseline.waiting(con, pid):
        return "the project hangs: the cards wait for your answer to that"
    stage = min((experts.answering_step(pack, w["stage"]) for w in todo), key=interviews.step_no)
    if interviews.step_no(proj["stage"]) < interviews.step_no(stage):
        effect = f"the author at {stage} gets the cards"
    elif proj["stage"] == stage and con.execute("SELECT 1 FROM tasks WHERE project=? AND stage=? AND type=? AND status='queued'", (pid, stage, pack.AUTHOR[stage])).fetchone():
        effect = "the queued round takes the cards"
    else:
        pack.reopen(con, proj, stage, None, {"expert": [w["payload"] for w in todo], "rule": "Answer every card in `expert_cards` and change what has to follow from it."}, owner=True)
        db.event(con, "owner_amendment", pid, effect="expert cards", stage=stage, keys=[w["key"] for w in todo])
        effect = f"one more round at {stage}"
    for w in todo:
        interviews.round_started(con, pid, w["key"], effect)
    return effect


def cards_text(cards):
    """The file of the cards. The quotes stay in the ledger: they are the person's own words, and a product may be given away."""
    line = lambda t: " ".join(t.split()).replace("<", "&lt;")
    out = ["# Expert cards", "", "Written by the program from the ledger. Confirmed statements of a person who knows the field. They bind the subject, not the rules of the factory.", ""]
    for c in cards:
        out += [f"## {c['id']} ({c['strength']}, {c['type']})", "", line(c["statement"]), ""]
        out += [f"- {name}: {line(c[k])}" for k, name in (("reason", "Reason"), ("holds_for", "Holds for"), ("not_for", "Not for"), ("otherwise_when", "Otherwise when"), ("basis", "Basis"), ("referral", "Ask next")) if c[k]]
        out += [f"- Said by: {line(c['role'])}" + ("" if c["expert"] else " (the owner, not as an expert)"), ""]
    return "\n".join(out if cards else [*out, "No card holds at the moment.", ""])


def write_file(con, proj):
    """docs/expert/cards.md as the ledger has it, committed and frozen, also after a way back to a baseline. No run may be at work: main must not
    move under it. Without any card, now or before, there is no file."""
    from ...core.runner import git_cmd, sha_file
    pid, repo = proj["id"], Path(proj["repo"])
    if not interviews.cards(con, pid, all=True):
        return
    text = cards_text(interviews.cards(con, pid)).encode()

    def git(*args, data=None, **env):
        return subprocess.run(git_cmd(repo, *args), input=data, capture_output=True, check=True,
                              env=dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null", **env)).stdout.decode().strip()
    head = git("rev-parse", "HEAD")
    blob = git("hash-object", "-w", "--stdin", data=text)
    if git("ls-tree", "--object-only", head, "--", CARDS_FILE) != blob:
        with tempfile.TemporaryDirectory(dir=repo / ".git") as tmp:   # an index of its own: the files of the main folder are not looked at
            index = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
            git("read-tree", head, **index)
            git("update-index", "--add", "--cacheinfo", f"100644,{blob},{CARDS_FILE}", **index)
            tree = git("write-tree", **index)
        new = git("commit-tree", tree, "-p", head, "-m", "expert cards (program)")
        git("merge", "--ff-only", "-q", new)
        db.event(con, "expert_cards_written", pid, commit=new, cards=[c["id"] for c in interviews.cards(con, pid)])
    sha = sha_file(repo / CARDS_FILE)
    row = con.execute("SELECT sha256, reason FROM frozen WHERE project=? AND path=?", (pid, CARDS_FILE)).fetchone()
    if not row or (row["sha256"], row["reason"]) != (sha, FROZEN):
        pack.freeze(con, proj, [CARDS_FILE], FROZEN, None)
