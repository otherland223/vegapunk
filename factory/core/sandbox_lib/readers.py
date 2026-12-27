"""Data readers (DATA-READERS-PLAN): factory code that runs inside the sandbox, never on the host.

The runner mounts the read-only raw folder of one stored dataset at /data/raw and a job file at /job/reader.json.
Mode "survey" writes /out/survey.json: the shape of every non-table file, without any value. Keys show by name only
under the key rule, file and member names only as masked patterns, and counts only as buckets. Mode "convert" writes
TSV tables of one reader spec, each with `_file`, the unit index /out/unit_index.tsv (unit, file, record) and
/out/reader.json (rows and columns per table, counts, the share of records with a unit). A column shows by name
only where the shape of the matched records shows the path by name (the survey's key rule), else its part is one JSON
text column. Records without a unit are dropped and counted. MATLAB files of version 5 to 7 go through scipy.io
(squeeze_me, struct_as_record=False), imported only here, never on the host. Format "regex" reads log lines with a
pattern of named groups, unmatched and long lines only counted. The survey shows a log's lines only as masked line
shapes (D-041): letters "a", digits "9", whitespace " ", punctuation as is, runs with a length bucket. Mode "trial" applies that pattern to the first lines
under a short wall timeout. A failure writes /out/error.json with a fixed code and a match share bucket, never a
message: the exception text stays in stderr, which the runner keeps in the run log only.
"""
import gzip
import json
import os
import re
import sys
import unicodedata
import unicodedata
from pathlib import Path


RAW, OUT = Path("/data/raw"), Path("/out")
CODES = ("member_too_large", "mat_v73_unsupported", "mat_v4_unsupported", "mat_object_unsupported", "pdf_no_text", "pdf_broken",
         "bad_utf8_lines", "spec_no_match", "cap_rows", "cap_bytes", "timeout", "reader_error")
SHARES = ("none", "under half", "half or more", "all")
JSON_MAX = 150 * 1024 * 1024   # one json.load member; JSONL streams
MAX_KEYS = 64                  # more distinct keys at one place are data, not names
MAX_PATHS = 5000
MAX_DEPTH = 16
LINE_MAX = 64 * 1024           # a log line over this many bytes is counted and skipped by the regex reader
KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
HEXLIKE = re.compile(r"[0-9a-fA-F]{8,}")


class Fail(Exception):
    """A fixed code for the runner. The share bucket says how much of the input the spec matched."""

    def __init__(self, code, share="none"):
        super().__init__(code)
        self.code, self.share = code, share


# ---------------- buckets and names ----------------

def bucket(n):
    return "under 10" if n < 10 else "under 1k" if n < 1000 else "1k or more"


def share(k, n):
    return "none" if not k or not n else "all" if k >= n else "half or more" if 2 * k >= n else "under half"


def json_share(k, n):
    """The share of JSON lines in a log: the build decides on JSONL at 95 percent (DATA-READERS-PLAN, Z07)."""
    if not k or not n:
        return "none"
    if k >= n:
        return "all"
    return "95 percent or more" if 100 * k >= 95 * n else "half to under 95 percent" if 2 * k >= n else "under half"


def key_ok(k):
    """The key rule: an identifier with no run of two or more digits and no hex shape. A date has a digit run."""
    return isinstance(k, str) and bool(KEY.fullmatch(k)) and not re.search(r"\d{2,}", k) and not HEXLIKE.fullmatch(k)


TOKEN = re.compile(r"([-_. ]+)")


def mask_token(t):
    if not t:
        return t
    if t.isdigit():
        return "<n>"
    if any(c.isdigit() for c in t) or len(t) <= 2 or HEXLIKE.fullmatch(t):
        return "<a>"
    return t


def mask_names(paths):
    """{path: masked pattern}. Each part of a name is masked if it has a digit or hex shape, is one or two letters,
    or differs between names of the same form (sub-017_cond-B.json and sub-018_cond-A.json: sub-<n>_cond-<a>.json)."""
    split = {p: [TOKEN.split(c) for c in p.split("/")] for p in paths}
    forms = {}
    for p, comps in split.items():
        form = tuple((len(c), tuple(c[1::2])) for c in comps)   # the separators and the number of parts
        forms.setdefault(form, []).append(p)
    out = {}
    for form, members in forms.items():
        varies = set()
        for i, (n, _) in enumerate(form):
            for j in range(0, n, 2):
                if len({split[p][i][j] for p in members}) > 1:
                    varies.add((i, j))
        for p in members:
            comps = []
            for i, c in enumerate(split[p]):
                if i == 0 and len(split[p]) > 1 and p.split("/")[0].endswith(".d"):
                    comps.append(p.split("/")[0])   # the archive's folder: its name is in the catalogue already
                    continue
                comps.append("".join(("<a>" if (i, j) in varies and not c[j].isdigit() else mask_token(c[j])) if j % 2 == 0 else c[j]
                                     for j in range(len(c))))
            out[p] = "/".join(comps)
    return out


def skipped(rel):
    parts = rel.split("/")
    return "__MACOSX" in parts or parts[-1].startswith("._")


def fmt_of(rel):
    n = rel.lower()
    if n.endswith(".gz"):
        n = n[:-3]
    for ext, f in ((".json", "json"), (".jsonl", "jsonl"), (".ndjson", "jsonl"), (".log", "log"), (".mat", "mat"), (".pdf", "pdf")):
        if n.endswith(ext):
            return f
    return None


# ---------------- reading ----------------

class Counts(dict):
    def add(self, k, n=1):
        self[k] = self.get(k, 0) + n


def lines_of(path, counts):
    """Decoded lines of a text or .gz file, streamed. A BOM is removed, lines that are not UTF-8 are counted and dropped."""
    f = gzip.open(path, "rb") if str(path).lower().endswith(".gz") else open(path, "rb")
    with f:
        first = True
        for raw in f:
            if first:
                raw, first = (raw[3:] if raw.startswith(b"\xef\xbb\xbf") else raw), False
            try:
                yield raw.decode("utf-8").rstrip("\r\n")
            except UnicodeDecodeError:
                counts.add("bad_utf8_lines")


def pairs(counts):
    def hook(kv):
        d = {}
        for k, v in kv:
            if k in d:
                counts.add("duplicate_keys")   # the last one is kept
            d[k] = v
        return d
    return hook


def load_json(path, counts):
    """One JSON member, at most JSON_MAX bytes (decompressed), else member_too_large."""
    opener = gzip.open if str(path).lower().endswith(".gz") else open
    with opener(path, "rb") as f:
        raw = f.read(JSON_MAX + 1)
    if len(raw) > JSON_MAX:
        raise Fail("member_too_large")
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise Fail("bad_utf8_lines")
    return json.loads(text, object_pairs_hook=pairs(counts))


def json_line(line, counts):
    s = line.strip()
    if not s or s[0] not in "{[":
        return None
    try:
        return json.loads(s, object_pairs_hook=pairs(counts))
    except ValueError:
        return None


# ---------------- survey: the shape without values ----------------

# The line shapes of a log (D-041): the first SHAPE_PREFIX characters of each line by character class, never a value.
SHAPE_PREFIX = 80
SHAPE_MAX = 20            # shapes shown per log group
SHAPE_TRACK = 10_000      # distinct shapes counted per group, a new one past this is not counted (the bucket tops out at 1k)
RUN_BUCKETS = ((20, "{20+}"), (10, "{10-19}"), (5, "{5-9}"), (2, "{2-4}"))
MORE = "{more}"           # the line goes on past the prefix
MARKS = re.compile(r"\{(?:20\+|10-19|5-9|2-4|more)\}")   # a mark has a digit other than 9 or a letter: never masked text
LENGTHS = ((SHAPE_PREFIX, f"under {SHAPE_PREFIX}"), (1024, f"{SHAPE_PREFIX} to 1k"), (LINE_MAX + 1, "1k to 64k"))   # bytes


def char_class(c):
    """Letters (and combining marks) to a, digits to 9, whitespace to a space, ASCII punctuation kept, every other
    character (symbols, emoji, non-ASCII punctuation) to one fixed mark, so no non-ASCII value passes (D-041 review F1)."""
    if c.isalpha() or unicodedata.category(c) in ("Mn", "Mc", "Me"):
        return "a"
    if c.isdigit() or c.isnumeric():
        return "9"
    if c.isspace():
        return " "
    return c if c.isascii() else "~"


def line_shape(line):
    """The masked shape of a line's prefix: a run of one class or one punctuation character is one character plus a
    length bucket (a date and time such as 2026-11-03 10:00 becomes 9{2-4}-9{2-4}-9{2-4} 9{2-4}:9{2-4})."""
    out = []
    for m in re.finditer(r"(.)\1*", "".join(map(char_class, line[:SHAPE_PREFIX])), re.S):
        n = len(m.group(0))
        out.append(m.group(1) + next((b for k, b in RUN_BUCKETS if n >= k), ""))
    return "".join(out) + (MORE if len(line) > SHAPE_PREFIX else "")


def shape_ok(shape):
    """False when a shape still holds a run of 4 or more literal characters that are no class mark and no punctuation
    or symbol (combining marks, format or private characters that escaped the masking)."""
    run = 0
    for c in MARKS.sub("", shape):
        run = 0 if c in "a9 " or unicodedata.category(c)[0] in "PS" else run + 1
        if run >= 4:
            return False
    return True


def coarse(k, n):
    """A line share as a coarse bucket."""
    if not k or not n:
        return "none"
    if k >= n:
        return "all"
    return "50 percent or more" if 2 * k >= n else "10 to under 50 percent" if 10 * k >= n else \
        "1 to under 10 percent" if 100 * k >= n else "under 1 percent"


def add_line_shape(info, line):
    shapes = info.setdefault("shapes", {})
    s = line_shape(line)
    if s in shapes or len(shapes) < SHAPE_TRACK:
        shapes[s] = shapes.get(s, 0) + 1
    size = len(line.encode("utf-8"))   # bytes, as the regex reader's cap counts them
    label = "over 64k" if size > LINE_MAX else next(b for k, b in LENGTHS if size < k)
    lengths = info.setdefault("lengths", {})
    lengths[label] = lengths.get(label, 0) + 1


def line_shape_view(info):
    """The top shapes of a log group with coarse line shares. A shape in fewer than 1 percent of the lines or in
    fewer than 5 lines does not show, nor one that fails shape_ok. The runner checks the result again (data.py)."""
    n, shapes, lengths = info.get("lines", 0), info.get("shapes", {}), info.get("lengths", {})
    top = sorted(((c, s) for s, c in shapes.items() if c >= 5 and 100 * c >= n and shape_ok(s)), key=lambda x: (-x[0], x[1]))[:SHAPE_MAX]
    return {"prefix": SHAPE_PREFIX, "distinct": bucket(len(shapes)),
            "shapes": [{"shape": s, "share": coarse(c, n)} for c, s in top],
            "other_lines": coarse(n - sum(c for c, _ in top), n),
            "lengths": [{"bytes": b, "share": coarse(lengths[b], n)} for _, b in LENGTHS + ((None, "over 64k"),) if lengths.get(b)],
            "over_limit": coarse(lengths.get("over 64k", 0), n)}


class Leaf:
    """A value the survey does not open (a numeric array of a .mat file): only its type shows."""

    def __init__(self, kind):
        self.kind = kind


def jtype(v):
    if isinstance(v, Leaf):
        return v.kind
    if isinstance(v, bool):
        return "bool"
    if v is None:
        return "null"
    if isinstance(v, (int, float)):
        return "number"
    if isinstance(v, str):
        return "string"
    return "object" if isinstance(v, dict) else "array" if isinstance(v, list) else "other"


class Shape:
    """Key paths of one group of files. A path segment "[]" is a list element, "{}" a value of a map (an object whose
    keys are data). Named keys of an object show only if at least 90 percent of the objects at that place follow the
    key rule and no more than MAX_KEYS distinct keys occur there."""

    def __init__(self):
        self.nodes, self.truncated = {}, False

    def node(self, path):
        n = self.nodes.get(path)
        if n is None:
            if len(self.nodes) >= MAX_PATHS:
                self.truncated = True
                return None
            n = self.nodes[path] = {"n": 0, "objs": 0, "bad": 0, "keys": set(), "types": set(), "width": 0}
        return n

    def walk(self, v, path=()):
        node = self.node(path)
        if node is None:
            return
        node["n"] += 1
        node["types"].add(jtype(v))
        if len(path) >= MAX_DEPTH:
            return
        if isinstance(v, dict):
            node["objs"] += 1
            named = all(key_ok(k) for k in v) and len(node["keys"] | set(v)) <= MAX_KEYS
            if named:
                node["keys"] |= set(v)
                for k, x in v.items():
                    self.walk(x, path + (k,))
            else:
                node["bad"] += 1
                node["width"] = max(node["width"], len(v))
                for x in v.values():
                    self.walk(x, path + ("{}",))
        elif isinstance(v, list):
            for x in v:
                self.walk(x, path + ("[]",))

    def is_map(self, path):
        n = self.nodes.get(path)
        return bool(n and n["objs"] and n["bad"] * 10 > n["objs"])

    def rows(self):
        out = []
        for path in sorted(self.nodes, key=lambda p: tuple((s in ("[]", "{}"), s) for s in p)):
            if any(self.is_map(path[:i]) and path[i] not in ("[]", "{}") for i in range(len(path))):
                continue   # a named key under a map is a value
            n = self.nodes[path]
            row = {"path": list(path), "type": sorted(n["types"]), "count": bucket(n["n"])}
            parent = self.nodes.get(path[:-1]) if path else None
            if path and path[-1] not in ("[]", "{}") and parent:
                row["presence"] = "all records" if n["n"] >= parent["objs"] else "some records"
            if self.is_map(path):
                row["map"] = bucket(n["width"])
            out.append(row)
        return out


# ---------------- .mat v5 to v7 (scipy.io in the pinned environment) ----------------

MAT_CLASSES_REFUSED = ("object", "opaque", "function_handle")


def mat_version(p):
    """'5 to 7' for a level 5 header (v7 compression included). v7.3 (HDF5) and v4 (no text header) get their codes."""
    with open(p, "rb") as f:
        head = f.read(128)
    if len(head) < 128 or not head.startswith(b"MATLAB"):
        raise Fail("mat_v4_unsupported")
    v = int.from_bytes(head[124:126], "little" if head[126:128] == b"IM" else "big")
    if v == 0x0200:
        raise Fail("mat_v73_unsupported")
    if v != 0x0100:
        raise Fail("mat_v4_unsupported")
    return "5 to 7"


def mat_py(v, leaf):
    """A loaded MATLAB value as JSON-like Python: a struct is a dict in field order, a struct or cell array a list,
    a char array a string, a numeric array a list (or, in the survey, a Leaf that is never opened)."""
    import numpy as np
    from scipy.io.matlab import MatlabFunction, MatlabObject, MatlabOpaque, mat_struct
    if isinstance(v, (MatlabObject, MatlabOpaque, MatlabFunction)):
        raise Fail("mat_object_unsupported")
    if isinstance(v, mat_struct):
        return {f: mat_py(getattr(v, f), leaf) for f in v._fieldnames}
    if isinstance(v, np.ndarray):
        if v.dtype == object:
            return [mat_py(x, leaf) for x in v.ravel()]
        if v.dtype.kind in "US":
            return [str(x) for x in v.ravel()] if v.ndim else str(v)
        if v.dtype.names:
            raise Fail("mat_object_unsupported")
        if leaf:
            return Leaf(f"array({v.dtype.name})")
        return v.tolist() if v.ndim else v.item()
    if isinstance(v, np.generic):
        return v.item()
    if hasattr(v, "toarray"):   # a sparse matrix
        raise Fail("mat_object_unsupported")
    return v


def mat_load(p, leaf=False):
    """{variable: value} of one v5 to v7 file, loaded with the plan's fixed flags."""
    import scipy.io as sio
    mat_version(p)
    if any(cls in MAT_CLASSES_REFUSED for _, _, cls in sio.whosmat(str(p))):
        raise Fail("mat_object_unsupported")
    d = sio.loadmat(str(p), squeeze_me=True, struct_as_record=False)
    return {k: mat_py(d[k], leaf) for k in sorted(d) if not k.startswith("__")}


def mat_survey(p, shape, info):
    import scipy.io as sio
    info["version"] = mat_version(p)
    for name, dims, cls in sio.whosmat(str(p)):
        info.setdefault("variables", {}).setdefault(name if key_ok(name) else "<var>", (cls, [bucket(int(x)) for x in dims]))
    shape.walk(mat_load(p, leaf=True))


# ---------------- PDF text (system pdftotext from /usr) ----------------

PDF_MAX, PDF_PAGES, PDF_TIMEOUT = 64 * 1024 * 1024, 1000, 600


def pdf_pages(p):
    """The text of each page (pdftotext -layout). The runner checks every page for values before any agent sees it."""
    import subprocess
    if p.stat().st_size > PDF_MAX:
        raise Fail("member_too_large")
    with open(p, "rb") as f:
        if f.read(4) != b"%PDF":
            raise Fail("pdf_broken")
    try:
        r = subprocess.run(["/usr/bin/pdftotext", "-layout", "-enc", "UTF-8", "-l", str(PDF_PAGES + 1), str(p), "-"],
                           capture_output=True, timeout=PDF_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise Fail("timeout")
    if r.returncode != 0:
        raise Fail("pdf_broken")
    pages = r.stdout.decode("utf-8", errors="replace").split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    if len(pages) > PDF_PAGES:
        raise Fail("cap_rows")
    if not any(x.strip() for x in pages):
        raise Fail("pdf_no_text")   # a scanned PDF: no OCR in version 1
    return pages


def survey_file(rel, fmt, shape, info, counts):
    p = RAW / rel
    if fmt == "json":
        shape.walk(load_json(p, counts))
    elif fmt == "mat":
        mat_survey(p, shape, info)
    elif fmt == "pdf":
        info["pages"] = info.get("pages", 0) + len(pdf_pages(p))
    elif fmt in ("jsonl", "log"):
        lines = js = 0
        root = shape.node(())
        for line in lines_of(p, counts):
            if not line.strip():
                continue
            lines += 1
            if fmt == "log":
                add_line_shape(info, line)
            v = json_line(line, counts)
            if v is not None:
                js += 1
                shape.walk(v, ("[]",))
        if root is not None:
            root["n"] += 1
            root["types"].add("lines")
        info["lines"] = info.get("lines", 0) + lines
        info["json_lines"] = info.get("json_lines", 0) + js


def survey(job):
    files = sorted(f for f in job["files"] if not skipped(f) and fmt_of(f))
    names = mask_names(files)
    groups = {}
    for rel in files:
        fmt = fmt_of(rel)
        g = groups.setdefault((names[rel], fmt), {"shape": Shape(), "info": {}, "files": 0, "codes": Counts(), "counts": Counts()})
        g["files"] += 1
        try:
            survey_file(rel, fmt, g["shape"], g["info"], g["counts"])
        except Fail as e:
            g["codes"].add(e.code)
        except ValueError:   # not JSON: the file shows with no paths
            g["codes"].add("spec_no_match")
        except Exception as e:   # deep nesting, a truncated gzip, a corrupt .mat: this file only, never the survey
            print(f"survey: {type(e).__name__} in one file", file=sys.stderr)
            g["codes"].add("reader_error")
    out = []
    for (pattern, fmt), g in sorted(groups.items()):
        e = {"pattern": pattern, "format": fmt, "files": bucket(g["files"])}
        info = g["info"]
        if fmt in ("jsonl", "log"):
            e["lines"] = bucket(info.get("lines", 0))
            e["json_share"] = json_share(info.get("json_lines", 0), info.get("lines", 0))
        if fmt == "log":
            e["line_shapes"] = line_shape_view(info)
        if fmt == "pdf":
            e["pages"] = info.get("pages", 0)
        if fmt == "mat" and info.get("version"):
            e["version"] = info["version"]
            e["variables"] = [{"name": n, "class": c, "shape": d} for n, (c, d) in sorted(info.get("variables", {}).items())]
        if fmt in ("json", "jsonl", "mat") or (fmt == "log" and info.get("json_lines")):
            e["paths"] = g["shape"].rows()
            if g["shape"].truncated:
                e["truncated"] = True
        for k in sorted(g["counts"]):
            e[k] = bucket(g["counts"][k])
        if g["codes"]:
            e["codes"] = {c: bucket(n) for c, n in sorted(g["codes"].items())}
        out.append(e)
    texts = []
    (OUT / "pdf").mkdir(exist_ok=True)
    for i, rel in enumerate(job.get("pdfs") or []):   # deposit PDFs, also inside archives: the pages for the runner's value check
        try:
            t = {"name": rel, "pages": pdf_pages(RAW / rel)}
        except Fail as e:
            t = {"name": rel, "code": e.code}
        (OUT / "pdf" / f"{i}.json").write_text(json.dumps(t))
        texts.append(rel)
    return {"files": out, "skipped_files": bucket(sum(1 for f in job["files"] if skipped(f))), "pdfs": texts,
            "pdftotext": pdftotext_version() if texts or any(f["format"] == "pdf" for f in out) else None}


def pdftotext_version():
    import subprocess
    try:
        r = subprocess.run(["/usr/bin/pdftotext", "-v"], capture_output=True, text=True, timeout=30)
        return ((r.stderr or r.stdout).strip().splitlines() or [None])[0]
    except (OSError, subprocess.TimeoutExpired):
        return None


# ---------------- convert: TSV tables from a reader spec ----------------

def fmt_value(v):
    """One cell: NaN and null empty, integers exact (also over 2^53), floats in their shortest round-trip form,
    lists and maps as JSON text."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return "" if v != v else repr(v)
    if isinstance(v, str):
        return v
    return json.dumps(v, ensure_ascii=False)


class Names:
    """The key paths a convert may turn into column names: the rows of a Shape over the matched records, with list
    steps dropped (a spec path opens lists implicitly). A path under a map, or one the shape never showed by name,
    never becomes a column name."""

    def __init__(self, shape=None, keys=()):
        strip = lambda p: tuple(s for s in p if s != "[]")
        rows = shape.rows() if shape is not None else []
        self.named = {strip(r["path"]) for r in rows} | {(k,) for k in keys}
        self.maps = {strip(r["path"]) for r in rows if "map" in r}


def resolve(v, segs):
    """The values at a dotted path. A list on the way is opened element by element."""
    cur = [v]
    for s in segs:
        nxt = []
        for x in cur:
            for y in (x if isinstance(x, list) else [x]):
                if isinstance(y, dict) and s in y:
                    nxt.append(y[s])
        cur = nxt
    return cur


def segs(path):
    return [s for s in str(path or "").split(".") if s]


def flatten(v, name, out, depth, names, path):
    """Nested objects become dotted columns to depth 3, but only along paths the shape shows by name. Deeper parts,
    maps and lists become one JSON text column. Keys of an opened object that the shape does not show by name go
    together into one JSON text column `<name>._rest`."""
    keys = {k for k in v if path + (k,) in names.named} if isinstance(v, dict) and v and depth < 3 and path not in names.maps else ()
    if not keys:
        out[name or "value"] = fmt_value(v)
        return
    rest = {}
    for k, x in v.items():
        if k in keys:
            flatten(x, f"{name}.{k}" if name else k, out, depth + 1, names, path + (k,))
        else:
            rest[k] = x
    if rest:
        out[f"{name}._rest" if name else "_rest"] = fmt_value(rest)


def one(vals):
    return None if not vals else vals[0] if len(vals) == 1 else vals


class Tables:
    """The output tables of one convert: two passes, the first finds the columns, the second writes the rows."""

    def __init__(self, caps):
        self.cols, self.rows, self.files, self.writers = {}, {}, {}, {}
        self.caps, self.writing, self.index = caps, False, None

    def add(self, table, row, fixed):
        if not self.writing:
            c = self.cols.setdefault(table, [list(fixed), set()])
            c[1] |= set(row) - set(fixed)
            return
        w = self.writers[table]
        w.writerow([row.get(c, "") for c in self.header(table)])
        n = self.rows[table] = self.rows.get(table, 0) + 1
        if n > self.caps["rows"]:
            raise Fail("cap_rows")
        if n % 10000 == 0:
            self.check_bytes()

    def header(self, table):
        fixed, rest = self.cols[table]
        return fixed + sorted(rest)

    def check_bytes(self):
        if sum(f.tell() for f in self.files.values()) > self.caps["bytes"]:
            raise Fail("cap_bytes")

    def start_writing(self):
        import csv
        self.writing = True
        if any(t == "unit_index.tsv" for t in self.cols):
            raise Fail("spec_no_match")
        for t in sorted(self.cols):
            f = self.files[t] = open(OUT / t, "w", newline="", encoding="utf-8")
            self.writers[t] = csv.writer(f, delimiter="\t")   # the read_table dialect: quotes for tabs, newlines and quotes
            self.writers[t].writerow(self.header(t))
            self.rows[t] = 0
        # the unit index (owner decision 2026-11-02): which unit sits in which file and record, its own artefact
        f = self.files["unit_index.tsv"] = open(OUT / "unit_index.tsv", "w", newline="", encoding="utf-8")
        self.index = csv.writer(f, delimiter="\t")
        self.index.writerow(["unit", "_file", "_record"])

    def close(self):
        self.check_bytes()
        for f in self.files.values():
            f.close()
        return {t: {"rows": self.rows[t], "columns": self.header(t)} for t in sorted(self.cols)}

    def indexed(self, unit, rel, i):
        if self.writing and unit:
            self.index.writerow([unit, rel, str(i)])


def matched(job):
    import fnmatch
    pat = job["spec"]["files"]
    return [f for f in sorted(job["files"]) if not skipped(f) and (fnmatch.fnmatchcase(f, pat) or fnmatch.fnmatchcase(f.rsplit("/", 1)[-1], pat))]


def capped_lines(path, counts):
    """Decoded lines of a log, streamed with a line cap: a line over LINE_MAX bytes is counted as long_lines and
    skipped without being kept. A BOM is removed, lines that are not UTF-8 are counted and dropped."""
    f = gzip.open(path, "rb") if str(path).lower().endswith(".gz") else open(path, "rb")
    with f:
        first = True
        while True:
            raw = f.readline(LINE_MAX + 1)
            if not raw:
                return
            if len(raw) > LINE_MAX and not raw.endswith(b"\n"):
                counts.add("long_lines")
                while raw and not raw.endswith(b"\n"):
                    raw = f.readline(LINE_MAX + 1)
                first = False
                continue
            if first:
                raw, first = (raw[3:] if raw.startswith(b"\xef\xbb\xbf") else raw), False
            try:
                yield raw.decode("utf-8").rstrip("\r\n")
            except UnicodeDecodeError:
                counts.add("bad_utf8_lines")


def regex_records(p, spec, counts):
    """(line number, {group: text}) of each log line the pattern matches in full. Unmatched lines are only counted."""
    rx = re.compile(spec["line_regex"])
    for i, line in enumerate(capped_lines(p, counts)):
        if not line.strip():
            continue
        m = rx.fullmatch(line)
        if m is None:
            counts.add("unmatched_lines")
            continue
        yield i, {k: (v or "") for k, v in m.groupdict().items()}


def records_of(rel, fmt, spec, counts):
    """(record number, record) of one file. JSON is loaded whole (at most JSON_MAX), JSONL and logs stream."""
    p, path = RAW / rel, segs(spec.get("records"))
    if fmt == "regex":
        yield from regex_records(p, spec, counts)
        return
    if fmt == "json":
        tops = [load_json(p, counts)]
    elif fmt in ("jsonl", "log"):
        tops = (json_line(l, counts) for l in lines_of(p, counts) if l.strip())
    elif fmt == "table":
        yield from table_rows(p, counts)
        return
    elif fmt == "mat":
        tops = [mat_load(p)]   # a struct array gives one record per element
    else:
        raise Fail("spec_no_match")
    i = 0
    for top in tops:
        if top is None:
            counts.add("not_json_lines")
            continue
        for v in (resolve(top, path) if path else [top]):
            for r in (v if isinstance(v, list) else [v]):
                yield i, r
                i += 1


def table_rows(p, counts):
    """(row number, {column: cell}) of a csv or tab member, streamed."""
    import csv
    csv.field_size_limit(1 << 30)   # long fields, such as raw arrays (PHASE4-LOG 33)
    delim = "," if str(p).lower().endswith(".csv") else "\t"
    header = None
    for i, r in enumerate(csv.reader(lines_of(p, counts), delimiter=delim)):
        if header is None:
            header = [h.strip() for h in r]
            continue
        yield i - 1, dict(zip(header, r))


def convert_records(job, tables, counts, iter_records, names):
    """The record tables of a JSON, JSONL, regex or .mat spec. iter_records(rel) gives (number, record) of one file.
    names: the Names of the matched records (only their paths become column names)."""
    import re as _re
    spec, unit = job["spec"], job["unit"]
    rx = _re.compile(spec["file_regex"]) if spec.get("file_regex") else None
    vx = _re.compile(spec["value_regex"]) if spec.get("value_regex") else None   # the unit as a part of one field
    caps_names = sorted({*(rx.groupindex if rx else ()), *(vx.groupindex if vx else ())})
    main = (spec.get("records") or "records") + ".tsv"
    children, fields = list(spec.get("children") or []), list(spec.get("fields") or [])
    seen = {"files": 0, "with_records": 0, "records": 0, "with_unit": 0, "paths": set()}
    fixed = ["_file", "_record"] + [c for c in caps_names if c != unit] + [unit]
    for rel in matched(job):
        seen["files"] += 1
        m = rx.search(rel) if rx else None
        file_cap = {k: (v or "") for k, v in (m.groupdict() if m else {}).items()}
        n = 0
        for i, r in iter_records(rel):
            n += 1
            seen["records"] += 1
            for f in fields + children:
                if f not in seen["paths"] and resolve(r, segs(f)):
                    seen["paths"].add(f)
            cap = dict(file_cap)
            if vx:
                vm = vx.search(fmt_value(one(resolve(r, segs(spec["value_field"])))) or "")
                cap.update({k: ((vm.group(k) if vm else "") or "") for k in vx.groupindex})
            u = cap.get(unit, "") if unit in cap else fmt_value(one(resolve(r, segs(unit))))
            if not u:   # a record without a unit belongs to no part: dropped and counted (U7)
                counts.add("no_unit")
                continue
            seen["with_unit"] += 1
            row = {"_file": rel, "_record": str(i), **cap}
            if fields:
                for f in fields:
                    flatten(one(resolve(r, segs(f))), f, row, len(segs(f)), names, tuple(segs(f)))
            else:
                flatten(r, "", row, 0, names, ())
                drop = [c for c in row if c not in fixed and any(c == ch or c.startswith(ch + ".") for ch in children)]
                for c in drop:
                    del row[c]
            row[unit] = u
            tables.add(main, row, fixed)
            tables.indexed(u, rel, i)
            for ch in children:
                cfixed, cpath = ["_file", unit, "_record", "_index"], tuple(segs(ch))
                for v in resolve(r, segs(ch)):
                    if isinstance(v, list):
                        items, base = list(enumerate(v)), cpath
                    elif isinstance(v, dict) and cpath in names.maps:
                        items, base = list(v.items()), cpath + ("{}",)
                    else:
                        items, base = [(0, v)], cpath
                    for j, el in items:
                        crow = {}
                        flatten(el, "", crow, 0, names, base)
                        crow.update({"_file": rel, unit: u, "_record": str(i), "_index": str(j)})   # only the unit and the parent key
                        tables.add(f"{main[:-4]}.{ch}.tsv", crow, cfixed)
        seen["with_records"] += bool(n)
    if not seen["records"]:
        raise Fail("spec_no_match", share(seen["with_records"], seen["files"]))
    if not seen["with_unit"]:
        raise Fail("spec_no_match", share(seen["with_unit"], seen["records"]))
    missing = [p for p in fields + children if p not in seen["paths"]]
    if missing:
        raise Fail("spec_no_match", share(len(fields + children) - len(missing), len(fields + children)))
    return share(seen["with_unit"], seen["records"])


def names_of(job, fmt, it):
    """The first pass: the Shape over every matched record, with the survey's key rule (90 percent of sibling objects,
    MAX_KEYS distinct keys). A table's columns come from its header under the key rule, as the survey shows them."""
    if fmt == "table":
        keys = set()
        for rel in matched(job):
            for _, r in it(rel):
                keys |= {k for k in r if key_ok(k)}
                break
        return Names(keys=keys)
    shape = Shape()
    for rel in matched(job):
        for _, r in it(rel):
            shape.walk(r)
    return Names(shape)


def convert(job):
    spec, counts = job["spec"], Counts()
    tables = Tables(job["caps"])
    fmt = spec["format"]
    if not matched(job):
        raise Fail("spec_no_match", "none")
    if fmt in ("json", "jsonl", "table", "mat", "regex"):
        it = lambda rel: records_of(rel, fmt, spec, counts)
    else:
        raise Fail("spec_no_match")
    names = names_of(job, fmt, it)
    counts.clear()
    convert_records(job, tables, counts, it, names)
    tables.start_writing()
    counts.clear()   # the second pass counts again
    got = convert_records(job, tables, counts, it, names)
    return {"tables": tables.close(), "share": got, "counts": dict(sorted(counts.items())), "inputs": matched(job)}


def trial(job):
    """The regex trial: the pattern on the first job["lines"] non-empty lines of the matched files. The runner gives
    this run a short wall timeout, so a pattern that backtracks fails here, before the convert."""
    rx, counts = re.compile(job["spec"]["line_regex"]), Counts()
    n = hit = 0
    for rel in matched(job):
        for line in capped_lines(RAW / rel, counts):
            if not line.strip():
                continue
            n += 1
            hit += rx.fullmatch(line) is not None
            if n >= job["lines"]:
                return {"lines": bucket(n), "share": share(hit, n)}
    return {"lines": bucket(n), "share": share(hit, n)}


def write_json(name, obj):
    tmp = OUT / (name + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, sort_keys=True))
    os.replace(tmp, OUT / name)


def main():
    job = json.loads(Path("/job/reader.json").read_text())
    try:
        if job["mode"] == "survey":
            write_json("survey.json", survey(job))
        elif job["mode"] == "convert":
            write_json("reader.json", convert(job))
        elif job["mode"] == "trial":
            write_json("trial.json", trial(job))
        else:
            raise Fail("spec_no_match")
    except Fail as e:
        write_json("error.json", {"code": e.code if e.code in CODES else "spec_no_match",
                                  "share": e.share if e.share in SHARES else "none"})
        sys.exit(3)
    except MemoryError:
        write_json("error.json", {"code": "cap_bytes", "share": "none"})
        sys.exit(3)


if __name__ == "__main__":
    main()
