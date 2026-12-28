"""Owner digest: what needs the owner, what ran, what it cost, and what oversight found (Phase 7.2).

The window runs from the newest `digest` event to now (7 days on the first run). Nothing here closes
a point or marks anything checked: the digest lists, the owner looks.
"""
import json
import os
import random
import time
from pathlib import Path

from . import db, forecasts, gates, points

FIRST_WINDOW = 7 * 86400
OLD_POINT = 7 * 86400
BACKUP_WARN = 3 * 86400
SAMPLE = 3


def window(con, now):
    last = con.execute("SELECT body, created FROM events WHERE kind='digest' ORDER BY id DESC LIMIT 1").fetchone()
    if not last:
        return now - FIRST_WINDOW
    return json.loads(last["body"] or "{}").get("end", last["created"])


def open_points(con):
    """Interaction points without an answer, oldest first."""
    out = []
    for r in con.execute("SELECT * FROM records WHERE kind='interaction_point' ORDER BY id"):
        b = json.loads(r["body"])
        if b.get("status") != "applied":
            out.append((r, b))
    return out


def last_oversee(con):
    """The steps of the newest oversee run (events with the same `run`), oldest first."""
    rows = [json.loads(e["body"]) for e in con.execute("SELECT body FROM events WHERE kind='oversee_step' ORDER BY id")]
    return [b for b in rows if b.get("run") == rows[-1].get("run")] if rows else []


def oversight_lines(con, now):
    L = [f"- {b.get('step')}: {b.get('outcome')}" + (f" ({b['reason']})" if b.get("reason") else "") for b in last_oversee(con)]
    if not L:
        L = ["- no oversee run yet"]
    b = con.execute("SELECT created FROM events WHERE kind='backup' ORDER BY id DESC LIMIT 1").fetchone()
    if not b:
        L.append("- WARNING: no backup recorded yet")
    elif now - b["created"] > BACKUP_WARN:
        L.append(f"- WARNING: the newest backup is {(now - b['created']) / 86400:.1f} days old")
    return L


def outlier_lines(con, pack, since, now):
    runs = con.execute("SELECT u.*, t.type, t.project FROM runs u JOIN tasks t ON t.id=u.task WHERE u.started>=? AND u.started<=?",
                       (since, now)).fetchall()

    def line(r, why):
        return f"- run {r['id']} ({r['project']}, {r['type']}, {r['role']}): {why}, cost {r['cost_usd']}, turns {r['turns']}"
    L = ["Highest cost:"] + [line(r, "top cost") for r in sorted((r for r in runs if r["cost_usd"] is not None),
                                                                 key=lambda r: -r["cost_usd"])[:5]]
    L += ["Most turns:"] + [line(r, "top turns") for r in sorted((r for r in runs if r["turns"] is not None), key=lambda r: -r["turns"])[:5]]
    cap = []
    for r in runs:   # runner tasks have no turns or budget (0), so they never count as at their cap
        tt = getattr(pack, "TASK_TYPES", {}).get(r["type"], {})
        if tt.get("max_turns") and r["turns"] is not None and r["turns"] >= tt["max_turns"]:
            cap.append(line(r, f"reached max_turns {tt['max_turns']}"))
        elif tt.get("max_budget_usd") and r["cost_usd"] is not None and r["cost_usd"] >= tt["max_budget_usd"]:
            cap.append(line(r, f"reached max_budget_usd {tt['max_budget_usd']}"))
    L += ["At their cap:"] + (cap or ["- none"])
    return L


def sample_lines(con, since, now, seed):
    """Records for the owner to look at: points that someone other than the owner answered, and lab head approvals."""
    rng = random.Random(seed)
    answered = []
    for d in con.execute("SELECT d.id, d.record, d.writer, d.project FROM decisions d JOIN records r ON r.id=d.record "
                         "WHERE r.kind='interaction_point' AND d.created>=? AND d.created<=? ORDER BY d.id", (since, now)):
        if not str(d["writer"] or "").startswith("owner:"):   # lab head, runner, claude-session, operator:claude
            answered.append(f"- interaction point {d['record']} ({d['project']}), answered by {d['writer']} (decision {d['id']}): please look at it.")
    approved = []
    for r in con.execute("SELECT id, project, body FROM records WHERE kind='shortlist' AND writer='runner' AND created>=? AND created<=? ORDER BY id",
                         (since, now)):
        for c in json.loads(r["body"]).get("exploratory_approved", []):
            approved.append(f"- shortlist record {r['id']} ({r['project']}): the lab head approved {c} as exploratory. Please look at it.")
    L = [f"Seed {seed} (from os.urandom). Nothing here is marked as checked."]
    L += ["Answered by someone other than the owner:"] + (rng.sample(answered, min(SAMPLE, len(answered))) or ["- none in the window"])
    L += ["Lab head approvals:"] + (rng.sample(approved, min(SAMPLE, len(approved))) or ["- none in the window"])
    return L


def stale_lines(con, now):
    """Open points older than 7 days, and open points that a newer one or a stage change made stale. Listed, never closed."""
    pts = open_points(con)
    stage = {p["id"]: p["stage"] for p in con.execute("SELECT id, stage FROM projects")}
    old = [f"- point {r['id']} ({r['project']}), {(now - r['created']) / 86400:.0f} days open: {(b.get('short') or b.get('question', ''))[:140]}"
           for r, b in pts if now - r["created"] > OLD_POINT]
    stale = []
    for r, b in pts:
        newer = b.get("action") and any(r2["id"] > r["id"] and r2["project"] == r["project"] and b2.get("action") == b["action"]
                                        for r2, b2 in pts)
        if newer:
            stale.append(f"- point {r['id']} ({r['project']}): a newer open point has the same action {b['action']}")
        elif r["stage"] and r["project"] in stage and r["stage"] != stage[r["project"]]:
            stale.append(f"- point {r['id']} ({r['project']}): raised at {r['stage']}, the project is now at {stage[r['project']]}")
    return ["Open for more than 7 days:"] + (old or ["- none"]) + ["Stale:"] + (stale or ["- none"])


OWNER_WEEKS = 8


def owner_time_lines(con, now, weeks=OWNER_WEEKS):
    """Owner actions per ISO week with their channel, the minutes the owner stated, and the operator actions (the same
    commands by any other writer, never counted for the owner) (8.3). Minutes come only from --minutes: they are
    never derived from the times between events."""
    from .owner_actions import CHANNELS
    by_week = {}
    for e in con.execute("SELECT kind, body, created FROM events WHERE kind IN ('owner_action', 'operator_action') AND created<=? ORDER BY id",
                         (now,)):
        b = json.loads(e["body"] or "{}")
        w = by_week.setdefault(time.strftime("%G-W%V", time.localtime(e["created"])),
                               {"n": 0, "with": 0, "minutes": 0.0, "operator": 0, **{c: 0 for c in CHANNELS}})
        if e["kind"] == "operator_action":
            w["operator"] += 1
            continue
        w["n"] += 1
        w[b.get("channel") if b.get("channel") in CHANNELS else "cli"] += 1
        if b.get("minutes") is not None:
            w["with"] += 1
            w["minutes"] += float(b["minutes"])
    if not by_week:
        return ["- no owner actions recorded yet"]
    L = ["| week | owner actions | CLI | control plane | relay | actions with minutes | minutes stated | operator actions |",
         "|---|---|---|---|---|---|---|---|"]
    for wk in sorted(by_week)[-weeks:]:
        w = by_week[wk]
        L.append(f"| {wk} | {w['n']} | {w['cli']} | {w['control plane']} | {w['relay']} | {w['with']} | {w['minutes']:g} | {w['operator']} |")
    L += ["", "Minutes are only what the owner stated with --minutes. Actions without minutes count as actions only. "
              "Operator actions are the same commands by a writer that is not the owner (builder, operator, the pilot unit)."]
    return L


def write(con, pack, now=None, state=None):
    """Write STATE/digest.md and its dated copy, and a `digest` event that ends the window."""
    now = now or time.time()
    state = Path(state or db.STATE)
    since = window(con, now)
    seed = int.from_bytes(os.urandom(4), "big")   # printed, so a sample can be drawn again
    L = [f"# Vegapunk digest ({time.strftime('%Y-%m-%d %H:%M', time.localtime(now))})", "",
         f"Window: {time.strftime('%Y-%m-%d %H:%M', time.localtime(since))} to now.", ""]
    L += ["## Oversight steps"] + oversight_lines(con, now)
    L += ["", "## Needs the owner"]
    n = 0
    for p in con.execute("SELECT * FROM projects"):
        for short, full in (pack.owner_items(con, p) if hasattr(pack, "owner_items") else []):
            n += 1
            L.append(f"{n}. {p['id']}: {short}. {full}")
        g = gates.gate_status(con, pack, p["id"])
        if any("owner verdict" in m for m in g["missing"]):
            n += 1
            L.append(f"{n}. {p['id']}: owner checkpoint at {g['stage']}: sign it in a terminal with factory sign.")
    for r, b in open_points(con):   # open points only: an answered point needs nothing more
        n += 1
        L.append(f"{n}. {r['project']} (point {r['id']}): {b.get('question') or b.get('short', '')}")
        L += points.advice_lines(b)
    if not n:
        L.append("Nothing.")
    L += ["", "## Projects"]
    for p in con.execute("SELECT * FROM projects"):
        L.append(f"- {p['id']} ({p['lab'] or 'adopted'}): stage {p['stage']}, {p['status']}, {p['mode']}")
    L += ["", "## Runs (cost at list price, from the run JSON)", "", "| role | runs | passed | failed | paused | cost USD | est USD | turns avg |", "|---|---|---|---|---|---|---|---|"]
    for r in con.execute(f"SELECT role, COUNT(*) n, SUM(outcome='passed') ok, SUM(outcome='failed' AND NOT {db.paused_sql()}) bad, SUM({db.paused_sql()}) paused, ROUND(SUM(cost_usd),2) c, "
                         "ROUND(SUM(est_cost_usd),2) e, ROUND(AVG(turns),1) t FROM runs u GROUP BY role"):
        L.append(f"| {r['role']} | {r['n']} | {r['ok']} | {r['bad']} | {r['paused']} | {r['c']} | {r['e']} | {r['t']} |")
    unk = con.execute("SELECT COUNT(*) FROM runs WHERE cost_usd IS NULL AND ended IS NOT NULL").fetchone()[0]
    if unk:
        L += ["", f"{unk} runs have unknown cost and are not in the cost column."]
    L += ["", "## Outliers in the window"] + outlier_lines(con, pack, since, now)
    L += ["", "## Audit sample"] + sample_lines(con, since, now, seed)
    L += ["", "## Old and stale points"] + stale_lines(con, now)
    L += ["", "## Owner time (per week)"] + owner_time_lines(con, now)
    L += ["", "## Forecasts"] + forecasts.score_lines(con, now)
    if hasattr(pack, "reverify_lines"):
        L += ["", "## Re-verify"] + pack.reverify_lines(con, now)
    L += ["", "All results are exploratory until the red-team criteria pass."]
    text = "\n".join(L) + "\n"
    path = state / "digest.md"
    path.write_text(text)
    (state / "digests").mkdir(exist_ok=True)
    (state / "digests" / time.strftime("%Y-%m-%d-%H%M%S.md", time.localtime(now))).write_text(text)   # each window keeps its own file
    db.event(con, "digest", None, start=since, end=now, seed=seed)
    return path
