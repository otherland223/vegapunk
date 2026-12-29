"""Owner signatures: signed statements behind the confirmatory owner checkpoints.

`factory sign` builds one statement (canonical JSON with fixed fields), shows it, asks the owner to type
the first 8 hex of its sha256, writes it to STATE/signatures/<project>/<n>.json and signs that file with
`ssh-keygen -Y sign` (ssh-agent removed from the environment). A gate counts only a statement whose
signature verifies against the trust root with plain `ssh-keygen -Y verify`, and uses only the statement's
own fields: the newest verified statement by its signed time decides. Its bound hashes must equal the
values recomputed now. The ledger columns next to it (verdict, created) count for nothing.

What this holds against (threat model: docs/OPERATIONS.md, Known limits): agents and sandbox scripts cannot sign. A
same-user builder cannot make a signature that verifies against the owner's public key, but can edit this
code and a user-owned trust root. Third parties check the statements in the report appendix themselves.
"""
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import tempfile
import time
from pathlib import Path

from . import db

NAMESPACE = "factory-owner"
PRINCIPAL = "owner"
# The trust root is a code constant, not an environment value: the root-owned file first (owner step O2).
TRUST_ROOTS = (Path("/etc/factory/allowed_signers"), Path.home() / ".config" / "factory" / "allowed_signers")
OWNER_CONF = Path.home() / ".config" / "factory" / "owner.conf"   # key = <path of the owner's private key> (owner step O3)
OWNER_KEY_DEFAULT = Path.home() / ".ssh" / "factory_owner"          # where owner step O1 puts the key (on the guard's deny list)
DEFAULT_STATE = Path.home() / ".local/share/factory"


class SignError(SystemExit):
    """`sign` refused. A SystemExit, so the CLI prints it and exits."""


def canonical(obj):
    """Sorted keys, UTF-8, no spaces. The signed file is this line plus a newline."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else str(b).encode()).hexdigest()


def ledger_id(con):
    r = con.execute("SELECT value FROM meta WHERE key='ledger_id'").fetchone()
    return r[0] if r else None


# ---------------- test mode and trust root ----------------

def test_mode(con):
    """The test key counts only with FACTORY_TEST=1, a ledger the test fixture marked, and a state dir that is
    not the default one. Outside that, rows signed in test mode are refused."""
    if os.environ.get("FACTORY_TEST") != "1":
        return False
    if db.STATE.resolve() == Path(DEFAULT_STATE).resolve():
        return False
    r = con.execute("SELECT value FROM meta WHERE key='test_ledger'").fetchone()
    return bool(r and r[0] == "1")


def mark_test_ledger(con):
    """Called by the test fixture only. Refused in the default state dir or without FACTORY_TEST=1."""
    if os.environ.get("FACTORY_TEST") != "1" or db.STATE.resolve() == Path(DEFAULT_STATE).resolve():
        raise SignError("a test ledger needs FACTORY_TEST=1 and a state dir that is not the default one")
    if con.execute("SELECT 1 FROM meta WHERE key='test_ledger'").fetchone():
        return
    if con.execute("SELECT 1 FROM projects").fetchone() or con.execute("SELECT 1 FROM owner_verdicts").fetchone():
        # a mistake guard: a test run pointed at a real state dir must not mark its ledger
        raise SignError("a test ledger is marked only while it is new (it holds projects or owner verdicts)")
    con.execute("INSERT OR IGNORE INTO meta(key, value) VALUES('test_ledger', '1')")


def test_trust_root():
    return db.STATE / "test-owner" / "allowed_signers"


def root_kind(p):
    """'root-owned' if the file and every parent (after links) belong to root and the user cannot write them."""
    p = Path(p)
    try:
        if p.lstat().st_uid != 0:
            return "user-owned"
        real = p.resolve(strict=True)
        for q in [real, *real.parents]:
            if q.stat().st_uid != 0:
                return "user-owned"
        if os.access(real, os.W_OK) or os.access(real.parent, os.W_OK):
            return "user-owned"
    except OSError:
        return "missing"
    return "root-owned"


def trust_root(con):
    """(allowed signers file, kind). In test mode the test file in the state dir, never the owner's files."""
    if test_mode(con):
        p = test_trust_root()
        return p, root_kind(p)
    for p in TRUST_ROOTS:
        if p.exists():
            return p, root_kind(p)
    return TRUST_ROOTS[-1], "missing"


def keygen_env():
    """The environment for ssh-keygen: no ssh-agent, so the key is used only with its passphrase or touch."""
    return {k: v for k, v in os.environ.items() if k != "SSH_AUTH_SOCK"}


def verify(con, statement_text, signature_text):
    """Plain `ssh-keygen -Y verify` of one statement. Returns ({fingerprint, key_type, trust_root}, None) or (None, why)."""
    root, kind = trust_root(con)
    if not root.exists():
        return None, f"no allowed signers file at {root}"
    with tempfile.TemporaryDirectory(prefix="factory-verify-") as d:
        sig = Path(d) / "statement.sig"
        sig.write_text(signature_text or "")
        r = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", str(root), "-I", PRINCIPAL, "-n", NAMESPACE, "-s", str(sig)],
                           input=(statement_text or "").encode("utf-8"), capture_output=True, env=keygen_env(), timeout=60)
    text = (r.stdout + r.stderr).decode("utf-8", "replace")
    if r.returncode != 0 or not text.startswith("Good"):
        return None, "invalid signature"
    fp = re.search(r"(SHA256:[A-Za-z0-9+/=]+)", text)
    kt = re.search(r"with (\S+) key", text)
    return {"fingerprint": fp.group(1) if fp else "", "key_type": kt.group(1) if kt else "", "trust_root": kind}, None


# ---------------- reading the signed rows ----------------

def verified_rows(con, project, stages, amendment=False):
    """Rows of these stages whose statement verifies. Returns (list of (statement, row, info) by signed time, problems).
    Unsigned rows and rows whose signature fails are dropped and named (plus one event per row)."""
    good, problems = [], []
    marks = ",".join("?" * len(stages))
    rows = con.execute(f"SELECT * FROM owner_verdicts WHERE project=? AND stage IN ({marks}) AND (item='amendment')=? ORDER BY id",
                       (project, *stages, int(amendment))).fetchall()
    for v in rows:
        if not v["statement"] or not v["signature"]:
            problems.append(f"owner verdict row {v['id']} has no signed statement: ignored")
            continue
        info, why = verify(con, v["statement"], v["signature"])
        if not info:
            problems.append(f"invalid signature on owner verdict row {v['id']}")
            if not con.execute("SELECT 1 FROM events WHERE project=? AND kind='invalid_signature' AND body LIKE ?",
                               (project, f'%"row": {v["id"]}%')).fetchone():
                try:
                    db.event(con, "invalid_signature", project, row=v["id"], stage=v["stage"], why=why)
                except sqlite3.OperationalError:
                    pass   # a read-only reader (factory view, the control plane) only reports it
            continue
        if v["test_key"] and not test_mode(con):
            problems.append(f"owner verdict row {v['id']} was signed in test mode: refused outside tests")
            continue
        try:
            s = json.loads(v["statement"])
        except ValueError:
            problems.append(f"owner verdict row {v['id']}: the statement is not JSON")
            continue
        good.append((s, v, info))
    good.sort(key=lambda x: float(x[0].get("signed_at") or 0))
    return good, problems


def header_ok(con, s, project, stage):
    """The fields every statement must carry for this ledger, project and stage."""
    out = []
    if s.get("ledger_id") != ledger_id(con):
        out.append("the newest signed statement belongs to another ledger")
    if s.get("project") != project:
        out.append("the newest signed statement belongs to another project")
    if s.get("stage") != stage:
        out.append("the newest signed statement belongs to another stage")
    return out


def files_at_main(repo, paths):
    """sha256 of each file's blob at main (None if it is not a regular file there)."""
    from .runner import git
    out = {}
    for p in paths:
        ls = git(repo, "ls-tree", "main", "--", p, check=False).stdout.split()
        if len(ls) < 3 or ls[0] != "100644" or ls[1] != "blob":
            out[p] = None
            continue
        blob = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", ls[2]], capture_output=True).stdout
        out[p] = sha(blob)
    return out


def signed_files(con, pack, project, base):
    """The file hashes the signed statements bind now: the stage 3 statement's files, then each verified amendment
    (newer, approve, its old hashes equal to the chain so far). Returns (files, accepted amendment statements)."""
    files = dict(base.get("files") or {})
    accepted = []
    good, _ = verified_rows(con, project, getattr(pack, "AMENDMENT_STAGES", ()), amendment=True)
    for s, v, info in good:
        if s.get("item") != "amendment" or s.get("verdict") != "approve" or header_ok(con, s, project, v["stage"]) \
                or float(s.get("signed_at") or 0) <= float(base.get("signed_at") or 0):   # the statement, not the ledger column, says amendment
            continue
        old = s.get("old_files") or {}
        if all(files.get(p) == h for p, h in old.items()):
            files.update(s.get("new_files") or {})
            accepted.append(dict(s, row=v["id"]))
    return files, accepted


def decision(con, pack, project, stage, last_input=0.0):
    """The owner checkpoint of a confirmatory stage. Returns (ok, problems, info), info with the deciding statement,
    its row, signer and trust root kind."""
    proj = con.execute("SELECT * FROM projects WHERE id=?", (project,)).fetchone()
    good, problems = verified_rows(con, project, (stage,))
    if not good:
        return False, problems + ["owner verdict 'approve' (a statement signed with `factory sign`)"], {}
    s, v, sig = good[-1]   # the newest verified statement by its signed time decides
    info = {"statement": s, "row": v["id"], **sig}
    miss = header_ok(con, s, project, stage)
    if s.get("verdict") != "approve":
        miss.append(f"the newest signed statement says {s.get('verdict')!r}, not approve")
    if float(s.get("signed_at") or 0) < last_input:
        miss.append("the newest signed statement is older than the newest input of this stage")
    now = dict(pack.signed_bound(con, proj, stage, s.get("item", "")), lock_sha=pack.lock_sha())
    for k in pack.CHECKED_FIELDS.get(stage, ()):
        if s.get(k) != now.get(k):
            miss.append(f"the signed {k} differs from the value now: sign again")
    if hasattr(pack, "statement_problems"):
        miss += pack.statement_problems(con, proj, stage, s)
    if "files" in s:
        files, accepted = signed_files(con, pack, project, s)
        cur = files_at_main(Path(proj["repo"]), sorted(files))
        info.update(files=files, amendments=accepted)
        for p in sorted(files):
            if cur.get(p) != files[p]:
                miss.append(f"{p} at main differs from its signed hash")
    return not miss, problems + miss, info


# ---------------- signing ----------------

def keygen_sign(key, path):
    """`ssh-keygen -Y sign` on the statement file, without ssh-agent. The passphrase or touch prompt goes to the owner."""
    r = subprocess.run(["ssh-keygen", "-Y", "sign", "-n", NAMESPACE, "-f", str(key), str(path)], env=keygen_env(),
                       stdout=subprocess.DEVNULL, timeout=300)
    sig = Path(str(path) + ".sig")
    if r.returncode != 0 or not sig.exists():
        raise SignError(f"ssh-keygen could not sign (exit {r.returncode})")
    return sig.read_text()


def statement(con, pack, proj, stage, item, verdict, note):
    """The statement: fixed header fields plus the values the lab definition binds at this checkpoint."""
    from . import runner
    kinds = getattr(pack, "INPUT_KINDS_BY_STAGE", {}).get(stage, ())
    newest = con.execute(f"SELECT MAX(id) FROM records WHERE project=? AND writer='runner' AND kind IN ({','.join('?' * len(kinds)) or 'NULL'})",
                         (proj["id"], *kinds)).fetchone()[0]
    body = {"v": 1, "ledger_id": ledger_id(con), "project": proj["id"], "stage": stage, "item": item, "verdict": verdict,
            "note": note or "", "signed_at": time.time(),
            "repo_head": runner.git(proj["repo"], "rev-parse", "main", check=False).stdout.strip(), "inputs": newest,
            "lock_sha": pack.lock_sha(), "code_sha": runner.code_sha()}
    body.update(pack.signed_bound(con, proj, stage, item))
    return body


def sign(con, pack, project, stage, item, verdict, note, key, confirm, show=print):
    """Build, show, confirm, write, sign and record one statement. `confirm(prompt)` returns what the owner typed
    (the CLI reads /dev/tty). Returns the owner_verdicts row id."""
    proj = con.execute("SELECT * FROM projects WHERE id=?", (project,)).fetchone()
    if not proj:
        raise SignError(f"no project {project}")
    refusals = pack.signable(con, proj, stage, item, verdict)
    if refusals:
        raise SignError("sign refused:\n- " + "\n- ".join(refusals))
    body = statement(con, pack, proj, stage, item, verdict, note)
    text = canonical(body).decode("utf-8") + "\n"   # one line plus a newline: the file a third party saves verifies as it is
    h = sha(text.encode("utf-8"))
    locks = pack.holdout_keys(con, proj, stage, item, verdict)
    held = [k for k in locks if (con.execute("SELECT project FROM holdout_locks WHERE seed_key=?", (k,)).fetchone() or [project])[0] != project]
    if held:
        raise SignError(f"sign refused: the confirmation part of {held} is already used by another confirmatory project (budget 1)")
    show(pack.sign_display(con, proj, stage, item, body))
    show(f"\nStatement sha256: {h}")
    if str(confirm("Type the first 8 hex characters of the statement sha256 to sign it: ")).strip().lower() != h[:8]:
        raise SignError("not confirmed")
    d = db.STATE / "signatures" / project
    d.mkdir(parents=True, exist_ok=True)
    n = 1
    while True:   # a new file every time, never an overwrite
        path = d / f"{n}.json"
        try:
            with open(path, "x", encoding="utf-8") as f:
                f.write(text)
            break
        except FileExistsError:
            n += 1
    signature = keygen_sign(key, path)
    info, why = verify(con, text, signature)
    if not info:
        raise SignError(f"the new signature does not verify against the trust root ({why}): is the key in allowed_signers?")
    con.execute("BEGIN IMMEDIATE")
    try:
        for k in locks:   # checked again under the write lock: of two concurrent signatures one wins
            r = con.execute("SELECT project FROM holdout_locks WHERE seed_key=?", (k,)).fetchone()
            if r and r[0] != project:
                raise SignError(f"sign refused: the confirmation part of {k} is already used by project {r[0]} (budget 1)")
        if verdict in ("reject", "veto", "correct"):
            from . import meta
            meta.trigger(con, "owner_correction", project, stage, None, item=item, verdict=verdict, note=note)
        cur = con.execute("INSERT INTO owner_verdicts(project, stage, item, verdict, reviewed, note, created, statement, signature, signer, "
                          "statement_sha, test_key, trust_root, key_type) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (project, stage, item, verdict, 1, note, time.time(), text, signature, info["fingerprint"], h,
                           int(test_mode(con)), info["trust_root"], info["key_type"]))
        vid = cur.lastrowid
        for k in locks:
            con.execute("INSERT OR IGNORE INTO holdout_locks(seed_key, project, statement_id, created) VALUES(?,?,?,?)",
                        (k, project, vid, time.time()))
        if verdict == "approve":   # in a confirmatory project the signed statement is the freeze
            files = body.get("new_files") if item == "amendment" else body.get("files")
            for p, fh in sorted((files or {}).items()):
                ver = con.execute("SELECT COALESCE(MAX(version), 0) + 1 FROM freezes WHERE project=? AND path=?", (project, p)).fetchone()[0]
                con.execute('INSERT INTO freezes(project, path, sha256, "commit", version, statement_id, reason, writer, created) '
                            "VALUES(?,?,?,?,?,?,?,?,?)", (project, p, fh, body["repo_head"], ver, vid, f"signed statement {h[:16]}", "owner", time.time()))
                con.execute("INSERT OR REPLACE INTO frozen(project, path, sha256, reason, writer, created) VALUES(?,?,?,?,?,?)",
                            (project, p, fh, f"signed statement {h[:16]}", "owner", time.time()))
        db.event(con, "owner_signed", project, stage=stage, item=item, verdict=verdict, row=vid, statement_sha=h, file=str(path))
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise
    show(f"signed. Statement file {path}\nStatement sha256 for the external timestamp (owner step O6): {h}")
    return vid


def keysetup_text():
    """The owner commands O1 to O3. The factory never creates, reads or loads the owner key itself."""
    k = OWNER_KEY_DEFAULT
    return "\n".join([
        "Owner key setup (run these yourself, in your own terminal, not in a Claude session):",
        "",
        "O1 Key. With a FIDO2 key:",
        f"  ssh-keygen -t ed25519-sk -O verify-required -C factory-owner -f {k}",
        "   Otherwise, with a strong passphrase:",
        f"  ssh-keygen -t ed25519 -C factory-owner -f {k}",
        "   Never add it to ssh-agent (no ssh-add).",
        "",
        "O2 Root-owned trust root:",
        "  sudo install -d -m 0755 /etc/factory",
        f"  printf 'owner namespaces=\"factory-owner\" %s\\n' \"$(cat {k}.pub)\" | sudo tee /etc/factory/allowed_signers",
        "  sudo chmod 0644 /etc/factory/allowed_signers",
        "",
        "O3 Config:",
        f"  mkdir -p {OWNER_CONF.parent} && printf 'key = {k}\\n' > {OWNER_CONF}",
    ])


def configured_key():
    """The key path from owner.conf (owner step O3). Read only by `factory sign` in the owner's terminal."""
    if not OWNER_CONF.exists():
        raise SignError(f"sign refused: {OWNER_CONF} is missing (run `factory keysetup` for the owner steps)")
    for line in OWNER_CONF.read_text().splitlines():
        k, _, v = line.partition("=")
        if k.strip() == "key" and v.strip():
            return Path(os.path.expanduser(v.strip()))
    raise SignError(f"sign refused: {OWNER_CONF} names no key")
