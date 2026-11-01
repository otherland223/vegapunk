"""Data path: fetch by the runner (never by an agent), hash, split, views for the sandbox.

Two runner steps around one agent step:
1. `fetch`: download the listed files into a read-only store under the factory state (outside every
   worktree), verify the host checksums, copy documentation into the worktree by an explicit rule,
   and write the column names of every table (no values).
2. The data engineer names the unit column, the outcome columns and the reference tables.
3. `split`: assign every unit once for the whole dataset, exploration if sha256(seed:id) < ratio.
   The seed belongs to host plus record, so a new version keeps old units in their parts.
   The seed and the confirmation hashes stay with the runner, never in agent context.
The confirmation part is released only by `release_confirm` (Phase 6): a confirmatory project whose
stage 3 statement verifies now and which holds the holdout lock. Every fetch, split, mount and agent
read of data docs is logged in data_access.
"""
import csv
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from . import db

DATA_ROOT = db.STATE / "data"
USER_AGENT = "research-factory/0.2 (data fetch by the runner)"
TABLE_EXT = (".tab", ".tsv", ".csv")
ARCHIVE_EXT = (".zip", ".tar", ".tar.gz", ".tgz")
SAFE_NAME = re.compile(r"[A-Za-z0-9._ -]+")
SAFE_VERSION = re.compile(r"[0-9A-Za-z._-]+")


class DataError(Exception):
    """A fetch, licence, archive or split check failed. The task fails with class 'check'."""


# ---------------- names, records, keys ----------------

def safe_name(n):
    if not isinstance(n, str) or not SAFE_NAME.fullmatch(n) or n.startswith(".") or n in (".", ".."):
        raise DataError(f"unsafe file name from the host: {n!r}")
    return n


def safe_version(v):
    v = str(v)
    if not SAFE_VERSION.fullmatch(v) or v in (".", ".."):
        raise DataError(f"unsafe version string from the host: {v!r}")
    return v


def norm_record(host, record):
    r = str(record).strip().lower()
    for p in ("https://doi.org/", "http://doi.org/", "doi:", "https://zenodo.org/records/", "zenodo."):
        if r.startswith(p):
            r = r[len(p):]
    return r


def vnorm(v):
    """1, 1.0 and 1.0.0 are one version, 10.0 is another."""
    return re.sub(r"(\.0+)+$", "", str(v).strip().lstrip("vV")) or "0"


def store_key(host, record, version):
    slug = re.sub(r"[^a-z0-9]+", "-", norm_record(host, record)).strip("-")
    return f"{host}-{slug}-v{safe_version(version)}"


def seed_key(host, record):
    return f"{host}-" + re.sub(r"[^a-z0-9]+", "-", norm_record(host, record)).strip("-")


# ---------------- network safety ----------------

def base_url(host, default):
    return os.environ.get(f"FACTORY_HOST_{host.upper()}", default)


def is_loopback_base(base):
    h = urllib.parse.urlsplit(base).hostname or ""
    try:
        return ipaddress.ip_address(h).is_loopback
    except ValueError:
        return h == "localhost"


def host_is_global(host):
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    return bool(infos) and all(ipaddress.ip_address(i[4][0].split("%")[0]).is_global for i in infos)


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, allow_loopback):
        self.allow_loopback = allow_loopback

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urllib.parse.urlsplit(newurl)
        if u.scheme not in ("http", "https"):
            raise DataError(f"redirect to a {u.scheme!r} URL refused")
        h = u.hostname or ""
        local_ok = False
        if self.allow_loopback:
            try:
                local_ok = ipaddress.ip_address(h).is_loopback
            except ValueError:
                local_ok = h == "localhost"
        if not local_ok and not host_is_global(h):
            raise DataError(f"redirect to a local or private address refused: {h}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def opener(base):
    """No file:, ftp: or data: handlers. Redirects only over http(s) to global addresses."""
    o = urllib.request.OpenerDirector()
    for h in (urllib.request.HTTPHandler(), urllib.request.HTTPSHandler(), urllib.request.HTTPDefaultErrorHandler(),
              urllib.request.HTTPErrorProcessor(), SafeRedirect(is_loopback_base(base))):
        o.add_handler(h)
    return o


def check_url(url, base):
    u, b = urllib.parse.urlsplit(str(url)), urllib.parse.urlsplit(base)
    if (u.scheme, u.hostname, u.port) != (b.scheme, b.hostname, b.port):
        raise DataError(f"URL {str(url)[:120]!r} is not on the adapter's host {b.scheme}://{b.netloc}")
    return url


def get_json(url, base):
    req = urllib.request.Request(check_url(url, base), headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with opener(base).open(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise DataError(f"host answered {e.code} for {url[:120]}")


# ---------------- host adapters ----------------

class Dataverse:
    name = "dataverse"
    default = "https://dataverse.harvard.edu"

    def listing(self, record):
        b = base_url(self.name, self.default)
        d = get_json(f"{b}/api/datasets/:persistentId/?persistentId={urllib.parse.quote(record, safe=':/')}", b)["data"]
        v = d["latestVersion"]
        lic = v.get("license") or {}
        files = []
        for f in v["files"]:
            df = f["dataFile"]
            ck = df.get("checksum") or {}
            entry = {"name": safe_name(df["filename"]), "size": df.get("filesize"), "restricted": bool(f.get("restricted")),
                     "url": f"{b}/api/access/datafile/{int(df['id'])}", "checksum": (ck.get("type", "").lower(), ck.get("value"))}
            if df.get("tabularData") and df.get("originalFileName"):
                # the published checksum belongs to the original upload: verify that, keep the tab export for analysis
                entry["original"] = {"name": safe_name(df["originalFileName"]), "size": df.get("originalFileSize"),
                                     "url": f"{b}/api/access/datafile/{int(df['id'])}?format=original"}
            files.append(entry)
        licence = lic if isinstance(lic, str) else (lic.get("rightsIdentifier") or lic.get("name") or "")
        return {"licence": licence or v.get("termsOfUse") or "",
                "version": safe_version(f"{v.get('versionNumber')}.{v.get('versionMinorNumber')}"),
                "release_date": (v.get("releaseTime") or v.get("publicationDate") or "")[:10], "files": files,
                "landing": f"{b}/dataset.xhtml?persistentId={record}", "base": b}

    def ddi(self, record, budget):
        b = base_url(self.name, self.default)
        url = f"{b}/api/datasets/export?exporter=ddi&persistentId={urllib.parse.quote(record, safe=':/')}"
        req = urllib.request.Request(check_url(url, b), headers={"User-Agent": USER_AGENT})
        with opener(b).open(req, timeout=120) as r:
            body = r.read(20 * 1024 * 1024 + 1)
        if len(body) > 20 * 1024 * 1024:
            raise DataError("the DDI export is larger than 20 MB")
        budget.take(len(body), "codebook-ddi.xml")
        return body


class Zenodo:
    name = "zenodo"
    default = "https://zenodo.org"

    def listing(self, record):
        b = base_url(self.name, self.default)
        rid = norm_record(self.name, record)
        if not rid.isdigit():
            raise DataError(f"Zenodo record id {record!r} is not numeric")
        d = get_json(f"{b}/api/records/{rid}", b)
        lic = (d.get("metadata") or {}).get("license") or {}
        files = []
        for f in d.get("files", []):
            algo, _, val = (f.get("checksum") or ":").partition(":")
            files.append({"name": safe_name(f["key"]), "size": f.get("size"), "restricted": False,
                          "url": check_url((f.get("links") or {}).get("self") or "", b), "checksum": (algo, val)})
        return {"licence": lic.get("id", "") if isinstance(lic, dict) else str(lic),
                "version": safe_version((d.get("metadata") or {}).get("version") or d.get("revision") or d.get("id")),
                "release_date": ((d.get("metadata") or {}).get("publication_date") or "")[:10], "files": files,
                "landing": f"{b}/records/{rid}", "base": b}


ADAPTERS = {"dataverse": Dataverse(), "zenodo": Zenodo()}
LICENCE_ALIASES = {"cc0": "CC0-1.0", "cc0 1.0": "CC0-1.0", "cc0-1.0": "CC0-1.0", "cc-zero": "CC0-1.0",
                   "cc-by-4.0": "CC-BY-4.0", "cc by 4.0": "CC-BY-4.0",   # no bare "cc-by": it names no version (D-031 adjudication)
                   "apache-2.0": "Apache-2.0", "apache 2.0": "Apache-2.0", "apache license 2.0": "Apache-2.0",   # Apache-2.0 by D-031
                   "apache license, version 2.0": "Apache-2.0", "apache license version 2.0": "Apache-2.0",
                   "cc-by-nc-4.0": "CC-BY-NC-4.0", "cc by-nc 4.0": "CC-BY-NC-4.0", "cc by nc 4.0": "CC-BY-NC-4.0",   # research only (D-032)
                   "cc-by-nc-sa-4.0": "CC-BY-NC-SA-4.0", "cc by-nc-sa 4.0": "CC-BY-NC-SA-4.0", "cc by nc sa 4.0": "CC-BY-NC-SA-4.0"}
RESEARCH_ONLY = ("CC-BY-NC-4.0", "CC-BY-NC-SA-4.0")   # non-commercial: research and papers only, never product, training, evals or exports (D-032)


def norm_licence(s):
    return LICENCE_ALIASES.get(str(s).strip().lower(), str(s).strip())


# ---------------- download, checksum, archive safety ----------------

def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def digest(p, algo):
    try:
        h = hashlib.new(algo)
    except ValueError:
        raise DataError(f"unknown checksum type {algo!r}")
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


class Budget:
    """Running byte total for one dataset."""

    def __init__(self, cap):
        self.cap, self.used = cap, 0

    def take(self, n, name):
        self.used += n
        if self.used > self.cap:
            raise DataError(f"dataset is larger than the cap of {self.cap} bytes (at {name})")


def download(url, dest, base, budget, expect_size=None, pause=2.0):
    """One request every `pause` seconds (host rate limits). 4xx answers are DataError (no retry)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    check_url(url, base)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    time.sleep(pause)
    part = dest.with_name(dest.name + ".part")
    try:
        with opener(base).open(req, timeout=120) as r, open(part, "wb") as f:
            for b in iter(lambda: r.read(1 << 20), b""):
                budget.take(len(b), dest.name)
                f.write(b)
    except urllib.error.HTTPError as e:
        part.unlink(missing_ok=True)
        if 400 <= e.code < 500:
            raise DataError(f"host answered {e.code} for {dest.name}")
        raise
    except DataError:
        part.unlink(missing_ok=True)
        raise
    if expect_size is not None and part.stat().st_size != expect_size:
        raise DataError(f"{dest.name}: size {part.stat().st_size} differs from the listing {expect_size}")
    part.rename(dest)
    return dest


def safe_extract(archive, dest, max_members=10000, *, max_total):
    """Unpack into a new empty directory. Refuse absolute paths, '..', links, devices and size bombs."""
    dest = Path(dest)
    if dest.exists() and any(dest.iterdir()):
        raise DataError(f"extract target {dest} is not empty")
    dest.mkdir(parents=True, exist_ok=True)
    name = str(archive).lower()

    def check(n, size, is_link):
        if n.startswith("/") or ".." in Path(n).parts or "\x00" in n:
            raise DataError(f"archive member {n!r} leaves the target directory")
        if is_link:
            raise DataError(f"archive member {n!r} is a link")
        return size

    try:
        if name.endswith(".zip"):
            with zipfile.ZipFile(archive) as z:
                infos = z.infolist()
                if len(infos) > max_members:
                    raise DataError(f"archive has {len(infos)} members (cap {max_members})")
                total = sum(check(i.filename, i.file_size, (i.external_attr >> 16) & 0o170000 == 0o120000) for i in infos)
                if total > max_total:
                    raise DataError(f"archive unpacks to {total} bytes (cap {max_total})")
                z.extractall(dest)
        elif name.endswith(ARCHIVE_EXT):
            with tarfile.open(archive) as t:
                ms = t.getmembers()
                if len(ms) > max_members:
                    raise DataError(f"archive has {len(ms)} members (cap {max_members})")
                for m in ms:
                    if not (m.isfile() or m.isdir()):
                        raise DataError(f"archive member {m.name!r} is a link or device")
                total = sum(check(m.name, m.size, False) for m in ms)
                if total > max_total:
                    raise DataError(f"archive unpacks to {total} bytes (cap {max_total})")
                t.extractall(dest, filter="data")
        else:
            raise DataError(f"{archive} is not a known archive type")
    except (zipfile.BadZipFile, tarfile.TarError, OSError) as e:
        raise DataError(f"archive {Path(archive).name} cannot be unpacked: {e}")
    return dest


def make_read_only(root):
    for p in sorted(Path(root).rglob("*"), reverse=True):
        p.chmod(0o444 if p.is_file() else 0o555)
    Path(root).chmod(0o555)


# ---------------- docs rule and column names ----------------

def looks_like_table(path, lines=20):
    """A sniff of the first lines: at least 5 lines with the same field count of 3 or more."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            head = [next(f, "") for _ in range(lines)]
    except OSError:
        return True
    for delim in ("\t", ",", ";", "|"):
        counts = [l.count(delim) + 1 for l in head if l.strip()]
        for c in set(counts):
            if c >= 3 and counts.count(c) >= 5:
                return True
    return False


DDI_STAT_TAGS = {"sumStat", "catStat", "valrng", "invalrng", "stdCatgry"}


def strip_ddi_stats(xml_bytes):
    """Remove every statistic from a DDI codebook (sumStat, catStat, value ranges): they describe the full sample,
    the confirmation part included. Variable names, labels, questions and category labels stay."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as e:
        raise DataError(f"the DDI export is not XML: {e}")
    for parent in root.iter():
        for child in list(parent):
            if child.tag.rsplit("}", 1)[-1] in DDI_STAT_TAGS:
                parent.remove(child)
    return ET.tostring(root, encoding="utf-8")


# Document types allowed into a worktree. Everything else stays in the store: binary data (.dta, .sav, .rds, .xlsx),
# generated outputs (.tex tables, .eps and image figures, .log, rendered .html), which carry full-sample statistics,
# and uploaded .xml codebooks, which can carry them too (the runner writes its own DDI codebook without statistics).
DOC_EXT = (".txt", ".md", ".pdf", ".do", ".ado", ".r", ".py", ".sas", ".sps", ".m", ".jl")
LOG_MARKS = ("Number of obs", "Coef.", "Std. Err.", "Residual standard error", "log type:", "Prob > ")
NUM = re.compile(r"^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?%?$")


def id_values(root, files, cap=200_000):
    """Values of the deposit's own id-like columns (text of 3 or more characters, 90 percent unique over at least
    20 rows): a document that repeats them holds data."""
    out = set()
    for e in files:
        p = Path(root) / "raw" / e["name"]
        if not e["name"].lower().endswith(TABLE_EXT) or not p.is_file():
            continue
        try:
            _, rows = read_table(p)
        except DataError:
            continue
        body = rows[1:]
        for i in range(len(rows[0])):
            vals = [r[i].strip() for r in body if len(r) > i and len(r[i].strip()) >= 3]
            if len(vals) >= 20 and len(set(vals)) >= 0.9 * len(vals):
                out.update(vals[: cap - len(out)])
        if len(out) >= cap:
            break
    return out


def holds_values(path, ids=frozenset()):
    """The whole file read: binary content, a Stata input block, 5 or more lines with 3 or more tokens that are
    mostly numbers, one line with more than 50 numbers, the marks of a statistics output log, or 5 or more values
    of the deposit's id columns. Such a file stays in the store."""
    raw = Path(path).read_bytes()
    if b"\x00" in raw or sum(1 for b in raw[:65536] if b < 9 or 13 < b < 32) > 0.05 * max(1, len(raw[:65536])):
        return True
    text = raw.decode("utf-8", errors="replace")
    if re.search(r"(?im)^\s*input\b[^\n]*\n(.*\n)*?\s*end\s*$", text):
        return True
    if ids and sum(1 for t in set(re.split(r"[\s,;|()\[\]{}\"'<>=:]+", text)) if t in ids) >= 5:
        return True
    rows = 0
    for line in text.splitlines():
        toks = [t for t in re.split(r"[\s,;|]+", line.strip()) if t]
        nums = sum(1 for t in toks if NUM.match(t.strip("()[]{}'\"")))
        if nums > 50:
            return True
        if len(toks) >= 3 and nums * 2 > len(toks):
            rows += 1
            if rows >= 5:
                return True
    return any(m in text for m in LOG_MARKS)


def doc_type_allowed(name):
    n = name.lower()
    if n.endswith(DOC_EXT):
        return True
    return n.startswith("readme") and "." not in n   # a bare README; README_data.json or readme.xlsx is not a document


def doc_files(root, files):
    """Files that may go into a worktree: a README or an allowed document type, not a listed table, not inside
    an archive, under 2 MB (a PDF under 5 MB), and no table found by the sniff."""
    out = []
    ids = None
    for e in files:
        n = e["name"]
        p = Path(root) / "raw" / n
        if not doc_type_allowed(n):
            continue
        if n.lower().endswith(TABLE_EXT) or n.lower().endswith(ARCHIVE_EXT) or e.get("extracted") or not p.is_file():
            continue
        cap = 64_000_000 if n.lower().endswith(".pdf") else 2_000_000   # instrument screenshots can be large PDFs
        if p.stat().st_size >= cap:
            continue
        if ids is None:
            ids = id_values(root, files)
        if not n.lower().endswith(".pdf") and (looks_like_table(p) or holds_values(p, ids)):
            continue
        out.append(n)
    return out


def read_table(path):
    """Rows of a tab, tsv or csv file. Strict decoding (with a BOM allowed): a bad file is a DataError."""
    delim = "," if str(path).lower().endswith(".csv") else "\t"
    try:
        with open(path, newline="", encoding="utf-8-sig", errors="strict") as f:
            rows = list(csv.reader(f, delimiter=delim))
    except (UnicodeDecodeError, csv.Error, OSError) as e:
        raise DataError(f"table {Path(path).name} cannot be read: {e}")
    if not rows:
        raise DataError(f"table {Path(path).name} is empty")
    return delim, rows


def columns_of(path):
    """Column names and a coarse type per column, without any value."""
    _, rows = read_table(path)
    header = [h.strip().strip('"') for h in rows[0]]
    types = []
    for i in range(len(header)):
        vals = [r[i] for r in rows[1:201] if len(r) > i and r[i].strip()]
        kind = "empty"
        if vals:
            try:
                [float(v) for v in vals]
                kind = "number"
            except ValueError:
                kind = "text"
        types.append(kind)
    return {"columns": header, "types": types, "rows": len(rows) - 1}


# ---------------- step 1: fetch ----------------

def store_dir(key):
    return DATA_ROOT / "store" / key


def fetch(spec, policy, wt):
    """Fetch one dataset of a data plan into the read-only store. spec: {id, host, record, version, licence, files?}.
    Returns the public record (no values, no seed)."""
    host = spec["host"]
    if host not in policy["hosts"] or host not in ADAPTERS:
        raise DataError(f"host {host!r} is not on the allow list {sorted(policy['hosts'])}")
    meta = ADAPTERS[host].listing(spec["record"])
    lic = norm_licence(meta["licence"])
    if lic not in policy["licences"]:
        raise DataError(f"licence {meta['licence']!r} of {spec['record']} is unknown or not allowed (allowed: {sorted(policy['licences'])})")
    if spec.get("licence") and norm_licence(spec["licence"]) != lic:
        raise DataError(f"the plan says licence {spec['licence']!r}, the host says {meta['licence']!r}")
    if spec.get("version") and vnorm(spec["version"]) != vnorm(meta["version"]):
        raise DataError(f"the plan names version {spec['version']!r}, the host has {meta['version']!r}")
    by_name = {}
    for f in meta["files"]:
        if f["name"] in by_name:
            raise DataError(f"the host lists the file name {f['name']!r} twice")
        by_name[f["name"]] = f
    wanted = [f["name"] if isinstance(f, dict) else f for f in (spec.get("files") or [])] or \
             [n for n, f in by_name.items() if not f["restricted"]]
    # a plan may name a file with the deposit's folder path: the host lists the bare name, which must then be unique
    wanted = [n if n in by_name else n.replace("\\", "/").rsplit("/", 1)[-1] for n in wanted]
    missing = [n for n in wanted if n not in by_name]
    if missing:
        raise DataError(f"files not in the host listing: {missing[:5]}. The host lists: {sorted(by_name)[:60]}")
    if any(by_name[n]["restricted"] for n in wanted):
        raise DataError("restricted files need access rights: not fetched")
    sizes = {n: (by_name[n].get("size") or 0) + ((by_name[n].get("original") or {}).get("size") or 0) for n in wanted}
    if sum(sizes.values()) > policy["size_cap"]:
        raise DataError(f"dataset size {sum(sizes.values())} bytes is over the cap {policy['size_cap']}: "
                        + ", ".join(f"{n} {s}" for n, s in sorted(sizes.items(), key=lambda x: -x[1])[:10]))
    key = store_key(host, spec["record"], meta["version"])
    root = store_dir(key)
    if (root / "catalogue.json").exists():   # fetched before: same files and, later, the same split for every project
        rec = json.loads((root / "catalogue.json").read_text())
        rec.update(reused=True, id=spec["id"], **plan_notes(spec))
        write_worktree_files(rec, root, wt)
        return rec
    tmp = root.with_name(root.name + ".fetching")
    shutil.rmtree(tmp, ignore_errors=True)
    budget = Budget(policy["size_cap"])
    files, unpacked = [], 0
    base = meta["base"]
    for n in wanted:
        f = by_name[n]
        entry = {"name": n, "size": f.get("size")}
        algo, val = f["checksum"]
        if f.get("original"):
            o = f["original"]
            p = download(o["url"], tmp / "raw" / "original" / o["name"], base, budget, o.get("size"))
            entry["original"] = {"name": o["name"], "sha256": sha256(p)}
            if algo and val and digest(p, algo) != val:
                raise DataError(f"{o['name']}: {algo} differs from the host's checksum")
            p = download(f["url"], tmp / "raw" / n, base, budget, f.get("size"))
            entry["checksum_note"] = "host checksum verified on the original upload, this file is the host's archival export"
        else:
            p = download(f["url"], tmp / "raw" / n, base, budget, f.get("size"))
            if algo and val and digest(p, algo) != val:
                raise DataError(f"{n}: {algo} differs from the host's checksum")
            if not (algo and val):
                entry["checksum_note"] = "the host gives no checksum"
        entry["sha256"] = sha256(p)
        if n.lower().endswith(ARCHIVE_EXT):
            # all archives of one dataset share the cap (D-033 adjudication)
            d = safe_extract(p, tmp / "raw" / (n + ".d"), max_total=policy["size_cap"] - unpacked)
            unpacked += sum(x.stat().st_size for x in d.rglob("*") if x.is_file())
            entry["archive_members"] = sorted(str(x.relative_to(d)) for x in d.rglob("*") if x.is_file())[:200]
        files.append(entry)
    tables = {}
    for e in files:
        if e["name"].lower().endswith(TABLE_EXT):
            tables[e["name"]] = columns_of(tmp / "raw" / e["name"])
    rec = {"id": spec["id"], "key": key, "host": host, "record": spec["record"], "version": meta["version"], "licence": lic,
           "licence_as_seen": meta["licence"], "release_date": meta["release_date"], "landing": meta["landing"],
           "fetched": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "files": files, "tables": tables,
           "research_only": lic in RESEARCH_ONLY}
    rec["docs"] = [{"name": n, "sha256": next(e["sha256"] for e in files if e["name"] == n)} for n in doc_files(tmp, files)]
    if spec.get("ddi") and hasattr(ADAPTERS[host], "ddi"):   # the codebook as a document, without any full-sample statistic
        xml = strip_ddi_stats(ADAPTERS[host].ddi(spec["record"], budget))
        (tmp / "raw" / "codebook-ddi.xml").write_bytes(xml)
        rec["docs"].append({"name": "codebook-ddi.xml", "sha256": sha256(tmp / "raw" / "codebook-ddi.xml"),
                            "note": "DDI export of the host, summary statistics and category counts removed"})
    (tmp / "catalogue.json").write_text(json.dumps(rec, indent=2))
    rec.update(plan_notes(spec))   # the plan's own reading of the terms, for this project's register row only
    tmp.rename(root)
    make_read_only(root)
    write_worktree_files(rec, root, wt)
    return rec


def plan_notes(spec):
    """What the data plan states about use and terms (an agent's reading, shown as such in the register row)."""
    return {k: str(spec[k])[:600] for k in ("commercial_use", "licence_quote") if spec.get(k)}


def write_worktree_files(rec, root, wt):
    """Docs (untrusted text for the agents), column names per table, and the register row."""
    docs = Path(wt) / "data" / "docs" / rec["id"]
    if docs.exists():
        shutil.rmtree(docs)   # no file of an older fetch or another deposit stays in this folder
    docs.mkdir(parents=True)
    # the current rule, not the list stored at the first fetch: it can drop files and add newly allowed ones
    sha = {e["name"]: e.get("sha256") for e in rec["files"]}
    rec["docs"] = [{"name": n, "sha256": sha.get(n)} for n in doc_files(root, rec["files"])] + \
                  [d for d in rec["docs"] if d["name"] == "codebook-ddi.xml"]
    for d in rec["docs"]:
        (docs / d["name"]).write_bytes((Path(root) / "raw" / d["name"]).read_bytes())
    cat = Path(wt) / "data" / "catalogue"
    cat.mkdir(parents=True, exist_ok=True)
    (cat / f"{rec['id']}.columns.json").write_text(json.dumps(rec["tables"], indent=2))
    pub = {k: v for k, v in rec.items() if k not in ("tables",)}
    (cat / f"{rec['id']}.json").write_text(json.dumps(pub, indent=2))
    (cat / f"{rec['id']}.md").write_text(
        f"# Data register row: {rec['id']}\n\n| Field | Value |\n|---|---|\n"
        f"| Source | {rec['landing']} |\n| Record | {rec['record']} version {rec['version']} |\n"
        f"| Licence (as seen at fetch) | {rec['licence_as_seen']} ({rec['licence']}) |\n"
        f"| Commercial use (licence) | {'yes' if rec['licence'] in ('CC0-1.0', 'CC-BY-4.0', 'Apache-2.0') else 'no' if rec['licence'] in RESEARCH_ONLY else 'check'} |\n"
        + (f"| Licence conditions (D-031) | redistribution keeps the licence text and any NOTICE file and states changes |\n"
           if rec['licence'] == 'Apache-2.0' else "")
        + (f"| Research only (D-032) | yes: papers may report results with attribution. Never product, training, evals or exports |\n"
           if rec.get('research_only') else "")
        + (f"| Commercial use and terms (data plan's reading) | {rec['commercial_use']} |\n" if rec.get("commercial_use") else "")
        + (f"| Licence quote (data plan) | {rec['licence_quote']} |\n" if rec.get("licence_quote") else "") +
        f"| Access route | {rec['host']} API, fetched by the runner on {rec['fetched']} |\n"
        f"| Files | {len(rec['files'])}, sha256 in the catalogue JSON |\n"
        f"| Store key | {rec['key']} |\n")


# ---------------- step 3: split ----------------

def norm_unit(v):
    """One spelling per unit id: 7, 7.0 and 7.0E0 are one unit (a table export may write ids as decimals or in
    scientific notation). Plain digit strings stay as they are, so leading zeros keep their meaning."""
    import decimal
    s = str(v).strip().strip('"').strip()
    if re.fullmatch(r"-?(\d+\.\d*|\d*\.\d+|\d+)([eE][-+]?\d+)?", s) and not re.fullmatch(r"-?\d+", s):
        try:
            d = decimal.Decimal(s)
            if d == d.to_integral_value():
                return str(int(d))
        except decimal.InvalidOperation:
            pass
    return s


def unit_seed(host, record):
    """One seed per host plus record, created once, kept outside every worktree."""
    p = DATA_ROOT / "seeds" / f"{seed_key(host, record)}.json"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps({"seed": secrets.token_hex(16), "created": time.time()}))
        try:
            os.link(tmp, p)   # atomic: the first writer wins
        except FileExistsError:
            pass
        tmp.unlink(missing_ok=True)
        p.chmod(0o444)
    return json.loads(p.read_text())["seed"]


def in_explore(seed, unit, ratio):
    return int(hashlib.sha256(f"{seed}:{unit}".encode()).hexdigest(), 16) / 2 ** 256 < ratio


def split(key, units, policy):
    """Split every listed table of a fetched dataset by unit. units: {unit_column, outcome_columns, reference_tables}.
    Returns (public, private). public holds counts and exploration hashes, private the seed and confirmation hashes."""
    root = store_dir(key)
    cat = json.loads((root / "catalogue.json").read_text())
    ucol = units["unit_column"]
    refs = set(units.get("reference_tables") or [])
    meta_p = root / "split" / "meta.json"
    if meta_p.exists():
        meta = json.loads(meta_p.read_text())
        if meta["unit_column"] != ucol:
            raise DataError(f"dataset {key} is already split by {meta['unit_column']!r}, not {ucol!r}")
        if sorted(refs) != meta["public"]["reference_tables"]:
            raise DataError(f"dataset {key} is already split with reference tables {meta['public']['reference_tables']}")
        public = dict(meta["public"], outcome_columns=units.get("outcome_columns") or [], reused=True)   # outcomes belong to the project
        return public, meta["private"]
    for e in cat["files"]:
        for m in e.get("archive_members", []):
            if m.lower().endswith(TABLE_EXT):
                raise DataError(f"table {m} inside the archive {e['name']} cannot be split: list it as its own file")
    seed = unit_seed(cat["host"], cat["record"])
    ratio = float(policy["split_ratio"])
    tables = [e["name"] for e in cat["files"] if e["name"].lower().endswith(TABLE_EXT)]
    unknown = refs - set(tables)
    if unknown:
        raise DataError(f"reference tables not in the dataset: {sorted(unknown)}")
    work = root.with_name(root.name + ".split")
    shutil.rmtree(work, ignore_errors=True)
    pub_tables, priv_tables, all_units = [], [], set()
    for t in tables:
        delim, rows = read_table(root / "raw" / t)
        header = [h.strip().strip('"') for h in rows[0]]
        ex_p, co_p = work / "explore" / t, work / "confirm" / t
        ex_p.parent.mkdir(parents=True, exist_ok=True); co_p.parent.mkdir(parents=True, exist_ok=True)
        if t in refs:
            if ucol in header:
                raise DataError(f"table {t} has the unit column {ucol!r}, so it holds person rows and cannot be a reference table")
            shutil.copyfile(root / "raw" / t, ex_p); shutil.copyfile(root / "raw" / t, co_p)
            pub_tables.append({"file": t, "reference": True, "rows": len(rows) - 1, "explore_sha256": sha256(ex_p)})
            priv_tables.append({"file": t, "confirm_sha256": sha256(co_p)})
            continue
        if ucol not in header:
            raise DataError(f"table {t} has no column {ucol!r}: name the right unit column, or mark the table as a reference table")
        k = header.index(ucol)
        n_ex = n_co = no_unit = short = 0
        units_ex, units_co = set(), set()
        with open(ex_p, "w", newline="") as fe, open(co_p, "w", newline="") as fc:
            we, wc = csv.writer(fe, delimiter=delim), csv.writer(fc, delimiter=delim)
            we.writerow(rows[0]); wc.writerow(rows[0])
            for r in rows[1:]:
                if len(r) < len(header):
                    short += 1
                u = norm_unit(r[k]) if len(r) > k else ""
                if not u:
                    no_unit += 1
                    wc.writerow(r); n_co += 1   # rows without a unit go to confirmation and are counted
                    continue
                if in_explore(seed, u, ratio):
                    we.writerow(r); n_ex += 1; units_ex.add(u)
                else:
                    wc.writerow(r); n_co += 1; units_co.add(u)
        all_units |= units_ex | units_co
        pub_tables.append({"file": t, "rows_explore": n_ex, "rows_confirm": n_co, "units_explore": len(units_ex),
                           "units_confirm": len(units_co), "rows_without_unit": no_unit, "short_rows": short,
                           "explore_sha256": sha256(ex_p)})
        priv_tables.append({"file": t, "confirm_sha256": sha256(co_p)})
    person = [p for p in pub_tables if not p.get("reference")]
    if len(person) > 1 and len(all_units) > 1.5 * max(p["units_explore"] + p["units_confirm"] for p in person):
        # the same persons under two spellings would land in both parts: refuse rather than guess
        raise DataError(f"the person tables share few unit ids in {ucol!r} ({len(all_units)} distinct over "
                        f"{[p['units_explore'] + p['units_confirm'] for p in person]} per table): check how the ids are written")
    if len(all_units) < policy.get("min_units", 50):
        raise DataError(f"only {len(all_units)} units in {ucol!r}: at least {policy.get('min_units', 50)} are needed for a split")
    public = {"key": key, "unit_column": ucol, "ratio": ratio, "units": len(all_units), "tables": pub_tables,
              "outcome_columns": units.get("outcome_columns") or [], "reference_tables": sorted(refs),
              "rule": "every unit once for the whole dataset: exploration if sha256(seed:unit) < ratio"}
    private = {"seed_key": seed_key(cat["host"], cat["record"]), "seed": seed, "tables": priv_tables}
    (work / "meta.json").write_text(json.dumps({"unit_column": ucol, "public": public, "private": private}, indent=2))
    os.chmod(root, 0o755)   # open the store for one rename, then everything is read-only again
    try:
        work.rename(root / "split")
    finally:
        make_read_only(root)
    return public, private


# ---------------- views for the sandbox and the access log ----------------

def release_confirm(con, project, key):
    """The one gate in front of the confirmation part. Returns its host directory or raises DataError.
    It needs: the project is confirmatory (effective mode), its stage 3 statement verifies now with the current
    hashes, the project holds the holdout lock of the dataset's seed key, and the trust root is root-owned
    (test mode excepted)."""
    import importlib
    from . import gates, owner
    proj = con.execute("SELECT * FROM projects WHERE id=?", (project,)).fetchone()
    if not proj or gates.effective_mode(con, project) != "confirmatory":
        raise DataError("the confirmation part is released only to a confirmatory project")
    pack = importlib.import_module(f"factory.packs.{proj['pack']}.pack")
    st3 = getattr(pack, "PREREG_STAGE", "3-design")
    ok, problems, info = owner.decision(con, pack, project, st3, gates.last_input(con, pack, project, st3))
    if not ok:
        raise DataError("the confirmation part is not released: the stage 3 statement does not hold now ("
                        + "; ".join(problems[:5]) + ")")
    sk = confirm_seed_key(con, key)
    r = con.execute("SELECT project FROM holdout_locks WHERE seed_key=?", (sk,)).fetchone()
    if not r or r[0] != project:
        raise DataError(f"the confirmation part of {key} is not released: this project does not hold the holdout lock of {sk}")
    if info.get("trust_root") != "root-owned" and not owner.test_mode(con):
        raise DataError(f"the confirmation part is not released: trust root {info.get('trust_root')} (owner step O2 puts it under root)")
    root = store_dir(key)
    if not (root / "split" / "confirm").exists():
        raise DataError(f"dataset {key} is not split yet")
    return root / "split" / "confirm"


def confirm_seed_key(con, key):
    """The seed key of a stored dataset: from its private split meta, else from host and record."""
    m = store_dir(key) / "split" / "meta.json"
    if m.exists():
        sk = (json.loads(m.read_text()).get("private") or {}).get("seed_key")
        if sk:
            return sk
    r = con.execute("SELECT host, record FROM datasets WHERE key=?", (key,)).fetchone()
    return seed_key(r["host"], r["record"]) if r else key


def view(con, key, part, project, run, withhold=()):
    """Host directory of a data part for a read-only sandbox mount. Logged. The confirmation part goes
    through release_confirm. `withhold` names columns the view leaves out."""
    root = store_dir(key)
    if not (root / "split").exists():
        raise DataError(f"dataset {key} is not split yet")
    if part == "confirm":
        try:
            p = release_confirm(con, project, key)
        except DataError:
            log_access(con, key, project, run, "refused", part, str(root))
            raise
    else:
        p = root / "split" / "explore"
    if withhold:
        p = withheld_copy(p, sorted(withhold), DATA_ROOT / "views")
    log_access(con, key, project, run, "mount" + ("_withheld:" + ",".join(sorted(withhold)) if withhold else ""), part, str(p))
    return p


def part_path(key, part, withhold=(), pilot_units=None, con=None, project=None):
    """Host directory of a split part, without logging (the runner logs the mount when it ingests the run).
    The confirmation part only through release_confirm (it needs the ledger and the project). pilot_units limits
    the exploration part to that many units, chosen by a seeded hash rank (the same units every time)."""
    root = store_dir(key)
    if not (root / "split").exists():
        raise DataError(f"dataset {key} is not split yet")
    if part != "explore":
        if con is None or not project:
            raise DataError("the confirmation part is released only through release_confirm")
        return release_confirm(con, project, key)
    p = root / "split" / "explore"
    if pilot_units:
        p = pilot_copy(key, p, int(pilot_units))
    return withheld_copy(p, sorted(withhold), DATA_ROOT / "views") if withhold else p


def pilot_units_of(key, n):
    """The n exploration units with the lowest sha256(seed:pilot:unit)."""
    root = store_dir(key)
    meta = json.loads((root / "split" / "meta.json").read_text())
    seed, ucol = meta["private"]["seed"], meta["unit_column"]
    units = set()
    for f in sorted((root / "split" / "explore").iterdir()):
        if f.name.lower().endswith(TABLE_EXT) and f.name not in meta["public"].get("reference_tables", []):
            _, rows = read_table(f)
            header = [h.strip().strip('"') for h in rows[0]]
            if ucol in header:
                k = header.index(ucol)
                units |= {norm_unit(r[k]) for r in rows[1:] if len(r) > k and norm_unit(r[k])}
    ranked = sorted(units, key=lambda u: hashlib.sha256(f"{seed}:pilot:{u}".encode()).hexdigest())
    return ucol, ranked[:n], meta["public"].get("reference_tables", [])


def pilot_copy(key, src, n):
    ucol, keep, refs = pilot_units_of(key, n)
    tag = hashlib.sha256(json.dumps([key, n]).encode()).hexdigest()[:16]
    dst = DATA_ROOT / "views" / f"pilot-{tag}"
    if dst.exists():
        return dst
    tmp = dst.with_name(dst.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    keep = set(keep)
    for f in sorted(Path(src).iterdir()):
        if not f.name.lower().endswith(TABLE_EXT):
            continue
        if f.name in refs:
            shutil.copyfile(f, tmp / f.name)
            continue
        delim, rows = read_table(f)
        header = [h.strip().strip('"') for h in rows[0]]
        k = header.index(ucol) if ucol in header else None
        with open(tmp / f.name, "w", newline="") as fo:
            w = csv.writer(fo, delimiter=delim)
            w.writerow(rows[0])
            for r in rows[1:]:
                if k is not None and len(r) > k and norm_unit(r[k]) in keep:
                    w.writerow(r)
    tmp.rename(dst)
    make_read_only(dst)
    return dst


def withheld_copy(src, cols, views_root):
    """A read-only copy of every table in src without the named columns. Cached by source and column list."""
    key = hashlib.sha256(json.dumps([str(src), cols]).encode()).hexdigest()[:16]
    dst = Path(views_root) / key
    if dst.exists():
        return dst
    tmp = dst.with_name(key + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    for f in sorted(Path(src).iterdir()):
        if not f.name.lower().endswith(TABLE_EXT):
            continue
        delim, rows = read_table(f)
        keep = [i for i, h in enumerate(rows[0]) if h.strip().strip('"') not in cols]
        with open(tmp / f.name, "w", newline="") as fo:
            w = csv.writer(fo, delimiter=delim)
            for row in rows:
                w.writerow([row[i] for i in keep if i < len(row)])
    tmp.rename(dst)
    make_read_only(dst)
    return dst


def log_access(con, dataset, project, run, kind, part, path, script_sha=None, task_type=None):
    con.execute("INSERT INTO data_access(dataset, project, run, kind, part, path, created, script_sha, task_type) VALUES(?,?,?,?,?,?,?,?,?)",
                (dataset, project, run, kind, part, path, time.time(), script_sha, task_type))


def log_agent_reads(con, project, run, canary_path):
    """Agent reads of data docs in the worktree count as data access (contamination log).
    Searches over the whole worktree or data/ count too, and blocked WebFetch calls are logged."""
    if not Path(canary_path).exists():
        return 0
    n = 0
    for line in Path(canary_path).read_text().splitlines():
        try:
            c = json.loads(line)
        except Exception:
            continue
        t = str(c.get("target") or "")
        tool, blocked = c.get("tool"), c.get("decision") == "block"
        if tool in ("Read", "Grep", "Glob") and (t.startswith("data/") or t in (".", "", "data") or (tool != "Read" and "data" in t)):
            parts = t.split("/")
            ds = parts[2] if len(parts) > 2 and parts[1] in ("docs", "catalogue") else None
            if ds and parts[1] == "catalogue":
                ds = re.sub(r"(\.columns)?\.(json|md)$", "", ds)
            if ds:   # logged by store key, so a later project on the same data sees the read (6.7)
                k = con.execute("SELECT key FROM dataset_names WHERE project=? AND slug=?", (project, ds)).fetchone()
                ds = k[0] if k else ds
            log_access(con, ds, project, run, "agent_read_blocked" if blocked else "agent_read", "docs", t)
            n += 1
        elif tool == "WebFetch" and blocked:
            log_access(con, None, project, run, "web_blocked", "web", t[:300])
            n += 1
    return n


def register_markdown(con):
    L = ["| Store key | Record | Version | Licence | Fetched | Unit | Projects |", "|---|---|---|---|---|---|---|"]
    for r in con.execute("SELECT * FROM datasets ORDER BY key"):
        projects = ", ".join(sorted({x[0] for x in con.execute("SELECT DISTINCT project FROM data_access WHERE dataset=?", (r["key"],)) if x[0]}))
        split = json.loads(r["split_public"] or "{}")
        L.append(f"| {r['key']} | {r['record']} | {r['version']} | {r['licence']} | {r['fetched']} | {split.get('unit_column', 'not split')} | {projects} |")
    return "\n".join(L)
