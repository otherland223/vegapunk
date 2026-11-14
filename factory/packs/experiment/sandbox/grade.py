"""Inside the grading sandbox: call the copied solution's functions on the given inputs (E3).

Usage: python3 -I /grade/harness.py, with one JSON line on stdin: {"nonce", "calls": [{module, fn, args}]}.
No expected value is in this sandbox: the host compares the results. The solution is on sys.path last, after the
standard library, so a module named like a stdlib module has no effect. Each return value is turned into JSON here
(a list subclass becomes its items, an object JSON cannot write is an error), and one result line goes to a
duplicate of fd 1 taken before any solution code runs. Whatever the solution prints, forges or does to this
process can only make its own results wrong or missing, never right.
"""
import importlib
import json
import os
import sys


def main():
    req = json.loads(sys.stdin.readline())
    sys.stdin.close()
    nonce, calls = req["nonce"], req["calls"]
    out = os.dup(1)
    dumps = json.dumps
    sys.path.append("/grade/src")
    res = []
    for c in calls:
        try:
            fn = getattr(importlib.import_module(c["module"]), c["fn"])
            v = fn(*json.loads(dumps(c["args"])))   # a fresh copy of the inputs for every call
            res.append({"ok": True, "value": json.loads(dumps(v, allow_nan=False))})
        except BaseException as e:   # noqa: B902  a SystemExit from the solution is a failed call, not an exit
            res.append({"ok": False, "error": type(e).__name__})
    os.write(out, f"\nFACTORY-GRADE {nonce} {dumps(res)}\n".encode())
    os._exit(0)


if __name__ == "__main__":
    main()
