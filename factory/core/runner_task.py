"""Entry point for runner tasks: work the runner does itself, without an agent (fetch, split, later
sandbox runs). It runs as a subprocess in the run's worktree, through the same supervise, check
and merge path as an agent run, and prints a stream-json result line like Claude Code does."""
import importlib
import json
import sys
import traceback
from pathlib import Path


def main():
    task_type, ctx_file, pack_name = sys.argv[1], sys.argv[2], sys.argv[3]
    pack = importlib.import_module(f"factory.packs.{pack_name}.pack")
    ctx = json.loads(Path(ctx_file).read_text())
    out = {"type": "result", "subtype": "success", "is_error": False, "num_turns": 0, "total_cost_usd": 0.0,
           "usage": {}, "modelUsage": {}, "session_id": None, "permission_denials": []}
    try:
        out["structured_output"] = pack.RUNNER_TASKS[task_type](ctx, Path.cwd())
    except Exception as e:
        from factory.core.data import DataError
        out.update(subtype="error_check" if isinstance(e, DataError) else "error_during_execution", is_error=True,
                   result=f"{type(e).__name__}: {e}"[:2000])
        print(traceback.format_exc(), file=sys.stderr)
    print(json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
