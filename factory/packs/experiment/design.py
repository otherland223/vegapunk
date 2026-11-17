"""Design records (E1): one per experiment, written before any trial, reviewed, signed by the owner, frozen.

A design spec (the owner's choices) becomes `designs/<id>/design.json` plus `design.md` in the experiment project
repo once its task set is generated: the task list with every hash, the harness code hash and the seeded trial
order are added. The sha256 of design.json is the design sha. Trials check it, the critic reviews it, the owner
signs it with `factory sign <project> design design:<id>:<sha> approve`, and the files are frozen in the ledger.

Appended system prompts (Lab C cards Z08 agent names, Z09 handover format): a cell may set `append_system_prompt`
(text the pinned binary gets as --append-system-prompt) and `agent_names` ({role: name}, filled into every
`{{name:<role>}}` of the text). The design may set `prompt_length_match` ({unit: chars or chars_div4,
max_rel_diff, groups: [[cell ids]]}, default one group of the cells with agent_names, no check below 2): a design
whose name conditions differ in prompt length by more than max_rel_diff of the longest is refused. chars_div4 is
ceil(chars / 4), not a tokenizer count: real token counts come from the pilot. build() records `prompt_lengths`
(chars, chars_div4, sha256) per cell, and every trial record carries the text, its length and sha. A prompt that
names a grade file or a hidden test is refused. design.py is part of the harness sha, so the prompt code is pinned.

Task families (Z09): `taskgen.family` names the generator, "v1" (default, taskgen.py), "q" (taskgen_seq.py, the
sequential family Q, alias "z91-q-v1") or "q2" (taskgen_seq2.py, the hard variant of Q, alias "z91-q2-v1"). All are in
HARNESS_FILES. A spec may give `taskgen.generator_sha256`, which must
match the pack's file. Replicates: `replicates` (1 to 5, default 1) runs every (task, cell) pair that many times. Each
replicate r has its own seeded order block (replicate 1 keeps the seed of a design without replicates), and every order
entry and trial carries its replicate. A spec without `replicates` gives the same design record as before (every trial
record now carries `replicate`, 1 by default). The spend stop (stop.spend_usd, E6) is one ceiling for the whole design,
not one per replicate: trials run in the design order, replicate by replicate, so a stop can cut the later replicates
(replicate is confounded with time). design_warnings() names a stop below the trial count times a given
cost_per_cell_usd estimate. `taskgen.size` keys and bounds are checked per family (SIZE_BOUNDS).

Task strata (the main study): `taskgen.strata` is an optional list of {id, seed, n, size, cells}. Each stratum is generated
with its own seed and size by the family's generator, its tasks carry `stratum`, and `taskgen.n` must be the sum of
the strata's n (seed and size at the top are then not used and may be left out). A stratum may name `cells`: only
those cells run on its tasks (a between-task factor, for example worker access). The trial order is one seeded
shuffle of all allowed (task, cell) pairs, so the strata interleave in time. A stratum may set `block` (1, 2, ...):
then the trials of block 1 come first in the order (in their own seeded shuffle), then block 2, and so on, and every
order entry carries its block. A staged study is then one design: `schedule --limit <trials of block 1>` queues
exactly block 1. Design key `order_unit` "task" orders whole tasks (the cells of a task together, in their own
seeded order), so a spend stop or a --limit cuts at most one task. Without strata nothing changes.

Worker access (the main study): a subagent cell may set `worker_access` to "docs" (the default, as before) or
"restricted": the harness then adds a PreToolUse hook (sandbox/worker_guard.py, in HARNESS_FILES) that limits
the workers, never the main agent, to app/ (harness.py, worker_activity and access_problems).
"""
import hashlib
import json
import random
import re
from pathlib import Path

from . import taskgen, taskgen_seq, taskgen_seq2

GRADE_FILES = taskgen.GRADE_FILES

ID = re.compile(r"[a-z0-9][a-z0-9-]{1,40}")
SONNET = "claude-sonnet-5-5"   # the current Sonnet (claude-api skill, models table cached 2026-10-06)
PRICES_SONNET = {"input": 2.0, "output": 10.0, "cache_read": 0.2, "cache_write": 2.5,
                 "date": "2026-10-06", "note": "per million tokens; cache_write assumed 1.25 x input [unverified]"}
HARNESS_FILES = ("harness.py", "grading.py", "proxy.py", "sandbox/launch.py", "sandbox/grade.py", "taskgen.py", "taskgen_seq.py", "taskgen_seq2.py", "design.py",
                 "sandbox/worker_guard.py")
CELL_KEYS = {"id", "model", "effort", "autocompact", "subagents", "subagent_model", "env", "append_system_prompt", "agent_names",
             "worker_access"}
ACCESS = ("docs", "restricted")
STRATUM_KEYS = {"id", "seed", "n", "size", "cells", "block"}
PLACEHOLDER = re.compile(r"\{\{name:([a-z][a-z0-9_-]{0,30})\}\}")
ROLE = re.compile(r"[a-z][a-z0-9_-]{0,30}")
APPEND_MAX_CHARS = 20000
PROMPT_MAX_BYTES = 100000   # the substituted prompt as the binary gets it, UTF-8
NAME_FORBIDDEN = set(";={}\n")
UNITS = ("chars", "chars_div4")
FAMILIES = {"v1": ("taskgen.py", taskgen), "q": ("taskgen_seq.py", taskgen_seq), "q2": ("taskgen_seq2.py", taskgen_seq2)}
FAMILY_ALIASES = {"v1": "v1", "factory-taskgen-v1": "v1", "q": "q", "z91-q-v1": "q", "q2": "q2", "z91-q2-v1": "q2"}
MAX_REPLICATES = 5
assert taskgen_seq.GRADE_FILES == taskgen_seq2.GRADE_FILES == taskgen.GRADE_FILES   # one grade allowlist for all families (E3)


# taskgen.size per family: {key: (lowest, highest)}, whole numbers. 36 = len(WORDS) of both generators: every stage
# needs its own name (q draws names[i] for stage i, v1 samples stages + stages * decoys names and drops the rest).
SIZE_BOUNDS = {"v1": {"stages": (1, 36), "decoys": (0, 10), "amendments": (0, 20), "filler": (1, 20), "notes": (0, 20)},
               "q": {"stages": (2, 36), "decoys": (0, 10), "amendments": (0, 20), "filler": (1, 20), "notes": (0, 20)},
               # q2: stages + decoys <= 36 names (checked in size_problems); every key is optional (DEFAULT_SIZE)
               "q2": {"stages": (2, 30), "steps": (1, 2), "decoys": (0, 20), "superseded": (0, 30), "amendments": (0, 40),
                      "withdrawals": (0, 20), "reinstated": (0, 10), "planned": (0, 10), "errata": (0, 20), "indirect": (0, 20),
                      "decoy_amendments": (0, 20), "filler": (1, 20), "notes": (0, 20), "conv_c": (0, 30), "conv_h": (0, 30),
                      "conv_z": (0, 30)}}


def family_of(tg):
    """The family key ('v1' or 'q') a taskgen block names, or None for an unknown family or a taskgen that is not an
    object. No taskgen or no family: 'v1'."""
    if tg is None:
        return "v1"
    if not isinstance(tg, dict):
        return None
    f = tg.get("family", "v1")
    return FAMILY_ALIASES.get(f) if isinstance(f, str) else None


def generator(tg):
    """The generator module of a taskgen block. Raises ValueError for an unknown family."""
    f = family_of(tg)
    if f is None:
        raise ValueError(f"unknown taskgen.family {tg.get('family') if isinstance(tg, dict) else tg!r}")
    return FAMILIES[f][1]


def size_problems(family, size):
    """Unknown keys, missing or out-of-bounds values of taskgen.size for the family (SIZE_BOUNDS)."""
    b = SIZE_BOUNDS[family]
    if not isinstance(size, dict):
        return [f"taskgen.size: an object with {sorted(b)}"]
    p = [f"taskgen.size: unknown keys {sorted(set(size) - set(b))} for family {family} (keys {sorted(b)})"] if set(size) - set(b) else []
    for k, (lo, hi) in sorted(b.items()):
        v = size.get(k)
        if k in size and (isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi):
            p.append(f"taskgen.size.{k}: a whole number from {lo} to {hi} for family {family}, not {v!r}")
    if family == "q2" and not p:
        full = {**taskgen_seq2.DEFAULT_SIZE, **size}
        if full["stages"] + full["decoys"] > len(taskgen_seq2.WORDS):
            p.append(f"taskgen.size: stages + decoys at most {len(taskgen_seq2.WORDS)} for family q2 (one name each)")
    return p


def planned_cost(cost_per_cell, cell_ids, n_per_cell):
    """The planned subject cost of a design from a cost_per_cell_usd estimate (one number for every cell, or
    {cell id: USD}), or None when no usable estimate is given."""
    if isinstance(cost_per_cell, (int, float)) and not isinstance(cost_per_cell, bool):
        return cost_per_cell * n_per_cell * len(cell_ids)
    if isinstance(cost_per_cell, dict) and cell_ids and all(
            isinstance(cost_per_cell.get(c), (int, float)) and not isinstance(cost_per_cell.get(c), bool) for c in cell_ids):
        return sum(cost_per_cell[c] for c in cell_ids) * n_per_cell
    return None


def spend_warning(stop_usd, cost_per_cell, cell_ids, n_per_cell):
    est = planned_cost(cost_per_cell, cell_ids, n_per_cell)
    if est is None or not isinstance(stop_usd, (int, float)) or stop_usd >= est:
        return None
    return (f"stop.spend_usd {stop_usd} USD is below the planned cost of {est:.2f} USD ({n_per_cell} trials per cell, "
            "cost_per_cell_usd): the spend stop will cut the design, the later replicates first")


def design_warnings(spec):
    """What a usable spec may get wrong without being refused (shown by add_design and in design.md)."""
    if not isinstance(spec, dict) or not isinstance(spec.get("taskgen"), dict):
        return []
    tg, cells = spec["taskgen"], [c["id"] for c in spec.get("cells") or [] if isinstance(c, dict) and isinstance(c.get("id"), str)]
    r = replicates_of(spec)
    if not isinstance(tg.get("n"), int) or isinstance(r, bool) or not isinstance(r, int):
        return []
    if tg.get("strata") and any("cells" in x for x in tg["strata"] if isinstance(x, dict)):
        try:
            est, by = 0.0, {c: 0 for c in cells}
            for x in tg["strata"]:
                for c in x.get("cells") or cells:
                    by[c] += x["n"] * r
            cpc = spec.get("cost_per_cell_usd")
            est = sum((cpc if isinstance(cpc, (int, float)) else cpc[c]) * k for c, k in by.items())
        except (TypeError, KeyError, AttributeError):
            return []
        stop = (spec.get("stop") or {}).get("spend_usd")
        if isinstance(stop, (int, float)) and stop < est:
            return [f"stop.spend_usd {stop} USD is below the planned cost of {est:.2f} USD (strata, cost_per_cell_usd): "
                    "the spend stop will cut the design"]
        return []
    w = spend_warning((spec.get("stop") or {}).get("spend_usd"), spec.get("cost_per_cell_usd"), cells, tg["n"] * r)
    return [w] if w else []


def generator_sha(family):
    return hashlib.sha256((Path(__file__).resolve().parent / FAMILIES[family][0]).read_bytes()).hexdigest()


def replicates_of(spec):
    return spec.get("replicates", 1) if isinstance(spec, dict) else 1


def strata_of(tg):
    """The task strata of a taskgen block: its `strata` list, or one stratum (id None) from seed, n and size."""
    if isinstance(tg, dict) and tg.get("strata") is not None:
        return tg["strata"]
    tg = tg if isinstance(tg, dict) else {}
    return [{"id": None, "seed": tg.get("seed"), "n": tg.get("n"), "size": tg.get("size")}]


def strata_problems(tg, cell_ids):
    st = tg.get("strata")
    if st is None:
        return []
    if not isinstance(st, list) or not st or not all(isinstance(x, dict) for x in st):
        return ["taskgen.strata: a non-empty list of {id, seed, n, size, cells}"]
    p, ids, seeds = [], [], []
    for x in st:
        if set(x) - STRATUM_KEYS or not {"id", "seed", "n", "size"} <= set(x):
            p.append(f"taskgen.strata: each stratum has keys id, seed, n, size and an optional cells, not {sorted(x)}")
            continue
        if not ID.fullmatch(str(x["id"])):
            p.append(f"taskgen.strata: id {x['id']!r}: lower case letters, digits and dashes")
        if isinstance(x["seed"], bool) or not isinstance(x["seed"], int):
            p.append(f"taskgen.strata {x['id']}: seed is a whole number")
        if isinstance(x["n"], bool) or not isinstance(x["n"], int) or x["n"] < 1:
            p.append(f"taskgen.strata {x['id']}: n is a whole number of at least 1")
        if "block" in x and (isinstance(x["block"], bool) or not isinstance(x["block"], int) or x["block"] < 1):
            p.append(f"taskgen.strata {x['id']}: block is a whole number of at least 1")
        if "cells" in x and (not isinstance(x["cells"], list) or not x["cells"] or not set(x["cells"]) <= set(cell_ids)
                             or len(set(x["cells"])) != len(x["cells"])):
            p.append(f"taskgen.strata {x['id']}: cells is a non-empty list of distinct cell ids of this design")
        ids.append(x["id"])
        seeds.append(x["seed"])
    if len(set(map(str, ids))) != len(ids):
        p.append("taskgen.strata: ids must be unique")
    if len(set(map(str, seeds))) != len(seeds):
        p.append("taskgen.strata: seeds must be unique (task ids come from the seed)")
    if not p and any("block" in x for x in st) and not all("block" in x for x in st):
        p.append("taskgen.strata: either every stratum has a block or none")
    if not p and tg.get("n") != sum(x["n"] for x in st):
        p.append(f"taskgen.n must be the sum of the strata's n ({sum(x['n'] for x in st)})")
    if not p:
        used = set().union(*[set(x.get("cells") or cell_ids) for x in st])
        if set(cell_ids) - used:
            p.append(f"taskgen.strata: cells {sorted(set(cell_ids) - used)} run on no stratum")
    return p


def write_taskset(tg, root, licence, register_row):
    """Generate the task set of a taskgen block under root and return the task list. With strata, every task carries
    its stratum id. Raises ValueError if two tasks get the same id."""
    gen, out = generator(tg), []
    for x in strata_of(tg):
        tasks = gen.write_taskset(root, x["seed"], x["n"], x["size"], licence, register_row)
        if x["id"] is not None:
            for t in tasks:
                t["stratum"] = x["id"]
        out += tasks
    ids = [t["id"] for t in out]
    if len(set(ids)) != len(ids):
        raise ValueError("taskgen.strata: two tasks have the same id")
    return out


def allowed_cells(spec, tasks):
    """{task id: allowed cell ids} from the strata's cells, or None when every cell runs on every task."""
    st = (spec.get("taskgen") or {}).get("strata")
    if not st or not any("cells" in x for x in st):
        return None
    cells = [c["id"] for c in spec["cells"]]
    by = {x["id"]: x.get("cells") or cells for x in st}
    return {t["id"]: by[t["stratum"]] for t in tasks}


def blocks_of(spec, tasks):
    """{task id: block} from the strata's blocks, or None when the strata have no blocks."""
    st = (spec.get("taskgen") or {}).get("strata")
    if not st or not all("block" in x for x in st):
        return None
    by = {x["id"]: x["block"] for x in st}
    return {t["id"]: by[t["stratum"]] for t in tasks}


def planned_trials(spec):
    """Trials per replicate: (task, cell) pairs the strata allow."""
    tg = spec["taskgen"]
    cells = [c["id"] for c in spec.get("cells") or [] if isinstance(c, dict)]
    st = tg.get("strata")
    if not st:
        return tg["n"] * len(cells)
    return sum(x["n"] * len(x.get("cells") or cells) for x in st)
# grader leak (E3): a prompt must not name the grade files or the hidden tests. The names of the stage tests depend on
# the generated task set and are checked in pack.add_design (leak_problems); these are fixed for every task set.
GRADE_PATH = re.compile(r"app/[\w./*-]*\.py")
LEAK_FIXED = ("cases.json", "test_pipeline_")


def _utf8(s):
    try:
        s.encode("utf-8")
        return True
    except UnicodeError:
        return False


def _text_ok(s):
    return isinstance(s, str) and "\x00" not in s and _utf8(s)


def _name_ok(v):
    return _text_ok(v) and v.strip() != "" and len(v) <= 80 and v.isprintable() and not NAME_FORBIDDEN & set(v)


def cell_system_prompt(cell):
    """The text a cell appends to Claude Code's system prompt (--append-system-prompt), with every `{{name:<role>}}`
    replaced by that role's name from the cell's agent_names. Empty string: the flag is not passed. Never raises."""
    names = cell.get("agent_names") if isinstance(cell, dict) else None
    names = names if isinstance(names, dict) else {}
    text = cell.get("append_system_prompt") if isinstance(cell, dict) else None
    if not isinstance(text, str):
        return ""
    return PLACEHOLDER.sub(lambda m: str(names.get(m.group(1), m.group(0))), text)


def chars_div4(text):
    """ceil(chars / 4). Not a tokenizer count: real token counts come from the pilot's usage records."""
    return -(-len(text) // 4)


def prompt_record(cell):
    """Length and hash of the cell's appended system prompt as the binary gets it. chars_div4 is ceil(chars / 4),
    not a tokenizer count."""
    t = cell_system_prompt(cell)
    return {"chars": len(t), "chars_div4": chars_div4(t),
            "sha256": hashlib.sha256(t.encode("utf-8", "surrogatepass")).hexdigest()}


def prompt_lengths(cells):
    return {c["id"]: prompt_record(c) for c in cells}


def leak_problems(cells, hidden_names=()):
    """A cell prompt that names a grade file path, the hidden test cases file or a hidden test is refused (E3)."""
    p = []
    for c in cells:
        t = cell_system_prompt(c)
        if not t:
            continue
        hits = sorted({m.group(0) for m in GRADE_PATH.finditer(t)} | {g for g in GRADE_FILES if g in t}
                      | {x for x in LEAK_FIXED if x in t} | {n for n in hidden_names if n and n in t})
        if hits:
            p.append(f"cell {c.get('id')}: append_system_prompt names grade files or hidden tests {hits[:5]}")
    return p


def prompt_problems(spec):
    """The cells' appended prompts: text and names are clean UTF-8 text, placeholders resolve, the substituted prompt
    fits, it does not name the grader, and the cells of each length-match group (default: the cells with agent_names)
    have prompt lengths within prompt_length_match.max_rel_diff of the longest. Never raises."""
    p = []
    raw = spec.get("cells") if isinstance(spec, dict) else None
    raw = raw if isinstance(raw, list) else []
    cells = []
    for c in raw:
        if not isinstance(c, dict):
            p.append("cells: each cell is an object")
        elif not isinstance(c.get("id"), str):
            p.append(f"cell {c.get('id')!r}: the id is text")
        else:
            cells.append(c)
    for c in cells:
        a, n = c.get("append_system_prompt"), c.get("agent_names")
        if a is not None and (not _text_ok(a) or len(a) > APPEND_MAX_CHARS):
            p.append(f"cell {c['id']}: append_system_prompt is UTF-8 text without NUL of at most {APPEND_MAX_CHARS} characters")
            continue
        if n is not None and (not isinstance(n, dict) or not all(isinstance(k, str) and ROLE.fullmatch(k) and _name_ok(v)
                                                                  for k, v in n.items())):
            p.append(f"cell {c['id']}: agent_names is {{role: name}}, role in lower case letters, digits, _ and -, "
                     "name non-empty printable UTF-8 text of at most 80 characters without ; = { } or a line break")
            continue
        miss = sorted(set(PLACEHOLDER.findall(a or "")) - set(n or {}))
        if miss:
            p.append(f"cell {c['id']}: append_system_prompt names roles {miss} that agent_names does not give")
        if n and not a:
            p.append(f"cell {c['id']}: agent_names without an append_system_prompt that uses them")
        t = cell_system_prompt(c)
        if not miss and "{{name:" in t:
            p.append(f"cell {c['id']}: append_system_prompt has a malformed {{{{name:<role>}}}} placeholder")
        if len(t.encode("utf-8", "surrogatepass")) > PROMPT_MAX_BYTES:
            p.append(f"cell {c['id']}: the substituted append_system_prompt is over {PROMPT_MAX_BYTES} UTF-8 bytes")
    if p:
        return p
    p += leak_problems(cells)
    lm = spec.get("prompt_length_match")
    if lm is None:
        return p
    mrd = lm.get("max_rel_diff") if isinstance(lm, dict) else None
    if not isinstance(lm, dict) or lm.get("unit") not in UNITS or isinstance(mrd, bool) \
            or not isinstance(mrd, (int, float)) or not 0 <= mrd < 1:
        return p + ["prompt_length_match: {unit: chars or chars_div4, max_rel_diff: 0 to below 1, groups: [[cell ids]]}"]
    ids = {c["id"] for c in cells}
    groups = lm.get("groups")
    if groups is None:
        named = sorted(c["id"] for c in cells if c.get("agent_names"))
        groups = [named] if len(named) >= 2 else []
    elif not isinstance(groups, list) or not groups or not all(
            isinstance(g, list) and len(g) >= 2 and all(isinstance(i, str) for i in g) and len(set(g)) == len(g)
            and set(g) <= ids for g in groups):
        return p + ["prompt_length_match.groups: lists of at least 2 distinct cell ids of this design"]
    byid = {c["id"]: c for c in cells}
    for g in groups:
        vals = sorted((prompt_record(byid[i])[lm["unit"]], i) for i in g)
        (lo, lo_id), (hi, hi_id) = vals[0], vals[-1]
        if hi and (hi - lo) / hi > mrd:
            p.append(f"prompt_length_match: cell {lo_id} has {lo} and cell {hi_id} {hi} {lm['unit']}, more than "
                     f"{mrd:.0%} apart")
    return p


def c1_template(design_id="c1-v1", pilot=False, binary="", version=""):
    """A template of a design with six cells."""
    cells = []
    for ac in (50000, 150000, "off"):
        for sub in (False, True):
            env = {"CLAUDE_CODE_SUBAGENT_MODEL": SONNET} if sub else {}
            if ac == "off":
                env["DISABLE_COMPACT"] = "1"
            cells.append({"id": f"ac-{ac if ac == 'off' else str(ac // 1000) + 'k'}-sub-{'on' if sub else 'off'}",
                          "model": SONNET, "effort": "high", "autocompact": ac, "subagents": sub,
                          "subagent_model": SONNET if sub else None, "env": env})
    return {
        "id": design_id, "question": "example question", "pilot": pilot,
        "claude": {"version": version, "binary": binary},
        "window_tokens": 200000,
        "cells": cells,
        "background_models": [],
        "primary_contrast": {"example question": "pass rate of one setting against another, paired by task"},
        "mediators": ["compactions"],
        "outcomes": {"primary": "all_pass: every hidden test passed (0 or 1), from grading.tests",
                     "secondary": {"share_passed": "grading.passed / grading.total",
                                   "total_tokens": "usage.main + usage.subagents, from the trajectory",
                                   "cost_usd": "result.total_cost_usd as reported by Claude Code, with price_date",
                                   "spend_usd": "max(cost_usd, proxy_est_usd): what the spend stop counts",
                                   "wall_seconds": "end - start on the host",
                                   "compactions": "system compact_boundary events in the trajectory",
                                   "subagent_calls": "Agent tool_use blocks of the main agent in the trajectory"}},
        "fill": "last request input tokens including cache read and cache write (proxy log) divided by window_tokens",
        "taskgen": {"seed": 20261106, "n": 3 if pilot else 50, "size": {"stages": 8, "decoys": 2, "amendments": 3,
                                                                        "filler": 6, "notes": 6}},
        "licence": "CC-BY-4.0", "register_row": "OWNER-ADDS: DATA-REGISTER row of the factory taskgen v1 task set",
        "order_seed": 20261107,
        "limits": {"wall_s": 2700, "max_turns": 200, "max_budget_usd": 8.0, "proxy_ceiling_usd": 10.0},
        "prices": PRICES_SONNET,
        "stop": {"spend_usd": 150.0 if pilot else None, "infra_rate": 0.10},
        "cost_per_cell_usd": None,
    }


def problems(spec):
    """What makes a spec unusable as a design record. Empty list: usable."""
    p = []
    if not isinstance(spec, dict):
        return ["a design spec is a JSON object"]
    if not ID.fullmatch(str(spec.get("id", ""))):
        p.append("id: lower case letters, digits and dashes")
    c = spec.get("claude") or {}
    if not c.get("version") or not c.get("binary"):
        p.append("claude.version and claude.binary (the pinned, versioned binary) are required")
    elif "/.local/share/claude/" in str(c.get("binary")):   # D-045: the installer deletes old versions there
        p.append("claude.binary must be the frozen copy `factory freeze-claude` makes in the factory state, "
                 "not a file of the owner's Claude Code install")
    if not isinstance(spec.get("window_tokens"), int) or spec["window_tokens"] <= 0:
        p.append("window_tokens: one pinned context window per design")
    cells = spec.get("cells") or []
    if not isinstance(cells, list):
        p.append("cells: a list of cells")
        cells = []
    if not cells:
        p.append("cells: at least one")
    cells = [x for x in cells if isinstance(x, dict) and isinstance(x.get("id"), str)]   # the rest: prompt_problems
    ids = [x["id"] for x in cells]
    if len(set(ids)) != len(ids):
        p.append("cells: ids must be unique")
    for x in cells:
        if set(x) - CELL_KEYS or not {"id", "model", "effort", "autocompact", "subagents"} <= set(x):
            p.append(f"cell {x.get('id')}: keys {sorted(CELL_KEYS)}")
            continue
        if not ID.fullmatch(str(x["id"])):
            p.append(f"cell {x['id']}: bad id")
        if not str(x["model"]).startswith("claude-"):
            p.append(f"cell {x['id']}: model must be a full model id")
        if x["autocompact"] != "off" and not (isinstance(x["autocompact"], int) and 0 < x["autocompact"] <= spec.get("window_tokens", 0)):
            p.append(f"cell {x['id']}: autocompact is a token count within the window, or 'off'")
        if x["subagents"] and not str(x.get("subagent_model") or "").startswith("claude-"):
            p.append(f"cell {x['id']}: a subagent cell fixes the subagent model")
        if "worker_access" in x and x["worker_access"] not in ACCESS:
            p.append(f"cell {x['id']}: worker_access is one of {list(ACCESS)}, not {x['worker_access']!r}")
        elif x.get("worker_access") == "restricted" and not x["subagents"]:
            p.append(f"cell {x['id']}: worker_access restricted needs a subagent cell (it limits the workers)")
        if not all(isinstance(k, str) and isinstance(v, str) for k, v in (x.get("env") or {}).items()):
            p.append(f"cell {x['id']}: env values are strings")
        else:
            from .harness import cell_env_problems
            bad = cell_env_problems(x.get("env"))
            if bad:
                p.append(f"cell {x['id']}: env sets {bad}, which the harness owns (window, compaction override, auth)")
    p += prompt_problems(spec)
    tg = spec.get("taskgen")
    if not isinstance(tg, dict):
        p.append("taskgen: an object with seed, n, size and an optional family")
        tg = {}
    fam = family_of(tg)
    if fam is None:
        p.append(f"taskgen.family: one of {sorted(FAMILY_ALIASES)} (default v1), not {tg.get('family')!r}")
    else:
        if "generator_sha256" in tg and tg["generator_sha256"] != generator_sha(fam):
            p.append(f"taskgen.generator_sha256 is not the sha256 of the pack's {FAMILIES[fam][0]} ({generator_sha(fam)[:12]})")
        if tg.get("strata") is None:
            p += size_problems(fam, tg.get("size"))
        else:
            sp = strata_problems(tg, ids)
            p += sp
            if not sp:
                for x in tg["strata"]:
                    p += [f"taskgen.strata {x['id']}: {m}" for m in size_problems(fam, x["size"])]
    r = replicates_of(spec)
    if isinstance(r, bool) or not isinstance(r, int) or not 1 <= r <= MAX_REPLICATES:
        p.append(f"replicates: a whole number from 1 to {MAX_REPLICATES} (default 1)")
    if (tg.get("strata") is None and not isinstance(tg.get("seed"), int)) or not isinstance(tg.get("n"), int):
        p.append("taskgen.seed and taskgen.n are whole numbers")
    elif not spec.get("pilot") and tg["n"] < 50:
        p.append("taskgen.n: at least 50 tasks (D-030, min_units)")
    if not isinstance(spec.get("order_seed"), int):
        p.append("order_seed: a whole number")
    if spec.get("order_unit", "trial") not in ("trial", "task"):
        p.append("order_unit: trial (default, every trial shuffled) or task (tasks shuffled, the cells of a task together)")
    if not spec.get("primary_contrast"):
        p.append("primary_contrast: one per question, named before any trial")
    lim = spec.get("limits") or {}
    for k in ("wall_s", "max_turns", "max_budget_usd", "proxy_ceiling_usd"):
        if not isinstance(lim.get(k), (int, float)) or lim[k] <= 0:
            p.append(f"limits.{k}: a positive number")
    pr = spec.get("prices") or {}
    if not pr.get("date") or not all(isinstance(pr.get(k), (int, float)) for k in ("input", "output", "cache_read", "cache_write")):
        p.append("prices: input, output, cache_read, cache_write per million tokens and a date")
    st = spec.get("stop") or {}
    if not isinstance(st.get("spend_usd"), (int, float)) or st["spend_usd"] <= 0:
        p.append("stop.spend_usd: the owner's spend stop for the design (E6)")
    if not isinstance(st.get("infra_rate"), (int, float)):
        p.append("stop.infra_rate: the infrastructure stop (0.10)")
    if spec.get("licence") != "CC-BY-4.0":
        p.append("licence: CC-BY-4.0 (D-030)")
    if not spec.get("register_row") or str(spec["register_row"]).startswith("OWNER-ADDS"):
        p.append("register_row: the DATA-REGISTER row of the task set (owner)")
    return p


def harness_sha():
    h = hashlib.sha256()
    root = Path(__file__).resolve().parent
    for rel in HARNESS_FILES:
        h.update(rel.encode() + b"\0" + (root / rel).read_bytes())
    return h.hexdigest()


def trial_order(cells, tasks, seed, replicates=1, allowed=None, blocks=None, by_task=False):
    """The seeded order of all (task, cell) trials: the same seed gives the same order (pass 12). With replicates > 1,
    replicate r is its own block in its own seeded order (block 1 has the order of a design without replicates), and
    each entry carries its replicate (1 to replicates). With replicates 1 the entries are as before, without the key.
    allowed ({task: cell ids}) drops the other pairs. blocks ({task: block}) puts block 1 first, then block 2, each in its
    own seeded shuffle, and adds `block` to every entry. by_task (design key order_unit "task"): the tasks in a seeded
    order, and the cells of each task next to each other in their own seeded order, so a stop cuts at most one task."""
    if blocks:
        out = []
        for b in sorted(set(blocks.values())):
            part = trial_order(cells, [t for t in tasks if blocks[t] == b], f"{seed}:block:{b}", replicates, allowed,
                               by_task=by_task)
            out += [dict(e, index=len(out) + k, block=b) for k, e in enumerate(part)]
        return out
    out = []
    for r in range(1, replicates + 1):
        rng = random.Random(f"order:{seed}" if r == 1 else f"order:{seed}:replicate:{r}")
        if by_task:
            ts = sorted(tasks)
            rng.shuffle(ts)
            pairs = []
            for t in ts:
                cs = [c for c in sorted(cells) if allowed is None or c in allowed[t]]
                rng.shuffle(cs)
                pairs += [(t, c) for c in cs]
        else:
            pairs = [(t, c) for t in sorted(tasks) for c in sorted(cells) if allowed is None or c in allowed[t]]
            rng.shuffle(pairs)
        for t, c in pairs:
            e = {"index": len(out), "task": t, "cell": c}
            if replicates > 1:
                e["replicate"] = r
            out.append(e)
    return out


def build(spec, tasks):
    """The full design record from a spec and the generated task list."""
    d = json.loads(json.dumps(spec))
    d["tasks"] = tasks
    d["harness_sha"] = harness_sha()
    d["prompt_lengths"] = prompt_lengths(d["cells"])
    d["order"] = trial_order([c["id"] for c in d["cells"]], [t["id"] for t in tasks], d["order_seed"], replicates_of(d),
                             allowed_cells(d, tasks), blocks_of(d, tasks), d.get("order_unit") == "task")
    d["format"] = "factory-experiment-design-v1"
    return d


def dumps(d):
    return json.dumps(d, indent=2, sort_keys=True) + "\n"


def sha(text):
    return hashlib.sha256(text.encode() if isinstance(text, str) else text).hexdigest()


def render_md(d, s):
    L = [f"# Design {d['id']}{' (pilot)' if d.get('pilot') else ''}", "",
         f"Design sha256: `{s}`", f"Question: {d['question']}", "",
         f"Claude Code {d['claude']['version']} at `{d['claude']['binary']}`. Window {d['window_tokens']} tokens.", "",
         "## Cells", "", "| cell | model | effort | autocompact | subagents | subagent model | env | appended prompt |"
         + (" worker access |" if any("worker_access" in c for c in d["cells"]) else ""),
         "|---|---|---|---|---|---|---|---|" + ("---|" if any("worker_access" in c for c in d["cells"]) else "")]
    lens = d.get("prompt_lengths") or {}
    for c in d["cells"]:
        pl = lens.get(c["id"]) or {}
        L.append(f"| {c['id']} | {c['model']} | {c['effort']} | {c['autocompact']} | {c['subagents']} | {c.get('subagent_model') or ''} "
                 f"| {json.dumps(c.get('env') or {}, sort_keys=True)} "
                 f"| {str(pl.get('chars', 0)) + ' chars, sha ' + pl['sha256'][:12] if pl.get('chars') else 'none'} |"
                 + (f" {c.get('worker_access', 'docs')} |" if any("worker_access" in x for x in d["cells"]) else ""))
    named = [c for c in d["cells"] if cell_system_prompt(c)]
    if named:
        L += ["", "## Appended system prompts", ""]
        for c in named:
            t = cell_system_prompt(c)
            fence = "`" * max(3, 1 + max((len(r) for r in re.findall(r"`+", t)), default=0))
            L += [f"### {c['id']}", "", f"Agent names: {json.dumps(c.get('agent_names') or {}, sort_keys=True)}", "", fence + "text",
                  t, fence, ""]
        if d.get("prompt_length_match"):
            L += [f"Length match: {json.dumps(d['prompt_length_match'], sort_keys=True)}", ""]
    L += ["", "## Primary contrast", ""] + [f"- {k}: {v}" for k, v in d["primary_contrast"].items()]
    L += ["", f"Mediators: {', '.join(d.get('mediators') or [])}", "", "## Outcomes", "", f"- primary: {d['outcomes']['primary']}"]
    L += [f"- {k}: {v}" for k, v in d["outcomes"]["secondary"].items()]
    L += ["", f"Fill: {d['fill']}", "", "## Tasks", "",
          f"{len(d['tasks'])} tasks from {d['tasks'][0]['source'] if d['tasks'] else '-'}, "
          + (f"seed {d['taskgen']['seed']}, size {json.dumps(d['taskgen']['size'], sort_keys=True)}, " if not d["taskgen"].get("strata") else
             "strata " + "; ".join(f"{x['id']} (seed {x['seed']}, n {x['n']}, size {json.dumps(x['size'], sort_keys=True)}"
                                   + (f", block {x['block']}" if "block" in x else "")
                                   + (f", cells {', '.join(x['cells'])}" if x.get("cells") else "") + ")" for x in d["taskgen"]["strata"]) + ", ")
          + f"licence {d['licence']}, register row {d['register_row']}. " +
          (f"Task family {family_of(d['taskgen'])}. " if "family" in d["taskgen"] else "")
          + (f"{replicates_of(d)} replicates per task and cell, each replicate in its own seeded order block. "
             if replicates_of(d) > 1 else "One replicate per task and cell. ")
          + "Hashes of task files and hidden tests are in design.json.", "",
          f"Trial order: seeded ({d['order_seed']}), {len(d['order'])} trials"
          + (", whole tasks (the cells of a task together)." if d.get("order_unit") == "task" else "."), "",
          "## Limits and stops", "", f"Limits: {json.dumps(d['limits'], sort_keys=True)}. A trial that hits a limit ends with "
          "outcome `limit` and is not retried.", f"Stops: spend {d['stop']['spend_usd']} USD (E6), infrastructure failures above "
          f"{d['stop']['infra_rate']:.0%} in any cell (owner point). No stop on observed outcomes." +
          (" The spend stop is one ceiling for the whole design, not one per replicate. Trials run replicate by replicate, "
           "so the stop can cut the later replicates: replicate is confounded with time." if replicates_of(d) > 1 else ""),
          *([f"Warning: {w}."] if (w := spend_warning(d["stop"]["spend_usd"], d.get("cost_per_cell_usd"),
                                                      [c["id"] for c in d["cells"]], len(d["order"]) // max(1, len(d["cells"])))) else []),
          f"Prices for the proxy ceiling: {json.dumps(d['prices'], sort_keys=True)}.",
          f"Measured cost per cell (pilot): {d.get('cost_per_cell_usd')}.", "", f"Harness code sha256: `{d['harness_sha']}`", ""]
    return "\n".join(L)


def sign_item(design_id, s):
    return f"design:{design_id}:{s}"
