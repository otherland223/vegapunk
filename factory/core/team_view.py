"""`factory view teams --json`: the teams for the web page.

core/teams.py finds, reads and checks the team folders. This view adds one thing: `about`, the first sentences of an agent's
prompt, so the page can say what a role is, and the profile (core/profile.py): rights, people, sandbox and risk. It opens no ledger and writes nothing. A broken folder never hides the other teams.
"""
import re

from . import profile, teams as T

CONTRACT = 1
SKIP = re.compile(r"^(You have no (write scope|tools)|Write scope)\b")   # what a role may touch stands in team.toml


def about(text, most=300):
    """The first whole sentences of a prompt that say what the role is, at most `most` letters. One very long sentence is cut."""
    parts = [" ".join(p.split()) for p in re.sub(r"<!--.*?-->", "", text, flags=re.S).split("\n\n")]
    parts = [[s for s in re.split(r"(?<=[.?!]) (?=[A-Z\"`])", p) if not SKIP.match(s)] for p in parts if p and p[0] not in "#-*|>`0123456789"]
    parts = [p for p in parts if p]
    out = ""
    for s in next((p for p in parts if p[0].startswith("You are")), parts[0] if parts else []):
        if len(out) + len(s) >= most:
            break
        out += (" " if out else "") + s
    first = next((p[0] for p in parts), "")
    out = out or (first if len(first) < most else first[:most].rsplit(" ", 1)[0] + "…")
    return re.sub(r":$", ".", out.replace("`", ""))


def teams():
    seen, folders, out = T.described(), T.folders(), []
    for t in seen["teams"]:
        if not t["team"]:   # the check found a problem: the page names it and shows no steps
            out.append({"name": t["name"], "problem": " ".join(t["problems"])})
            continue
        for r in t["team"]["roles"].values():
            if r.get("prompt"):   # the check has made sure that the file is there, inside the folder
                r["about"] = about((folders[t["name"]] / r["prompt"]).read_text())
        out.append({**t["team"], "name": t["name"], "startable": t["startable"]})
        if t["name"] in folders:
            try:
                out[-1]["profile"] = profile.profile(folders[t["name"]])
            except T.TeamError as e:   # the team is shown without its rights, and the page says why
                out[-1]["profile_problem"] = " ".join(e.problems)
    return {"contract": CONTRACT, "teams": out, "core_questions": [t for k, t in seen["core_questions"].items() if k != "gpu_rent"]}
