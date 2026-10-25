"""Owner digest: what needs the owner, what ran, what it cost."""
import json
import time

from . import db, gates


def write(con, pack):
    L = [f"# Factory digest ({time.strftime('%Y-%m-%d %H:%M')})", ""]
    L.append("## Needs the owner")
    n = 0
    for p in con.execute("SELECT * FROM projects"):
        for short, full in (pack.owner_items(con, p) if hasattr(pack, "owner_items") else []):
            n += 1
            L.append(f"{n}. {p['id']}: {short}. {full}")
        g = gates.gate_status(con, pack, p["id"])
        if any("owner verdict" in m for m in g["missing"]):
            n += 1
            L.append(f"{n}. {p['id']}: owner checkpoint at {g['stage']}: sign it in a terminal with factory sign.")
    for r in con.execute("SELECT project, body FROM records WHERE kind='interaction_point' ORDER BY id DESC LIMIT 5"):
        n += 1
        L.append(f"{n}. {r['project']}: {json.loads(r['body'])['question']}")
    if not n:
        L.append("Nothing.")
    L += ["", "## Projects"]
    for p in con.execute("SELECT * FROM projects"):
        L.append(f"- {p['id']} ({p['lab'] or 'adopted'}): stage {p['stage']}, {p['status']}, {p['mode']}")
    L += ["", "## Runs (cost at list price, from the run JSON)", "", "| role | runs | passed | failed | cost USD | est USD | turns avg |", "|---|---|---|---|---|---|---|"]
    for r in con.execute("SELECT role, COUNT(*) n, SUM(outcome='passed') ok, SUM(outcome='failed') bad, ROUND(SUM(cost_usd),2) c, "
                         "ROUND(SUM(est_cost_usd),2) e, ROUND(AVG(turns),1) t FROM runs GROUP BY role"):
        L.append(f"| {r['role']} | {r['n']} | {r['ok']} | {r['bad']} | {r['c']} | {r['e']} | {r['t']} |")
    unk = con.execute("SELECT COUNT(*) FROM runs WHERE cost_usd IS NULL AND ended IS NOT NULL").fetchone()[0]
    if unk:
        L += ["", f"{unk} runs have unknown cost and are not in the cost column."]
    L += ["", f"Forecasts recorded: {con.execute('SELECT COUNT(*) FROM forecasts').fetchone()[0]}, resolved: "
          f"{con.execute('SELECT COUNT(*) FROM forecast_resolutions').fetchone()[0]}.", "",
          "All results are exploratory until the red-team criteria pass."]
    path = db.STATE / "digest.md"
    path.write_text("\n".join(L) + "\n")
    return path
