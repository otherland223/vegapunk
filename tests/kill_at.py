"""Runs one factory command and kills it (SIGKILL) just before its Nth effect: python3 tests/kill_at.py N command...

An effect is a write to a ledger, a commit, a program that is started, and a folder that is made, renamed or removed. N=0 counts them
and kills nothing. The last line is then "EFFECTS n". The program under test has no hook for this.
"""
import os
import signal
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["FACTORY_TEST_PROCESS"] = "1"
at, seen, on = int(sys.argv[1]), [0], [False]


def effect():
    if on[0]:
        seen[0] += 1
        if seen[0] == at:
            os.kill(os.getpid(), signal.SIGKILL)


def statement(sql):
    if sql.lstrip().split(" ", 1)[0].upper() in ("INSERT", "UPDATE", "DELETE", "COMMIT"):
        effect()


def connect(*a, _real=sqlite3.connect, **k):
    con = _real(*a, **k)
    con.set_trace_callback(statement)
    return con


sqlite3.connect = connect
sys.addaudithook(lambda name, args: effect() if name in ("subprocess.Popen", "os.rename", "os.mkdir", "shutil.rmtree") else None)
from factory import cli  # noqa: E402

on[0] = True
try:
    rc = cli.main(sys.argv[2:])
except SystemExit as e:
    print(e.code, file=sys.stderr)
    rc = 1
print("EFFECTS", seen[0])
sys.exit(rc or 0)
