"""The profile of a team (core/profile.py) as a page of text: `factory teams show <team>`, and docs/teams/<team>.md."""
from . import profile, teams

DOCS = profile.ROOT.parent / "docs" / "teams"
HEADINGS = ["What for", "The way", "People", "Rights", "The sandbox", "Risk"]
plain = lambda n: n.replace("_", " ")
names = lambda xs: ", ".join(plain(x) for x in xs)
dot = lambda t: t[:1].upper() + t[1:].rstrip(".") + "."


def table(head, rows):
    cell = lambda x: str(x).replace("|", "\\|").replace("\n", " ") or " "
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(cell(x) for x in r) + " |" for r in rows), ""]


def way(p):
    kind = {w["name"]: w for w in p["workers"]}
    label = {s["id"]: s["label"] for s in p["steps"]}
    rows, back = [], []
    for s in p["steps"]:
        crew = list(dict.fromkeys([*s["work"], *[n for x in s["other"].values() for n in x.get("work", [])]]))
        out = lambda test: names(n for n in crew if test(kind[n])) or "none"
        rows.append([s["label"] + (f" (only {s['modes'][0]})" if len(s["modes"]) == 1 else ""), out(lambda w: w["kind"] == "agent" and not w["reviews"]), out(lambda w: w["kind"] == "program"), out(lambda w: w["reviews"]),
                     names(s["may_add"]) or "none", s["level"]])
        for b in s["back"]:
            to = label.get(b["to"], "the same stage") if b["to"] != s["id"] else "the same stage"
            back.append(((to, b["when"], b["limit"]), s["label"]))
    joined = {}
    for k, frm in back:
        joined.setdefault(k, []).append(frm)
    return [*table(["Stage", "Agents", "Programs", "Reviewers", "Can be added", "Highest level"], rows), *gates(p), *(["Work can go back:", ""] if joined else []),
            *[f"- From {', '.join(frm)} to {to}: {when}." + (f" Limit: {plain(lim)}." if lim else "") for (to, when, lim), frm in joined.items()], *([""] if joined else []),
            *(["Limits:", "", *[f"- **{plain(n).capitalize()}:** {', '.join(str(v) if k == 'value' else f'{v} {k}' for k, v in x['numbers'].items())}. {dot(x['meaning'])}" for n, x in p["limits"].items()], ""] if p["limits"] else [])]


def gates(p):
    """@relation(SF-LAB-015, scope=function)"""
    who = lambda g: names([g["run"]] if "run" in g else g["agents"] if "agents" in g else [g["who"]]) + (f", {plain(g['decides'])} decides" if "decides" in g else "") + (f". A changed part again: {names(g['later'])}" if "later" in g else "")
    briefs = [f"- **{s['label']}**, {', '.join(g.get('of', [])) or 'the work of the stage'} ({who(g)}): {' '.join(g['brief'].split())}" for s in p["steps"] for g in s["gate"] if "brief" in g]
    rows = [[s["label"], f"{g['kind']}: {who(g)}", ", ".join(g.get("of", [])) or "the work of the stage", dot(g["passes"]) + (f" Only {g['mode']}." if "mode" in g else ""), dot(g.get("fails") or "a new round, or a question")] for s in p["steps"] for g in s["gate"]]
    return ["A stage is done when its gate is passed. All conditions must pass:", "", *table(["Stage", "Condition", "About each", "Passes when", "If not"], rows), *(["What each review looks for. Every reviewer gets this one text after its own prompt, and so does the one who decides. Each takes from it what fits its role:", "", *briefs, ""] if briefs else [])] if rows else ["No stage has a gate: a command moves the work.", ""]


def page(p):
    """@relation(SF-TEAM-001, scope=function)"""
    label, r = {s["id"]: s["label"] for s in p["steps"]}, p["risk"]
    at = lambda xs: ", ".join(label.get(x, x) for x in xs) or "any stage"
    where = lambda w: at(w["steps"]) if w["steps"] else "Judge of questions" if w["core"] else dot(w["outside"])
    ends = [f"{e} ({m})" for m, e in p["ends"].items()]
    agents, programs = ([w for w in p["workers"] if w["kind"] == k] for k in ("agent", "program"))
    out = [f"# Profile of the {p['name']} team", "", f"Made by `factory teams docs` from the settings that the factory runs with. Do not edit it. The form is the same for every team: [Teams](../TEAMS.md#the-profile).", "",
           f"## {HEADINGS[0]}", "", p["purpose"], "",
           f"- **Goes in:** {names(p['in']['starts_with'])}" + (f", or a {names(p['in']['packages'])} of another team" if p["in"]["packages"] else "") + ".",
           f"- **Comes out:** {', '.join(f'`{f}`' for f in p['out']['files']) or 'records in the ledger'}" + (f", as a {plain(p['out']['package'])} for another team" if p["out"]["package"] else "") + ".",
           *([f"- **Ends as:** {', '.join(ends)}."] if ends else []), "",
           f"## {HEADINGS[1]}", "", f"**{p['fresh']}**", "", *way(p),
           f"## {HEADINGS[2]}", "", "Nothing is decided because time passed. An open question stays open. " + ("You set the line up to which AI judges may answer. Without a line you answer everything." if p["judges"] else "This team has no AI judges."), "",
           *table(["When", "Stage", "Level", "Who may answer", "Without an answer"], [[dot(q["when"]), at(q["at"]), q["say"]["level"], q["say"]["who"], q["say"]["silent"]] for q in p["people"]]),
           f"## {HEADINGS[3]}", "", "What a program holds:", "", *[f"- {x['text']}" for x in p["rules"] if x["held"]], "", "What no program holds:", "", *[f"- {x['text']}" for x in p["rules"] if not x["held"]], "",
           "### Agents", "", f"All use the model `{'`, `'.join(sorted({w['model'] for w in agents}))}`. `*` stands for any name, `**` also for folders. A name in `<` and `>` is set for each task." + (f" A list of {p['blocked_addresses']} patterns keeps their web tool away from downloads of data." if p["blocked_addresses"] else ""), "",
           *table(["Agent", "Stage", "Reads", "Writes", "Web", "Starts", "Time", "Money", "Level"], [[plain(w["name"]), where(w), w["say"]["reads"], w["say"]["writes"], w["say"]["web"], w["say"]["runs"], w["say"]["time"], w["say"]["money"], w["level"]] for w in agents]),
           *([f"- **{plain(w['name'])}** does more than read: {dot(w['beyond_reading'])}" for w in agents if w["beyond_reading"]] + [""] if any(w["beyond_reading"] for w in agents) else []),
           "### Programs", "",
           *table(["Program", "Stage", "Writes", "Starts in a sandbox", "Network", "Time", "Level"], [[plain(w["name"]), where(w), w["say"]["writes"], w["say"]["runs"], w["online"].split(". ")[0] or ("no: " + w["offline"] if w["offline"] else "no"), w["say"]["time"],
                                                                                                  f"{w['level']}, after your yes" if w["after_yes"] else w["level"]] for w in programs]),
           "The code shows that a program starts a sandbox or can reach the network, and `factory teams check` demands a word about it. What for, and whether agents wrote the code, is the word of the team's author.", "",
           f"## {HEADINGS[4]}", ""]
    if not p["boxes"]:
        out += ["No program of this team starts a sandbox: none runs code that agents wrote.", ""]
    for b in p["boxes"]:
        out += [f"### {b['name']}", "", f"In `{b['file']}`, for {names(b['used_by'])}. " + (f"The network is off, except in the steps that install packages ({names(b['online_for'])})." if b["online_for"] else "No network."), ""]
        how = {"read": "read", "write": "write", "layer": "write, then it vanishes", "empty": "write, then it vanishes"}
        rows = {}
        for k, x in b["places"].items():
            rows.setdefault((x["what"], "write, in some steps into a layer that vanishes" if {"layer", "write"} <= set(x["how"]) else " or ".join(dict.fromkeys(how[h] for h in x["how"]))), []).append(k)
        out += [*table(["It sees", "What it is", "It may"], [[", ".join(f"`{k}`" for k in ks), what, may] for (what, may), ks in rows.items()]), "Nothing else of this computer is there, also not your home folder.", ""]
        if b["installs"]:
            out += ["The Python packages come from a fixed list with checksums. When they are missing, the program first installs them, outside the sandbox and with the network.", ""]
    out += [f"## {HEADINGS[5]}", "", f"**Highest level without you: {r['level']} of 4** ({p['scale'][str(r['level'])]}), by {names(r['workers'])}.", "",
            *[f"- {w}" for w in r["why"]], *[f"- What holds it: {dot(h)}" for h in r["held_by"]], ""]
    out += [f"Only after your yes: {plain(x['name'])}, level {x['level']}. {x['why']}" for x in r["after_yes"]] + ([""] if r["after_yes"] else [])
    say = {"web": "Uses the web", "files_and_web": "Reads the project and uses the web", "agent_code": "Runs code that agents wrote", "agent_code_online": "Runs it with a way out of this computer", "online": "Programs with network", "pays": "Spends money besides the AI model"}
    out += [*table(["Fact", "Who"], [[say[k], names(v) or "nobody"] for k, v in r["facts"].items()]), "Levels, from these facts:", "",
            *[f"- **{n}:** {p['rule'][str(n)]} {r['count'][str(n)]} of {sum(r['count'].values())} workers." for n in (4, 3, 2, 1)], "", profile.WHY_NOT_ONE, ""]
    return "\n".join(out).rstrip("\n") + "\n"


def pages(root=None):
    """{file: text} for each team in factory/packs."""
    return {(root or DOCS) / f"{n}.md": page(profile.profile(f)) for n, f in teams.folders().items()}


def write():
    """Write the page of each team. Returns the paths."""
    DOCS.mkdir(exist_ok=True)
    out = pages()
    for f, text in out.items():
        f.write_text(text)
    return [str(f.relative_to(profile.ROOT.parent)) for f in out]
