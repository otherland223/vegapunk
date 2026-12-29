"""Translation team: the code that team.toml only names. The core calls these functions (HOOKS in factory/core/teams.py)."""
import json
import time
from pathlib import Path

from factory.core import db

NAME = "translation"
FOLDER = Path(__file__).resolve().parent
FIRST_STAGE = "0-translate"
STAGE_LABELS = ["Translate", "Review"]
STAGES = {"0-translate": {"next": "1-review", "needs": ["translation", "pass:comparison"]},
          "1-review": {"next": "reported", "needs": ["verdict:ACCEPT"]}}
PLANS = {"0-translate": ["translate", "compare"], "1-review": ["review"]}
KIND = {"translate": "translation", "compare": "comparison", "review": "verdict"}
LIMIT = 3
DECIDES = ("rounds_used",)
MORE, STOP = "one more translation", "stop the project"


def result(**fields):
    return {"type": "object", "properties": {"handoff": {"type": "string"}, **fields}, "required": ["handoff", *fields]}


TASK_TYPES = {
    "translate": {"role": "translator", "tools": ["Read", "Write"], "scope": ["translation.md"], "max_turns": 20, "max_budget_usd": 3, "schema": result()},
    "compare": {"role": "runner", "runner_task": True, "tools": [], "scope": [], "max_turns": 0, "max_budget_usd": 0,
                "schema": result(all_pass={"type": "boolean"})},
    "review": {"role": "critic", "tools": ["Read"], "scope": [], "max_turns": 20, "max_budget_usd": 3,
               "schema": result(verdict={"type": "string", "enum": ["ACCEPT", "REVISE"]}, findings={"type": "array", "items": {"type": "string"}})},
}


def compare_task(ctx, folder):
    """A program: it gets the text of build_prompt as JSON and works in the project's folder."""
    count = lambda text: len([p for p in text.split("\n\n") if p.strip()])
    a, b = count(ctx["source"]), count((Path(folder) / "translation.md").read_text())
    return {"handoff": f"{a} paragraphs in the source, {b} in the translation", "all_pass": a == b}


RUNNER_TASKS = {"compare": compare_task}


# ---- the ledger ----

def write(con, project, kind, stage, body, run=None):
    con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                (project, kind, stage, json.dumps(body), run, "runner", time.time()))


def newest(con, project, kind):
    return con.execute("SELECT * FROM records WHERE project=? AND kind=? ORDER BY id DESC LIMIT 1", (project, kind)).fetchone()


# ---- the lab: one charter, one card, one project ----

def on_lab_created(con, lab):
    order, _, source = json.loads(newest(con, lab, "charter")["body"])["text"].partition("\n---\n")
    write(con, lab, "card", "0-question", {"id": "T1", "title": order.strip()[:80], "order": order.strip(), "source": source.strip()})


def spawn_candidates(con, lab):
    return [("T1", "exploratory", "the order of the owner", None)]   # the core makes the project once


def card_record(con, project, card):
    return newest(con, project, "card")


# ---- the work ----

def stage_plan(stage, mode):
    return list(PLANS.get(stage, []))


def build_prompt(con, proj, task, inp):
    """The prompt, and the ids of the records it rests on. The critic opens the translated file itself."""
    row = newest(con, proj["id"], "card")
    card = json.loads(row["body"])
    ctx = json.dumps({"order": card["order"], "source": card["source"], "findings": inp.get("findings", [])}, indent=2)
    used = [row["id"]] + ([newest(con, proj["id"], "translation")["id"]] if task["type"] == "review" else [])
    return (ctx if task["type"] == "compare" else (FOLDER / "prompts" / f"{task['type']}.md").read_text() + "\n" + ctx), used


def check_output(con, proj, task, out, folder):
    return ["translation.md is missing"] if task["type"] == "translate" and not (Path(folder) / "translation.md").is_file() else []


def ingest(con, proj, task, run_id, out):
    write(con, proj["id"], KIND[task["type"]], task["stage"], out, run_id)
    if out.get("all_pass") is False or out.get("verdict") == "REVISE":
        again(con, proj, task["stage"], run_id, out.get("findings") or [out["handoff"]])


def again(con, proj, stage, run_id, findings, more=False):
    """Back to the translator with the findings, or a question to the owner when the rounds are used."""
    pid = proj["id"]
    if not more and con.execute("SELECT COUNT(*) FROM records WHERE project=? AND kind='translation'", (pid,)).fetchone()[0] >= LIMIT:
        return write(con, pid, "interaction_point", stage, {
            "type": "decision", "blocking": True, "raised_by": "runner", "action": "rounds_used", "short": "the translation is still not good enough",
            "question": "; ".join(findings), "findings": findings, "options": [MORE, STOP], "default": STOP}, run_id)
    if stage != "0-translate":
        con.execute("UPDATE projects SET stage='0-translate' WHERE id=?", (pid,))
        db.event(con, "advanced", pid, frm=stage, to="0-translate", by=f"run {run_id}")
    for i, worker in enumerate(PLANS["0-translate"]):
        con.execute("INSERT INTO tasks(project, type, stage, input, created_by, created) VALUES(?,?,?,?,?,?)",
                    (pid, worker, "0-translate", json.dumps({"findings": findings}), f"run {run_id}", time.time() + i * 0.001))


def apply_answer(con, rec, body, choice):
    """The owner's answer, also to the core's question about a project with nothing to do. Returns what changed."""
    proj = con.execute("SELECT * FROM projects WHERE id=?", (rec["project"],)).fetchone()
    if choice == STOP:
        con.execute("UPDATE projects SET status='stopped' WHERE id=?", (proj["id"],))
        return "project stopped"
    again(con, proj, proj["stage"], rec["run"], body.get("findings") or [], more=True)
    return "one more translation is queued"
