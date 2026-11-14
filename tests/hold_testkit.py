"""The owner's lift of the confirmatory hold (8.5 FIX NOW 3) for test modules that test confirmatory paths outside
test mode (a helper, not a test module). It writes the lift through `owner_actions._lift_hold_unchecked`, the write of
the owner path without its terminal barrier, and returns an undo that puts the hold back."""
from factory.core import owner_actions


def lift(con):
    res = owner_actions._lift_hold_unchecked(con, "test")
    assert res["status"] in ("applied", "already"), res
    return lambda: con.execute("UPDATE decisions SET still_holds=0 WHERE scope=?", (owner_actions.HOLD_SCOPE,))
