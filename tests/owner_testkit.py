"""Test owner key for the confirmatory tests (a helper, not a test module).

A throwaway ed25519 key made with `ssh-keygen -q -N "" -f <tmpdir>/key`, the test trust root inside the
state dir, FACTORY_TEST=1 and the test ledger marker. The trust root constants point at temp files here,
so no test reads ~/.ssh, ~/.config/factory or /etc/factory. The owner's real key is never touched.
"""
import os
import subprocess
import tempfile
from pathlib import Path

from factory.core import owner

KEYDIR = Path(tempfile.mkdtemp(prefix="factory-testkey-"))
os.environ["FACTORY_TEST"] = "1"
owner.TRUST_ROOTS = (KEYDIR / "etc-factory" / "allowed_signers", KEYDIR / "config-factory" / "allowed_signers")
owner.OWNER_CONF = KEYDIR / "config-factory" / "owner.conf"


def _mark_fresh_ledger():
    """The test state's ledger is marked when this helper is imported, before any test writes a project."""
    from factory.core import db
    con = db.connect()
    try:
        owner.mark_test_ledger(con)
    finally:
        con.close()


_mark_fresh_ledger()


def new_key(name="key"):
    k = KEYDIR / name
    if not k.exists():
        subprocess.run(["ssh-keygen", "-q", "-N", "", "-t", "ed25519", "-C", "factory-test", "-f", str(k)], check=True)
    return k


def allowed_line(key):
    return f'owner namespaces="factory-owner" {Path(str(key) + ".pub").read_text().strip()}\n'


def setup(con):
    """Mark the ledger as a test ledger and put the test key into the test trust root. Returns the key."""
    owner.mark_test_ledger(con)
    k = new_key()
    root = owner.test_trust_root()
    root.parent.mkdir(parents=True, exist_ok=True)
    if not root.exists() or allowed_line(k) not in root.read_text():
        with open(root, "a") as f:
            f.write(allowed_line(k))
    return k


def sign(con, pack, pid, stage, item, verdict, note="", key=None):
    """owner.sign with the test key and a confirm function that types the shown hash prefix."""
    key = key or setup(con)
    shown = []

    def confirm(prompt):
        return [x for x in shown if x.startswith("\nStatement sha256: ")][-1].split(": ")[1].strip()[:8]
    return owner.sign(con, pack, pid, stage, item, verdict, note, key, confirm, show=shown.append)


def raw_sign(text, key=None):
    """A signature by a key over any text (the forgery tests build statements by hand)."""
    key = key or new_key()
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "s.json"
        f.write_text(text)
        subprocess.run(["ssh-keygen", "-Y", "sign", "-n", owner.NAMESPACE, "-f", str(key), str(f)], check=True, capture_output=True,
                       env=owner.keygen_env())
        return Path(str(f) + ".sig").read_text()
