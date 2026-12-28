"""Forecast resolution and scoring (Phase 7.5).

Forecasts and their resolutions are append-only. The owner resolves, from a terminal: the writer
is the owner identity of the shell, an agent run is refused, and the control plane does not offer it.
The one other writer is the program in forecast_rules.py, for the few cases a ledger record answers without judgement.
A second resolution of the same forecast needs an explicit correction. The scorer reads the newest
resolution per forecast.
"""
import json
import os
import re
import time

from . import db, gates

OUTCOMES = {"0": 0, "1": 1, "void": "void"}   # void: the resolution rule turned out ambiguous
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
MEANINGFUL = 10   # resolved questions before a score means anything
DUE_SHOWN = 15   # due forecasts the digest lists, oldest deadline first; `factory forecasts` lists all


def resolve(con, forecast, outcome, source, correct=None):
    """Record the owner's resolution of one forecast. Returns a result dict as the owner actions do."""
    from .owner_actions import default_writer
    if gates.in_agent() or os.environ.get("CLAUDECODE"):   # as `sign`: only the owner's own shell resolves
        return {"status": "refused", "why": "resolve refused: run it yourself in a terminal, not from an agent run or a Claude session"}
    correct = (correct or "").strip()
    if outcome not in OUTCOMES:
        return {"status": "refused", "why": "the outcome is 0, 1 or void"}
    if not source.strip():
        return {"status": "refused", "why": "a resolution needs --source"}
    con.execute("BEGIN IMMEDIATE")
    try:
        if not con.execute("SELECT 1 FROM forecasts WHERE id=?", (forecast,)).fetchone():
            con.execute("ROLLBACK")
            return {"status": "refused", "why": f"no forecast {forecast}"}
        done = con.execute("SELECT 1 FROM forecast_resolutions r JOIN forecasts f ON f.id=r.forecast JOIN forecasts g "
                           "ON g.project=f.project AND g.statement=f.statement WHERE g.id=?", (forecast,)).fetchone()
        if done and not correct:   # any row of the same question counts
            con.execute("ROLLBACK")
            return {"status": "refused", "why": f"the question of forecast {forecast} is resolved: a new resolution needs --correct \"<reason>\""}
        writer = default_writer()
        con.execute("INSERT INTO forecast_resolutions(forecast, outcome, resolver, note, created) VALUES(?,?,?,?,?)",
                    (forecast, OUTCOMES[outcome], writer, json.dumps({"source": source, "correct": correct}), time.time()))
        db.event(con, "forecast_resolved", None, forecast=forecast, outcome=outcome, writer=writer, correct=correct)
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return {"status": "applied", "forecast": forecast, "outcome": outcome}


def day_end(deadline):
    """End of the deadline day (local time), or None if the deadline is no real YYYY-MM-DD date."""
    try:
        return time.mktime(time.strptime(deadline, "%Y-%m-%d")) + 86400 if DATE.fullmatch(deadline) else None
    except ValueError:
        return None


def questions(con):
    """Forecasts grouped into questions: a question is a distinct (project, statement). Its deadline is the earliest
    valid deadline of its rows, so a later row cannot move it."""
    newest_res = {}
    for r in con.execute("SELECT * FROM forecast_resolutions ORDER BY created, rowid"):
        newest_res[r["forecast"]] = r   # the newest row per forecast counts
    qs = {}
    for f in con.execute("SELECT f.*, p.lab FROM forecasts f LEFT JOIN projects p ON p.id=f.project ORDER BY f.created, f.id"):
        q = qs.setdefault((f["project"], f["statement"]), {"lab": f["lab"] or f["project"], "rows": [], "resolution": None})
        q["rows"].append(f)
        r = newest_res.get(f["id"])
        if r and (q["resolution"] is None or r["created"] >= q["resolution"]["created"]):
            q["resolution"] = r
    for q in qs.values():
        ends = [(day_end(f["deadline"]), f["deadline"]) for f in q["rows"] if day_end(f["deadline"])]
        q["end"], q["deadline"] = min(ends) if ends else (None, None)
    return qs


def score_lines(con, now=None):
    """Digest lines: forecasts due, unreadable deadlines, and the scores per lab and overall."""
    now = now or time.time()
    today = time.strftime("%Y-%m-%d", time.localtime(now))
    qs = questions(con)
    L, unreadable, due, late = [], [], [], []
    for (project, statement), q in qs.items():
        for f in q["rows"]:
            if not day_end(f["deadline"]):
                unreadable.append(f"- forecast {f['id']} ({project}): deadline unreadable ({f['deadline'][:40]})")
            elif q["end"] and f["created"] > q["end"]:
                late.append(f"- forecast {f['id']} ({project}) was written after the question's deadline {q['deadline']}: not scored")
        newest = q["rows"][-1]
        if q["resolution"] is None and q["deadline"] and q["deadline"] <= today:
            due.append((q["deadline"], f"- forecast {newest['id']} ({project}), deadline {q['deadline']}: {statement[:160]}. "
                        f"Resolve it with factory resolve {newest['id']} 0|1|void --source <text>."))
    due = [line for _, line in sorted(due, key=lambda x: x[0])]
    more = [f"- and {len(due) - DUE_SHOWN} more: factory forecasts lists them all"] if len(due) > DUE_SHOWN else []
    L += ["Due (deadline passed, not resolved):"] + (due[:DUE_SHOWN] + more or ["- none"])
    if unreadable:
        L += ["", "Deadlines that are no YYYY-MM-DD date (never shown as due):"] + unreadable
    if late:
        L += ["", "Rows written after their question's deadline:"] + late
    groups = {}
    for (project, statement), q in qs.items():
        for key in (q["lab"], "overall"):
            g = groups.setdefault(key, {"rows": 0, "void": 0, "abandoned": 0, "pairs": []})
            g["rows"] += len(q["rows"])
            res = q["resolution"]
            if res is None:
                if q["deadline"] and q["deadline"] <= today:
                    g["abandoned"] += 1
                continue
            if res["outcome"] == "void":
                g["void"] += 1
                continue
            # the newest row made by the end of the deadline day and before the resolution: hindsight is not scored
            before = [f for f in q["rows"] if f["created"] <= res["created"] and (q["end"] is None or f["created"] <= q["end"])]
            if not before:   # every row came after the deadline or the resolution: listed above, not scored
                continue
            g["pairs"].append((before[-1]["probability"], int(res["outcome"])))
    L += ["", "| group | questions resolved | void | forecast rows | abandoned | Brier | base-rate Brier | skill |", "|---|---|---|---|---|---|---|---|"]
    notes = []
    for key in sorted(k for k in groups if k != "overall") + (["overall"] if "overall" in groups else []):
        g = groups[key]
        n = len(g["pairs"])
        brier = base = skill = "-"
        if n:
            b = sum(o for _, o in g["pairs"]) / n
            bs = sum((p - o) ** 2 for p, o in g["pairs"]) / n
            ref = sum((b - o) ** 2 for _, o in g["pairs"]) / n
            brier, base = f"{bs:.3f}", f"{ref:.3f}"
            skill = f"{1 - bs / ref:.3f}" if ref else "skill undefined: all outcomes equal"
        L.append(f"| {key} | {n} | {g['void']} | {g['rows']} | {g['abandoned']} | {brier} | {base} | {skill} |")
        if n < MEANINGFUL:
            notes.append(f"{key}: {n} resolved questions, score not yet meaningful (fewer than {MEANINGFUL}).")
    if not groups:
        L.append("| overall | 0 | 0 | 0 | 0 | - | - | - |")
        notes.append("overall: 0 resolved questions, score not yet meaningful.")
    L += [""] + notes + ["The base rate is the share of questions resolved 1, taken from the same outcomes. "
                         "It is a reference, not a target."]
    return L
