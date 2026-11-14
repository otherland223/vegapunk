"""Entry point for runner tasks: work the runner does itself, without an agent (fetch, split, later
sandbox runs). It runs as a subprocess in the run's worktree, through the same supervise, check
and merge path as an agent run, and prints a stream-json result line like Claude Code does."""
import importlib
import json
import sys
import traceback
from pathlib import Path


def head_tail(s, head=400, tail=2400):
    """The start of a message and its end: a traceback's last lines say what went wrong."""
    return s if len(s) <= head + tail else s[:head] + "\n[...]\n" + s[-tail:]


def main():
    task_type, ctx_file, pack_name = sys.argv[1], sys.argv[2], sys.argv[3]
    pack = importlib.import_module(f"factory.packs.{pack_name}.pack")
    ctx = json.loads(Path(ctx_file).read_text())
    out = {"type": "result", "subtype": "success", "is_error": False, "num_turns": 0, "total_cost_usd": 0.0,
           "usage": {}, "modelUsage": {}, "session_id": None, "permission_denials": []}
    subject = None
    try:
        res = pack.RUNNER_TASKS[task_type](ctx, Path.cwd())
        if isinstance(res, dict):   # a trial (experiment pack, E9): the subject agent's cost and usage, not 0
            subject = res.pop("_subject", None)
        out["structured_output"] = res
    except Exception as e:
        subject = getattr(e, "subject", None)   # a trial that failed after the subject ran still reports what it cost
        from factory.core.data import DataError
        from factory.core.analysis import AnalysisError
        out.update(subtype="error_check" if isinstance(e, (DataError, AnalysisError)) else "error_during_execution", is_error=True,
                   result=head_tail(f"{type(e).__name__}: {e}"))
        print(traceback.format_exc(), file=sys.stderr)
    if subject:
        out.update({k: subject[k] for k in ("total_cost_usd", "usage", "modelUsage", "num_turns") if k in subject})
    print(json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
