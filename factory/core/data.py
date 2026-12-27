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
import contextlib
import csv
import fcntl
import fnmatch
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from . import analysis, db

csv.field_size_limit(1 << 30)   # converted tables can hold long fields, such as raw arrays from .mat files (PHASE4-LOG 33)

DATA_ROOT = db.STATE / "data"
USER_AGENT = "research-factory/0.2 (data fetch by the runner)"
TABLE_EXT = (".tab", ".tsv", ".csv")
ARCHIVE_EXT = (".zip", ".tar", ".tar.gz", ".tgz")
SAFE_NAME = re.compile(r"[A-Za-z0-9._ -]+")
SAFE_VERSION = re.compile(r"[0-9A-Za-z._-]+")


class DataError(Exception):
    """A fetch, licence, archive or split check failed. The task fails with class 'check'."""


class ReaderError(DataError):
    """A sandbox reader failed. Its text is a fixed code and a match share bucket only, never an exception message:
    handoffs and fix rounds carry it, the sandbox stderr stays in the run log (DATA-READERS-PLAN)."""
    CODES = ("member_too_large", "mat_v73_unsupported", "mat_v4_unsupported", "mat_object_unsupported", "pdf_no_text", "pdf_broken",
             "bad_utf8_lines", "spec_no_match", "cap_rows", "cap_bytes", "timeout", "disk_low", "reader_error",
             "regex_trial_timeout")
    SHARES = ("none", "under half", "half or more", "all")

    def __init__(self, code, share=None, where=""):
        self.code = code if code in self.CODES else "reader_error"
        self.share = share if share in self.SHARES else None
        super().__init__(f"reader {self.code}" + (f", match share {self.share}" if self.share else "") + (f" ({where})" if where else ""))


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
    if host in RECORD_ID:   # one id for a DOI, a page address or the bare id, so a record has one store key
        m = RECORD_ID[host].search(r)
        return next(g for g in m.groups() if g) if m else r
    for p in ("https://doi.org/", "http://doi.org/", "doi:", "https://zenodo.org/records/", "zenodo.", "local:", "sha256:"):
        if r.startswith(p):
            r = r[len(p):]
    return r


# OpenNeuro dsNNNNNN, Figshare article number (also on university portals), OSF five-character id, Dryad DOI
RECORD_ID = {"openneuro": re.compile(r"(?<![a-z0-9])(ds[0-9]{6})(?![0-9])"),
             "figshare": re.compile(r"(?:/articles/(?:[^/]+/)*?([0-9]{5,10})(?:/[0-9]+)?|(?<![0-9])([0-9]{5,10})(?:\.v[0-9]+)?)/?$"),
             "osf": re.compile(r"(?:^|osf\.io/)([a-z0-9]{5})/?$"),
             "dryad": re.compile(r"(10\.[0-9]{4,5}/[a-z0-9./_-]*[a-z0-9])")}


def flat_name(path):
    """A host path as one safe file name: folders joined by "__", other signs as "_"."""
    return safe_name(re.sub(r"[^A-Za-z0-9._ -]", "_", str(path).strip("/").replace("/", "__")))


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


def get_json(url, base, post=None):
    req = urllib.request.Request(check_url(url, base), headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    if post is not None:
        req.data = json.dumps(post).encode()
        req.add_header("Content-Type", "application/json")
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


class Local:
    """Host `local` (E10): an experiment pack export in the factory's own store, named by its manifest sha256.
    Fetched only if the owner signed that manifest sha (policy["signed_local"], from the ledger, never from an agent)
    and every file matches its manifest hash. No network."""
    name = "local"

    def root(self):
        return Path(os.environ.get("FACTORY_HOST_LOCAL") or (db.STATE / "experiment" / "exports"))

    def find(self, sha):
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise DataError(f"a local record is a manifest sha256 (64 hex digits), not {sha[:80]!r}")
        root = self.root()
        for m in sorted(root.glob("*/manifest.json")) if root.is_dir() else []:
            if sha256(m) == sha:
                return m.parent
        raise DataError(f"no export with manifest sha256 {sha} under {root}")

    def listing(self, record, policy=None):
        sha = norm_record("local", record)
        if sha not in (policy or {}).get("signed_local", ()):
            raise DataError(f"export manifest {sha[:12]} is not signed by the owner: "
                            "factory sign <experiment project> export manifest:<sha> approve")
        d = self.find(sha)
        man = json.loads((d / "manifest.json").read_text())
        files = []
        for f in man["files"]:
            p = d / safe_name(f["name"])
            if p.is_symlink() or not p.is_file() or sha256(p) != f["sha256"]:
                raise DataError(f"export file {f['name']} differs from its manifest hash: refused")
            files.append({"name": f["name"], "size": p.stat().st_size, "restricted": False, "url": str(p),
                          "checksum": ("sha256", f["sha256"])})
        return {"licence": man["licence"], "version": "1", "release_date": man.get("date", ""), "files": files,
                "landing": f"local:{sha}", "base": "local"}

    def get(self, f, dest, budget):
        """Copy one export file into the fetch folder (in place of a download)."""
        dest.parent.mkdir(parents=True, exist_ok=True)
        budget.take(Path(f["url"]).stat().st_size, dest.name)
        shutil.copyfile(f["url"], dest)
        return dest


class OpenNeuro:
    """Brain recordings in BIDS folders. A dataset can hold hundreds of GB, so a plan always names its files (patterns
    allowed) and never gets all of them by an empty list. Every file link carries its S3 version, so a snapshot stays fixed."""
    name = "openneuro"
    default = "https://openneuro.org"
    must_name_files = True

    def listing(self, record, version=None):
        b, s3 = base_url(self.name, self.default), base_url("openneuro_files", "https://s3.amazonaws.com")
        ds = norm_record(self.name, record)
        if not re.fullmatch(r"ds[0-9]{6}", ds):
            raise DataError(f"OpenNeuro record {record!r} names no dataset id (dsNNNNNN)")
        m = re.search(r"\.v([0-9]+(?:\.[0-9]+)*)$|/versions/([0-9.]+)", str(record).strip().lower())
        tag = (m.group(1) or m.group(2)) if m else version if re.fullmatch(r"[0-9]+(\.[0-9]+)*", str(version or "")) else None
        if not tag:
            d = self.ask(b, "query($d:ID!){dataset(id:$d){latestSnapshot{tag}}}", {"d": ds}).get("dataset")
            tag = ((d or {}).get("latestSnapshot") or {}).get("tag")
        s = tag and self.ask(b, "query($d:ID!,$t:String!){snapshot(datasetId:$d,tag:$t){tag created description{License} "
                             "files(recursive:true){id filename size directory urls}}}", {"d": ds, "t": tag}).get("snapshot")
        if not s:
            raise DataError(f"OpenNeuro has no snapshot {tag!r} of {ds}")
        files = []
        for f in s["files"]:
            if f.get("directory") or any(x.startswith(".") for x in f["filename"].split("/")) or not f.get("urls"):
                continue
            annex = re.match(r"(SHA256|MD5)E?-(?:[a-z][0-9]+-)*-([0-9a-f]+)", f.get("id") or "")
            ck = (annex.group(1).lower(), annex.group(2)) if annex else ("git-blob-sha1", f.get("id"))
            if not urllib.parse.urlsplit(f["urls"][0]).path.startswith(f"/openneuro.org/{ds}/"):
                raise DataError(f"file link of {f['filename'][:80]} is outside the dataset")
            files.append({"name": flat_name(f["filename"]), "path": f["filename"], "size": f.get("size"), "restricted": False,
                          "url": check_url(f["urls"][0], s3), "base": s3, "checksum": ck})
        return {"licence": (s.get("description") or {}).get("License") or "", "version": safe_version(s["tag"]),
                "release_date": (s.get("created") or "")[:10], "files": files, "landing": f"{b}/datasets/{ds}/versions/{s['tag']}", "base": b}

    def ask(self, b, query, variables):
        return get_json(f"{b}/crn/graphql", b, {"query": query, "variables": variables}).get("data") or {}


class Figshare:
    """Figshare and the university portals that run on it (Monash Bridges and others): one article per record."""
    name = "figshare"
    default = "https://api.figshare.com"

    def listing(self, record, version=None):
        b, dl = base_url(self.name, self.default), base_url("figshare_files", "https://ndownloader.figshare.com")
        if re.search(r"figshare\.c\.|/collections/", str(record).lower()):
            raise DataError(f"{record} is a Figshare collection: name each of its articles as an own dataset")
        rid = norm_record(self.name, record)
        if not rid.isdigit():
            raise DataError(f"Figshare record {record!r} names no article number")
        m = re.search(r"\.v([0-9]+)$|/articles/.*/[0-9]{5,10}/([0-9]+)/?$", str(record).strip().lower())
        v = (m.group(1) or m.group(2)) if m else vnorm(version) if re.fullmatch(r"[vV]?[0-9]+(\.0)*", str(version or "")) else None
        d = get_json(f"{b}/v2/articles/{rid}" + (f"/versions/{v}" if v else ""), b)
        files = [{"name": flat_name(f["name"]), "path": f["name"], "size": f.get("size"), "restricted": False,
                  "url": check_url(f["download_url"], dl), "base": dl, "checksum": ("md5", f.get("computed_md5") or f.get("supplied_md5"))}
                 for f in d.get("files") or [] if not f.get("is_link_only")]
        lic, seen = (d.get("license") or {}).get("name") or "", None
        if not lic and re.fullmatch(r"10\.[0-9]{4,5}/[A-Za-z0-9._-]+", str(d.get("doi") or "")):
            # Figshare sometimes answers without a licence: then the one it registered with the DOI counts, and says so
            reg = base_url("datacite", "https://api.datacite.org")
            rights = get_json(f"{reg}/dois/{d['doi']}", reg)["data"]["attributes"].get("rightsList") or []
            ids = {r.get("rightsIdentifier") or "" for r in rights}
            if len(ids) == 1 and (lic := ids.pop()):
                seen = f"{lic} (DOI registry entry of {d['doi']}, Figshare's own answer names no licence)"
        return {"licence": lic, "licence_seen": seen or lic, "version": safe_version(d.get("version") or 1),
                "release_date": (d.get("published_date") or "")[:10], "files": files,
                "landing": d.get("url_public_html") or f"https://doi.org/{d.get('doi', '')}", "base": b}


class Osf:
    """Open Science Framework, the files a project or registration keeps in OSF storage. OSF gives a project no version:
    the day of its newest file change stands in for one."""
    name = "osf"
    default = "https://api.osf.io"
    MAX_REQUESTS = 300

    def listing(self, record, version=None):
        b, dl = base_url(self.name, self.default), base_url("osf_files", "https://osf.io")
        rid = norm_record(self.name, record)
        if not re.fullmatch(r"[a-z0-9]{5}", rid):
            raise DataError(f"OSF record {record!r} names no five-character id")
        kind = "nodes"
        try:
            d = get_json(f"{b}/v2/nodes/{rid}/?embed=license", b)["data"]
        except DataError:
            kind, d = "registrations", get_json(f"{b}/v2/registrations/{rid}/?embed=license", b)["data"]
        lic = ((((d.get("embeds") or {}).get("license") or {}).get("data") or {}).get("attributes") or {}).get("name") or ""
        files, todo, asked = [], [f"{b}/v2/{kind}/{rid}/files/osfstorage/?page[size]=100"], 0
        while todo:
            asked += 1
            if asked > self.MAX_REQUESTS:
                raise DataError(f"OSF {rid} has too many folders to list")
            page = get_json(todo.pop(), b)
            for f in page.get("data") or []:
                a = f["attributes"]
                if a["kind"] == "folder":
                    todo.append(check_url(f["relationships"]["files"]["links"]["related"]["href"], b))
                elif not a["name"].startswith("."):
                    h = (a.get("extra") or {}).get("hashes") or {}
                    files.append({"name": flat_name(a["materialized_path"]), "path": a["materialized_path"].strip("/"), "size": a.get("size"),
                                  "restricted": False, "url": check_url(f["links"]["download"], dl), "base": dl,
                                  "checksum": ("sha256", h["sha256"]) if h.get("sha256") else ("md5", h.get("md5")), "changed": a.get("date_modified") or ""})
            nxt = (page.get("links") or {}).get("next")
            if nxt:
                todo.append(check_url(nxt, b))
        day = max([f["changed"] for f in files] or [d["attributes"].get("date_modified") or ""])[:10]
        return {"licence": lic, "version": safe_version(day or "1"), "release_date": day, "files": files,
                "landing": f"https://osf.io/{rid}/", "base": b}


class Dryad:
    """Dryad lists its data openly but gives files only to a registered client. The owner's token lies in a file that
    only the runner reads. It goes to Dryad itself, never to the storage server a download is sent on to."""
    name = "dryad"
    default = "https://datadryad.org"

    def token(self):
        p = Path(os.environ.get("FACTORY_DRYAD_TOKEN_FILE") or Path.home() / ".config" / "factory" / "dryad.token")
        return p.read_text().strip() if p.is_file() else ""

    def listing(self, record, version=None):
        b = base_url(self.name, self.default)
        doi = norm_record(self.name, record)
        if not doi.startswith("10."):
            raise DataError(f"Dryad record {record!r} names no DOI")
        d = get_json(f"{b}/api/v2/datasets/{urllib.parse.quote('doi:' + doi, safe='')}", b)
        url, files = f"{b}{d['_links']['stash:version']['href']}/files?per_page=100", []
        for _ in range(50):
            page = get_json(url, b)
            for f in page["_embedded"]["stash:files"]:
                files.append({"name": flat_name(f["path"]), "path": f["path"], "size": f.get("size"), "restricted": False,
                              "url": check_url(b + f["_links"]["stash:download"]["href"], b), "auth": True,
                              "checksum": ((f.get("digestType") or "").replace("sha-", "sha"), f.get("digest"))})
            nxt = (page["_links"].get("next") or {}).get("href")
            if not nxt:
                break
            url = b + nxt
        return {"licence": d.get("license") or "", "version": safe_version(d.get("versionNumber") or 1),
                "release_date": d.get("publicationDate") or "", "files": files, "landing": f"{b}/dataset/doi:{doi}", "base": b}

    def get(self, f, dest, budget):
        tok = self.token()
        if not tok:
            raise DataError("Dryad gives files only to a registered client: the owner puts a free API token into "
                            "~/.config/factory/dryad.token. No plan edit can fix this")
        return download(f["url"], dest, base_url(self.name, self.default), budget, f.get("size"), auth=tok)


ADAPTERS = {"dataverse": Dataverse(), "zenodo": Zenodo(), "local": Local(), "openneuro": OpenNeuro(), "figshare": Figshare(),
            "osf": Osf(), "dryad": Dryad()}
LICENCE_ALIASES = {"cc0": "CC0-1.0", "cc0 1.0 universal": "CC0-1.0", "https://spdx.org/licenses/cc0-1.0.html": "CC0-1.0",
                   "cc-by attribution 4.0 international": "CC-BY-4.0", "https://spdx.org/licenses/cc-by-4.0.html": "CC-BY-4.0",
                   "cc-by attribution-noncommercial 4.0 international": "CC-BY-NC-4.0",
                   "cc-by attribution-noncommercial-sharealike 4.0 international": "CC-BY-NC-SA-4.0", "cc0 1.0": "CC0-1.0", "cc0-1.0": "CC0-1.0", "cc-zero": "CC0-1.0",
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
    if algo == "git-blob-sha1":   # OpenNeuro's small files: the git id of the content
        h = hashlib.sha1(b"blob %d\0" % Path(p).stat().st_size)
        with open(p, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        return h.hexdigest()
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


DOWNLOAD_WAITS = (5, 20, 60)   # a dropped connection or a 5xx answer: seconds before the next try


def download(url, dest, base, budget, expect_size=None, pause=2.0, *, auth=None):
    """One file. A dropped connection or a 5xx answer is tried again after DOWNLOAD_WAITS, everything else is final."""
    import http.client
    for wait in (*DOWNLOAD_WAITS, None):
        try:
            return download_once(url, dest, base, budget, expect_size, pause, auth=auth)
        except (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError):
            if wait is None:
                raise
            time.sleep(wait)


def download_once(url, dest, base, budget, expect_size=None, pause=2.0, *, auth=None):
    """One request every `pause` seconds (host rate limits). 4xx answers are DataError (no retry)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    check_url(url, base)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    if auth:   # not sent on after a redirect
        req.add_unredirected_header("Authorization", f"Bearer {auth}")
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
DOC_EXT = (".txt", ".md", ".do", ".ado", ".r", ".py", ".sas", ".sps", ".m", ".jl")   # a PDF only as checked text (owner decision 1)
LOG_MARKS = ("Number of obs", "Coef.", "Std. Err.", "Residual standard error", "log type:", "Prob > ")
NUM = re.compile(r"^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?%?$")


def id_values(root, files, cap=200_000):
    """Values of the deposit's own id-like columns (text of 3 or more characters, 90 percent unique over at least
    20 rows): a document that repeats them holds data."""
    out = set()
    paths = [Path(root) / "raw" / e["name"] for e in files if e["name"].lower().endswith(TABLE_EXT)]
    paths += [Path(root) / "raw" / rel for rel in reader_inputs(root) if "/" in rel and rel.lower().endswith(TABLE_EXT)]   # archive tables
    paths += [Path(root) / "tables" / t for t in (derived_manifest(root) or {}).get("tables", {})]   # converted tables too
    for p in paths:
        if not p.is_file():
            continue
        try:
            _, head, rows = iter_table(p)
            cols = [dict() for _ in head]   # per column: value -> count, at most 4 * cap distinct values kept
            n = 0
            for r in rows:
                n += 1
                for i, v in enumerate(r[:len(head)]):
                    v = v.strip()
                    if len(v) >= 3 and (v in cols[i] or len(cols[i]) < 4 * cap):
                        cols[i][v] = cols[i].get(v, 0) + 1
        except DataError:
            continue
        for c in cols:
            total = sum(c.values())
            if total >= 20 and len(c) >= 0.9 * total:
                out.update(list(c)[: cap - len(out)])
        if len(out) >= cap:
            break
    return out


def holds_values(path, ids=frozenset()):
    """The whole file read: binary content, a Stata input block, 5 or more lines with 3 or more tokens that are
    mostly numbers, one line with more than 50 numbers, the marks of a statistics output log, or 5 or more values
    of the deposit's id columns. Such a file stays in the store."""
    return holds_values_bytes(Path(path).read_bytes(), ids)


def holds_values_bytes(raw, ids=frozenset()):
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


DECIMAL = re.compile(r"^[-+(]*(\d*[.,]\d+%?|\d+%)[)\],;:]*$")
PDF_DENSE = 0.05   # a page with more than 5 percent decimal or percent tokens prints sample statistics [assump.]


def page_withheld(text, ids):
    """A PDF page that may not reach an agent: the value check of holds_values, or numeric density (codebooks print
    whole-sample means, the confirmation part included)."""
    toks = text.split()
    if toks and sum(1 for t in toks if DECIMAL.match(t)) > PDF_DENSE * len(toks):
        return True
    return holds_values_bytes(text.encode("utf-8"), ids)


def pdf_texts(root, ids):
    """[(text name, text, pages, withheld, source pdf)] of the stored page texts, a failed page replaced by a marker,
    and [(pdf, code)] of the PDFs that gave no text. A PDF inside an archive shows by its masked name only (D-042)."""
    out, codes = [], []
    tdir = Path(root) / "text"
    shown = pdf_names(root)
    for f in sorted(tdir.glob("*.pages.json")) if tdir.is_dir() else []:
        t = json.loads(f.read_text())
        if t.get("name") not in shown:   # a member text of no current input: never a raw name in a worktree
            continue
        t["name"] = shown[t["name"]]
        if t.get("code"):
            codes.append((t["name"], t["code"]))
            continue
        pages, held = [], 0
        for i, page in enumerate(t["pages"], 1):
            if page_withheld(page, ids):
                held += 1
                pages.append(f"[page {i} withheld: numbers or ids]\n")
            else:
                pages.append(page)
        out.append((f"{t['name']}.txt", "\f".join(pages), len(t["pages"]), held, t["name"]))
    return out, codes


def doc_type_allowed(name):
    n = name.lower()
    if n.endswith(DOC_EXT):
        return True
    return n.startswith("readme") and "." not in n   # a bare README; README_data.json or readme.xlsx is not a document


def doc_files(root, files, ids=None):
    """Files that may go into a worktree: a README or an allowed document type, not a listed table, not inside
    an archive, under 2 MB (a PDF under 5 MB), and no table found by the sniff."""
    out = []
    for e in files:
        n = e["name"]
        p = Path(root) / "raw" / n
        if not doc_type_allowed(n):
            continue
        if n.lower().endswith(TABLE_EXT) or n.lower().endswith(ARCHIVE_EXT) or e.get("extracted") or not p.is_file():
            continue
        if p.stat().st_size >= 2_000_000:
            continue
        if ids is None:
            ids = id_values(root, files)
        if looks_like_table(p) or holds_values(p, ids):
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


def iter_table(path):
    """(delimiter, header row, iterator of the other rows) of a tab, tsv or csv file, read as a stream with the
    decoding rules of read_table. The caller exhausts or drops the iterator, a bad line raises DataError there."""
    delim = "," if str(path).lower().endswith(".csv") else "\t"
    name = Path(path).name
    try:
        f = open(path, newline="", encoding="utf-8-sig", errors="strict")
        rd = csv.reader(f, delimiter=delim)
        header = next(rd, None)
    except (UnicodeDecodeError, csv.Error, OSError) as e:
        raise DataError(f"table {name} cannot be read: {e}")
    if header is None:
        f.close()
        raise DataError(f"table {name} is empty")

    def rows():
        try:
            yield from rd
        except (UnicodeDecodeError, csv.Error) as e:
            raise DataError(f"table {name} cannot be read: {e}")
        finally:
            f.close()
    return delim, header, rows()


def columns_of(path):
    """Column names and a coarse type per column, without any value. Read as a stream."""
    _, head, rows = iter_table(path)
    header = [h.strip().strip('"') for h in head]
    first, n = [], 0
    for r in rows:
        if n < 200:
            first.append(r)
        n += 1
    types = []
    for i in range(len(header)):
        vals = [r[i] for r in first if len(r) > i and r[i].strip()]
        kind = "empty"
        if vals:
            try:
                [float(v) for v in vals]
                kind = "number"
            except ValueError:
                kind = "text"
        types.append(kind)
    return {"columns": header, "types": types, "rows": n}


# ---------------- readers in the sandbox (DATA-READERS-PLAN) ----------------

READERS = analysis.HELPER_DIR / "readers.py"
READER_FORMATS = (".json", ".jsonl", ".ndjson", ".log", ".mat", ".pdf")
SURVEY_TIMEOUT = 30 * 60
READER_MEM_MB = 8192


def reader_lock():
    """The pinned analysis lock (the same file as the research pack's ANALYSIS_LOCK): readers use its scipy."""
    return Path(os.environ.get("FACTORY_ANALYSIS_LOCK") or Path(__file__).resolve().parents[1] / "packs" / "research" / "envs" / "analysis" / "requirements.lock")


def raw_files(root):
    """Relative paths of every file under raw/, sorted (archive members as <archive>.d/<member>)."""
    raw = Path(root) / "raw"
    return sorted(str(p.relative_to(raw)) for p in raw.rglob("*") if p.is_file())


def reader_inputs(root):
    """The raw files a reader opens: a reader format, plain or .gz, and not a macOS resource file."""
    out = []
    for rel in raw_files(root):
        n = rel.lower()[:-3] if rel.lower().endswith(".gz") else rel.lower()
        parts = rel.split("/")
        if (n.endswith(READER_FORMATS) or (len(parts) > 1 and n.endswith(TABLE_EXT))) and "__MACOSX" not in parts \
                and not parts[-1].startswith("._"):
            out.append(rel)
    return out


def key_lock(key):
    """An exclusive lock per store key (fcntl, a file under data/locks): survey, convert and split of one key run one
    at a time, also across parallel projects and runner processes."""
    @contextlib.contextmanager
    def held():
        p = DATA_ROOT / "locks" / f"{key}.lock"
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)
    return held()


def run_reader(job, root, out_dir, timeout, where, run_caps=None, out_caps=None):
    """One reader run in the sandbox on root/raw (read-only at /data/raw). Returns (report, env). A failure is a
    ReaderError with a code only: the sandbox stderr goes to this process's stderr, the run log. run_caps go to
    analysis.run, out_caps to check_out_tree."""
    import sys
    try:
        env = analysis.ensure_env(reader_lock())
    except (analysis.AnalysisError, OSError, subprocess.SubprocessError) as e:
        print(f"[reader {job['mode']} {where}] environment: {type(e).__name__}", file=sys.stderr)
        raise ReaderError("reader_error", where=where)
    out_dir = Path(out_dir)
    cfg = out_dir.with_name(out_dir.name + ".job.json")
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps(job))
    try:
        rep = analysis.run(READERS, {"raw": Path(root) / "raw"}, out_dir, env, timeout=timeout, mem_mb=READER_MEM_MB,
                           extra={"/job/reader.json": cfg}, **(run_caps or {}))
    finally:
        cfg.unlink(missing_ok=True)
    if rep["stderr"].strip():
        print(f"[reader {job['mode']} {where}] {rep['stderr'][-4000:]}", file=sys.stderr)   # run log only
    err = out_dir / "error.json"
    if rep.get("timed_out"):
        raise ReaderError("timeout", where=where)
    if err.is_file():
        try:
            e = json.loads(err.read_text())
        except ValueError:
            e = {}
        raise ReaderError(e.get("code"), e.get("share"), where=where)
    if rep["returncode"] != 0:
        raise ReaderError("reader_error", where=where)
    try:
        analysis.check_out_tree(out_dir, **(out_caps or {}))
    except analysis.AnalysisError:
        raise ReaderError("cap_bytes", where=where)
    return rep, env


def top_pdfs(root):
    """Top-level deposit PDFs."""
    return [f for f in raw_files(root) if "/" not in f and f.lower().endswith(".pdf")]


def archive_pdfs(root):
    """PDFs inside a fetched archive (<archive>.d/<member>, D-042), without macOS resource files."""
    raw = Path(root) / "raw"
    return [f for f in reader_inputs(root) if "/" in f and f.lower().endswith(".pdf") and f.split("/")[0].endswith(".d")
            and (raw / f.split("/")[0][:-2]).is_file()]


def pdf_inputs(root):
    return top_pdfs(root) + archive_pdfs(root)


def text_file(root, rel):
    """The store file of one PDF's page texts. A member's file is named by a hash of its path: one flat folder, and
    no member name in the store's text names either."""
    name = rel if "/" not in rel else "member-" + hashlib.sha256(rel.encode()).hexdigest()[:24]
    return Path(root) / "text" / f"{name}.pages.json"


def pdf_names(root):
    """{pdf: the name its text shows in a worktree}. A top-level PDF keeps its name. A member gets the masked pattern
    of the member-name rule (mask_names over every archive member, as in the shape file), and a pattern that two
    members share gets a number: sub-<n>.pdf, sub-<n>~2.pdf."""
    from .sandbox_lib.readers import mask_names
    out = {f: f for f in top_pdfs(root)}
    members = archive_pdfs(root)
    masked = mask_names([f for f in raw_files(root) if "/" in f and f.split("/")[0].endswith(".d")])
    seen = {}
    for f in members:
        m = masked[f]
        seen[m] = seen.get(m, 0) + 1
        out[f] = m if seen[m] == 1 else f"{m[:-4]}~{seen[m]}{m[-4:]}"
    return out


def texts_missing(root):
    """True when a PDF has no stored page texts: a survey from before PDFs inside archives (D-042) or before the text step."""
    return any(not text_file(root, f).is_file() for f in pdf_inputs(root))


def keys_ok(v):
    """The key rule on every object key of a JSON value."""
    from .sandbox_lib.readers import key_ok
    if isinstance(v, dict):
        return all(key_ok(k) and keys_ok(x) for k, x in v.items())
    return all(keys_ok(x) for x in v) if isinstance(v, list) else True


def checked_line_shapes(view):
    """The line shapes of one log group as the shape file may hold them (D-041). A shape is dropped when it fails
    shape_ok or the value check alone, or reads as a numeric row (holds_values counts five such lines, so the shape is
    checked five times over). `withheld_shapes` counts these: `other_lines` is the survey's share and does not count
    their lines. The whole view then passes the value check and the key rule, else it is withheld."""
    from .sandbox_lib.readers import bucket, shape_ok
    if not isinstance(view, dict):
        return "withheld: the line shapes hold values"
    given = view.get("shapes") or []
    shapes = [s for s in given if isinstance(s, dict) and isinstance(s.get("shape"), str)
              and shape_ok(s["shape"]) and not holds_values_bytes(((s["shape"] + "\n") * 5).encode("utf-8"))]
    view = dict(view, shapes=shapes, **({"withheld_shapes": bucket(len(given) - len(shapes))} if len(shapes) < len(given) else {}))
    if not keys_ok(view) or holds_values_bytes(json.dumps(view, indent=1, sort_keys=True).encode("utf-8")):
        return "withheld: the line shapes hold values"
    return view


def survey(root, dest, where, text_dest=None):
    """The value-free shape of every non-table file of a dataset into dest/schema.json (dest is a new folder), and
    the page texts of each PDF, top-level or inside an archive, into text_dest (text_file; the store only:
    write_worktree_files checks every page before a text reaches a worktree). A deposit with tables only gets an empty shape file without a
    sandbox run. Returns the reader's sha256 or None."""
    from .sandbox_lib.readers import bucket, key_ok, mask_names
    dest = Path(dest)
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    inputs = reader_inputs(root)
    files = [f for f in inputs if not f.lower().endswith(TABLE_EXT)]
    tables = [f for f in inputs if f.lower().endswith(TABLE_EXT)]
    groups = {}
    names = mask_names(tables)
    for rel in tables:   # a table inside an archive: its header on the host, under the key rule (a wide header holds ids)
        g = groups.setdefault(names[rel], {"n": 0, "columns": set(), "other": set()})
        g["n"] += 1
        try:
            for h in iter_table(Path(root) / "raw" / rel)[1]:
                h = h.strip().strip('"')
                (g["columns"] if key_ok(h) else g["other"]).add(h)
        except DataError:
            pass
    shape = {"files": [], "skipped_files": "under 10"}
    sha = None
    if text_dest is not None:
        shutil.rmtree(text_dest, ignore_errors=True)
        Path(text_dest).mkdir(parents=True)
    if files:
        out = dest.with_name(dest.name + ".out")
        pdfs = pdf_inputs(root) if text_dest is not None else []
        try:
            run_reader({"mode": "survey", "files": files, "pdfs": pdfs}, root, out, SURVEY_TIMEOUT, where)
            try:
                shape = json.loads((out / "survey.json").read_text())
                texts = [(name, json.loads((out / "pdf" / f"{i}.json").read_text())) for i, name in enumerate(shape.get("pdfs") or [])]
            except (OSError, ValueError, TypeError, AttributeError):
                raise ReaderError("reader_error", where=where)
            for e in shape.get("files") or []:
                if isinstance(e, dict) and "line_shapes" in e:
                    e["line_shapes"] = checked_line_shapes(e["line_shapes"])
            for name, t in texts:
                if t.get("name") == name and name in pdfs:
                    (Path(text_dest) / text_file(root, name).name).write_text(json.dumps(
                        {"name": name, "pdftotext": shape.get("pdftotext"), **({"code": t["code"]} if t.get("code") else {"pages": t["pages"]})}))
            shape["pdfs"] = [n for n in shape.get("pdfs") or [] if "/" not in n]   # a member name never reaches the shape file
        finally:
            shutil.rmtree(out, ignore_errors=True)
        sha = sha256(READERS)
    shape["files"] += [{"pattern": n, "format": "table", "files": bucket(g["n"]), "columns": sorted(g["columns"]),
                        **({"map": bucket(len(g["other"]))} if g["other"] else {})} for n, g in sorted(groups.items())]
    (dest / "schema.json").write_text(json.dumps(shape, indent=1, sort_keys=True))
    return sha


def shapes_missing(root):
    """True when the shape file has a log group without line shapes: a survey from before D-041."""
    try:
        files = json.loads((Path(root) / "schema" / "schema.json").read_text()).get("files") or []
    except (OSError, ValueError, AttributeError):
        return False
    return any(isinstance(e, dict) and e.get("format") == "log" and "line_shapes" not in e for e in files)


def ensure_survey(root, where):
    """The reuse path: a dataset fetched before this reader gets its shape file now, a shape file from before
    the line shapes (D-041) is replaced, and so is a text folder without the PDFs inside archives (D-042). The store
    opens for the renames (as in `split`), catalogue.json stays unchanged. Returns the reader's sha256 if a survey ran."""
    root = Path(root)
    done = lambda: (root / "schema").exists() and not texts_missing(root) and not shapes_missing(root)
    if done():
        return None
    with key_lock(root.name):
        if done():   # a parallel reuse surveyed it while this one waited
            return None
        work, text = root.with_name(root.name + ".schema"), root.with_name(root.name + ".text")
        old, old_text = root.with_name(root.name + ".schema-old"), root.with_name(root.name + ".text-old")
        try:
            sha = survey(root, work, where, text)
            os.chmod(root, 0o755)
            try:
                if shapes_missing(root):
                    (root / "schema").chmod(0o755)
                    (root / "schema").rename(old)
                if (root / "text").exists() and texts_missing(root):
                    (root / "text").chmod(0o755)
                    (root / "text").rename(old_text)
                for src, dst in ((work, root / "schema"), (text, root / "text")):
                    if not dst.exists():
                        src.rename(dst)
            finally:
                make_read_only(root)
        finally:
            for d in (work, text, work.with_name(work.name + ".out"), old, old_text):
                if d.exists():
                    for q in [d, *d.rglob("*")]:
                        q.chmod(0o755 if q.is_dir() else 0o644)
                shutil.rmtree(d, ignore_errors=True)
    return sha


READER_MODES = ("records",)   # the unit manifest's extension point: a later "file" mode maps units to whole files or folders
READER_SPEC_FORMATS = {"json": ("json",), "jsonl": ("jsonl", "log"), "mat": ("mat",), "table": ("table",), "regex": ("log",)}
SPEC_ATTEMPTS = 2   # reader specs per dataset and project (owner decision 6): a third is refused, a change is the owner's


def spec_sha(reader, unit):
    """One reader spec with its unit column: the store key keeps the first one that converted."""
    return hashlib.sha256(json.dumps({"reader": reader, "unit": unit}, sort_keys=True).encode()).hexdigest()


def dotted(path):
    """A survey path as a spec names it: list elements are opened implicitly, so "[]" drops out."""
    return ".".join(s for s in path if s != "[]")


SEPARATOR_MAX = 3   # a literal run in a spec regex: at most this many characters, none a letter or a digit


def regex_literal_problems(pattern, what):
    """Why a spec regex may carry a value: a literal digit or letter (quoted text included), or a literal run longer
    than a separator. Character classes, categories (\\w, \\S) and ranges of ten or more characters carry none.
    The texts name the rule only, never the pattern."""
    try:
        from re import _constants as sc, _parser as sp
    except ImportError:   # Python before 3.11
        import sre_constants as sc
        import sre_parse as sp
    ASSERT, ASSERT_NOT, BRANCH, GROUPREF_EXISTS, IN, LITERAL, MAX_REPEAT, MIN_REPEAT, NOT_LITERAL, RANGE, SUBPATTERN = (
        sc.ASSERT, sc.ASSERT_NOT, sc.BRANCH, sc.GROUPREF_EXISTS, sc.IN, sc.LITERAL, sc.MAX_REPEAT, sc.MIN_REPEAT, sc.NOT_LITERAL,
        sc.RANGE, sc.SUBPATTERN)
    ATOMIC_GROUP, POSSESSIVE_REPEAT = getattr(sc, "ATOMIC_GROUP", None), getattr(sc, "POSSESSIVE_REPEAT", None)
    found = set()

    def char(c):
        if chr(c).isalnum():
            found.add(f"{what} has a literal letter or digit: use a class such as \\w, \\d or \\S")

    def walk(items):
        run = 0
        for op, av in items:
            if op in (LITERAL, NOT_LITERAL):
                char(av)
                run += 1
                if run > SEPARATOR_MAX:
                    found.add(f"{what} has a literal run longer than a separator ({SEPARATOR_MAX} characters)")
                continue
            run = 0
            if op == IN:
                for iop, iav in av:
                    if iop in (LITERAL, NOT_LITERAL):
                        char(iav)
                    elif iop == RANGE and iav[1] - iav[0] < 9:
                        found.add(f"{what} has a character range of fewer than ten characters")
            elif op == SUBPATTERN:
                walk(av[-1])
            elif op in (MAX_REPEAT, MIN_REPEAT, POSSESSIVE_REPEAT):
                walk(av[2])
            elif op == BRANCH:
                for b in av[1]:
                    walk(b)
            elif op in (ASSERT, ASSERT_NOT):
                walk(av[1])
            elif op == ATOMIC_GROUP:
                walk(av)
            elif op == GROUPREF_EXISTS:
                walk(av[1])
                if av[2]:
                    walk(av[2])

    try:
        walk(sp.parse(pattern))
    except Exception:
        return [f"{what} is not a regular expression"]
    return sorted(found)


def named_groups(pattern, what):
    """(group names, problems): named groups only, at least one, each name under the key rule."""
    from .sandbox_lib.readers import key_ok
    try:
        c = re.compile(pattern)
    except (re.error, TypeError):
        return [], [f"{what} is not a regular expression"]
    names = sorted(c.groupindex)
    p = [] if names and c.groups == len(names) else [f"{what} may use named groups only, at least one"]
    p += [f"{what} has a group name that is not a key name"] if not all(key_ok(n) for n in names) else []
    return names, p + regex_literal_problems(pattern, what)


def spec_problems(key, reader, unit):
    """The data_units check of one reader spec against the dataset's survey: a known format, a file glob, record,
    child and field paths the survey shows, and a unit that is a survey path or a named group of `file_regex`
    (a capture from `_file`). The texts name the agent's own paths only, never a value."""
    from .sandbox_lib.readers import key_ok
    p = []
    if reader.get("mode", "records") not in READER_MODES:
        return [f"reader mode {reader.get('mode')!r} is not built yet (version 1: {list(READER_MODES)})"]
    fmt = reader.get("format")
    if fmt not in READER_SPEC_FORMATS:
        return [f"reader format {fmt!r} is not one of {sorted(READER_SPEC_FORMATS)}"]
    if not str(reader.get("files") or "").strip():
        p.append("the reader names no file glob in `files`")
    names = []
    if reader.get("file_regex"):
        names, q = named_groups(reader["file_regex"], "`file_regex`")
        p += q
    if reader.get("value_regex") or reader.get("value_field"):   # the unit is a part of one field, such as a file name column
        more, q = named_groups(reader.get("value_regex") or "", "`value_regex`")
        names, p = names + more, p + q
        if not reader.get("value_field"):
            p.append("`value_regex` needs `value_field`, the field it reads")
    groups_ = None
    if fmt == "regex":   # log lines: the pattern's groups are the record keys
        if not str(reader.get("line_regex") or ""):
            return p + ["format regex needs `line_regex`, a pattern with named groups for one log line"]
        groups_, q = named_groups(reader["line_regex"], "`line_regex`")
        p += q
        if reader.get("records") or reader.get("children"):
            p.append("format regex reads one record per line: `records` is \"\" and `children` is empty")
    elif reader.get("line_regex"):
        p.append("`line_regex` is for format regex only")
    paths = list(reader.get("children") or []) + list(reader.get("fields") or []) + ([reader["value_field"]] if reader.get("value_field") else [])
    for path in [reader.get("records") or ""] + paths:
        if path and not all(key_ok(x) for x in str(path).split(".")):
            p.append(f"path {path!r} is not dotted key names")
    try:
        schema = json.loads((store_dir(key) / "schema" / "schema.json").read_text())
    except (OSError, ValueError):
        return p + [f"dataset {key} has no survey yet: fetch it again (the reuse path surveys it)"]
    groups = [f for f in schema.get("files", []) if f.get("format") in READER_SPEC_FORMATS[fmt]]
    if reader.get("own_tables") and (fmt != "table" or not (reader.get("file_regex") or reader.get("value_regex"))):
        p.append("`own_tables` goes with format table and a `file_regex` or a `value_regex` for the person")
    elif reader.get("own_tables"):   # the deposit's own tables: their columns stand in the catalogue
        try:
            if not p and not own_tables_matched(store_dir(key), reader):
                p.append("`files` matches no table of the deposit")
        except DataError as e:
            p.append(str(e))
        groups = []
        cat = store_dir(key) / "catalogue.json"
        groups += [{"columns": (t or {}).get("columns") or []} for t in ((json.loads(cat.read_text()).get("tables") or {}) if cat.is_file() else {}).values()]
    known = {dotted(r["path"]) for f in groups for r in f.get("paths", [])} | {c for f in groups for c in f.get("columns", [])}
    if groups_ is not None:
        known = set(groups_)
    base = "" if fmt in ("table", "regex") else (reader.get("records") or "")
    under = lambda x: f"{base}.{x}" if base else x
    if not groups:
        p.append(f"the survey shows no {fmt} file in this dataset")
    elif base and base not in known:
        p.append(f"records path {base!r} is not in the survey")
    for path in paths:
        if under(path) not in known:
            p.append(f"path {path!r} under the records is not in the survey")
    if unit not in names and under(unit) not in known:
        p.append(f"unit {unit!r} is neither a survey path under the records nor a named group of `file_regex`")
    m = store_dir(key) / "tables" / "manifest.json"
    if m.is_file() and json.loads(m.read_text()).get("spec_sha256") != spec_sha(reader, unit):
        p.append(other_spec_text(key, json.loads(m.read_text())))
    return p


# ---------------- convert (runner, at the start of split) ----------------

CONVERT_TIMEOUT = 2 * 3600
CONVERT_CAPS = {"rows": 50_000_000, "bytes": 4 << 30}           # per table, per dataset (D-033)
CONVERT_RUN = {"fsize": 4 << 30, "tmp_bytes": 2 << 30}
CONVERT_OUT = {"max_files": 10_000, "max_bytes": 4 << 30}


def derived_manifest(root):
    m = Path(root) / "tables" / "manifest.json"
    return json.loads(m.read_text()) if m.is_file() else None


def tool_version(cmd):
    import subprocess
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return ((p.stdout or "") + (p.stderr or "")).strip().splitlines()[0] if (p.stdout or p.stderr) else None


def convert(key, reader, unit, where):
    """TSV tables of one reader spec in the sandbox, moved into store/<key>/tables with a manifest (input, reader,
    spec and output hashes, versions) and the unit index. One spec per store key: the same spec reuses the tables,
    another one is refused. Returns the manifest with its own sha256."""
    from . import runner
    root = store_dir(key)
    sha = spec_sha(reader, unit)
    m = root / "tables" / "manifest.json"
    with key_lock(key):   # a parallel project on the same key waits, then reuses the tables (or is refused)
        if m.is_file():
            man = json.loads(m.read_text())
            if man.get("spec_sha256") != sha:
                raise DataError(other_spec_text(key, man))
            return dict(man, manifest_sha256=sha256(m), reused=True)
        files = reader_inputs(root)
        if reader.get("own_tables"):
            files = own_tables_matched(root, reader)
        est = min(CONVERT_CAPS["bytes"], sum((root / "raw" / f).stat().st_size * (8 if f.lower().endswith(".gz") else 1) for f in files))
        if shutil.disk_usage(DATA_ROOT).free - 3 * est < runner.disk_floor():   # derived tables plus both split parts
            raise ReaderError("disk_low", where=where)
        if reader.get("format") == "regex":
            regex_trial(key, root, files, reader, unit, where)
        out = root.with_name(root.name + ".convert")
        try:
            job = {"mode": "convert", "files": files, "spec": reader, "unit": unit, "caps": CONVERT_CAPS}
            _, env = run_reader(job, root, out, CONVERT_TIMEOUT, where, CONVERT_RUN, CONVERT_OUT)
            res = checked_result(out, files, where)
            tables = {t: {"sha256": sha256(out / t), "rows": info["rows"], "columns": info["columns"]} for t, info in sorted(res["tables"].items())}
            man = {"key": key, "spec": reader, "unit_column": unit, "spec_sha256": sha, "reader_sha256": sha256(READERS),
                   "lock_sha": env["lock_sha"], "python": env["python"], "bwrap": env["bwrap"],
                   "pdftotext": tool_version(["pdftotext", "-v"]),
                   "inputs": {rel: sha256(root / "raw" / rel) for rel in res["inputs"]}, "tables": tables,
                   "unit_index": {"file": "unit_index.tsv", "sha256": sha256(out / "unit_index.tsv")},
                   "match_share": res["share"], "counts": res["counts"],
                   "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            (out / "manifest.json").write_text(json.dumps(man, indent=2, sort_keys=True))
            os.chmod(root, 0o755)
            try:
                out.rename(root / "tables")
            finally:
                make_read_only(root)
        finally:
            shutil.rmtree(out, ignore_errors=True)
    return dict(man, manifest_sha256=sha256(m))


def own_tables_matched(root, reader):
    """The deposit's own tables a spec with `own_tables` joins (never archive members). Each must give the person: by
    file_regex in its name or by value_field in its header. A table without one is refused, never dropped silently."""
    out = [f for f in raw_files(root) if "/" not in f and f.lower().endswith(TABLE_EXT) and fnmatch.fnmatchcase(f, reader["files"])]
    hits = regex_values(reader["file_regex"], out) if reader.get("file_regex") else {}
    for f in out:
        if reader.get("value_field"):
            ok = reader["value_field"] in [h.strip().strip('"') for h in iter_table(Path(root) / "raw" / f)[1]]
        else:
            ok = bool(hits.get(f))
        if not ok:
            raise DataError("a table that `files` matches does not name its person: write a narrower glob for `files`")
    return out


REGEX_HOST_S = 10
REGEX_JOB = ("import json,re,sys\nj=json.load(sys.stdin)\nr=re.compile(j['p'])\n"
             "print(json.dumps({n:[m.groupdict() for m in r.finditer(n)] for n in j['n']}))")


def regex_values(pattern, names):
    """{name: [groups of each match]} of an agent's pattern, in a process of its own with a time limit."""
    import subprocess
    import sys
    try:
        p = subprocess.run([sys.executable, "-I", "-c", REGEX_JOB], input=json.dumps({"p": pattern, "n": list(names)}), capture_output=True,
                           text=True, timeout=REGEX_HOST_S)
        return json.loads(p.stdout)
    except subprocess.TimeoutExpired:
        raise DataError(f"the pattern for file names needs more than {REGEX_HOST_S} s: write a simpler one")
    except ValueError:
        raise DataError("the pattern for file names failed")


READER_COUNTS = ("bad_utf8_lines", "duplicate_keys", "not_json_lines", "no_unit", "unmatched_lines", "long_lines")


def checked_result(out, files, where):
    """/out/reader.json of a convert, checked on the host before anything of it enters the manifest or a public
    record: inputs among the reader's inputs, a known share bucket, known count keys with integer counts, safe table
    names that exist, columns of dotted key names, and no other file in /out. Else reader_error."""
    from .sandbox_lib.readers import key_ok
    try:
        res = json.loads((out / "reader.json").read_text())
        (out / "reader.json").unlink()
        ok = (isinstance(res.get("inputs"), list) and set(res["inputs"]) <= set(files) and all(isinstance(x, str) for x in res["inputs"])
              and res.get("share") in ReaderError.SHARES and isinstance(res.get("counts"), dict)
              and all(k in READER_COUNTS and type(v) is int and v >= 0 for k, v in res["counts"].items())
              and isinstance(res.get("tables"), dict))
        for t, info in (res.get("tables") or {}).items() if ok else ():
            ok = ok and SAFE_NAME.fullmatch(t) is not None and t.endswith(".tsv") and not t.startswith(".") and (out / t).is_file() \
                and type(info.get("rows")) is int and isinstance(info.get("columns"), list) \
                and all(isinstance(c, str) and all(key_ok(x) for x in c.split(".")) for c in info["columns"])
    except (OSError, ValueError, AttributeError, TypeError):
        ok = False
    if not ok or {p.name for p in out.iterdir()} - set(res["tables"]) - {"unit_index.tsv"} or not (out / "unit_index.tsv").is_file():
        raise ReaderError("reader_error", where=where)
    return res


REGEX_TRIAL_LINES, REGEX_TRIAL_S = 10_000, 10


def regex_trial(key, root, files, reader, unit, where):
    """The pattern on the first 10,000 lines in the sandbox with a 10 s wall timeout, before the 2 h convert. A pattern
    that backtracks fails here with regex_trial_timeout."""
    out = root.with_name(root.name + ".trial")
    try:
        run_reader({"mode": "trial", "files": files, "spec": reader, "unit": unit, "lines": REGEX_TRIAL_LINES}, root, out, REGEX_TRIAL_S, where)
    except ReaderError as e:
        if e.code == "timeout":
            raise ReaderError("regex_trial_timeout", where=where)
        raise
    finally:
        shutil.rmtree(out, ignore_errors=True)


def other_spec_text(key, man):
    """The refusal of a second spec on a key. It names the kept spec, which passed the same data_units check (agent
    text over survey paths, no value), so the next project can reuse it and its tables."""
    return (f"store key {key} was converted with another reader spec: one spec per key, a change needs an owner decision. "
            f"To reuse its tables, name this reader and unit column: {json.dumps({'reader': man.get('spec'), 'unit_column': man.get('unit_column')}, sort_keys=True)}")


# ---------------- step 1: fetch ----------------

def store_dir(key):
    return DATA_ROOT / "store" / key


def chosen(wanted, by_name):
    """The host's file names for the names of a plan: a listed name, a host path, or a pattern with * or ?. A plan may
    name a file with the deposit's folder path where the host lists the bare name, which must then be unique."""
    paths, out = {f.get("path", n): n for n, f in by_name.items()}, []
    for w in wanted:
        p = w.replace("\\", "/").strip("/")
        if w in by_name:
            hit = [w]
        elif p in paths:
            hit = [paths[p]]
        elif "*" in w or "?" in w:
            hit = [n for q, n in paths.items() if fnmatch.fnmatchcase(q, p) or fnmatch.fnmatchcase(n, p)] or [w]
        else:
            hit = [p.rsplit("/", 1)[-1]]
        out += [n for n in hit if n not in out]
    return out


def size_policy(policy, host, record, version):
    """The policy for one record: the owner's size exception if it names exactly this record, else the policy as it is."""
    key = store_key(host, record, version)
    for k, e in (policy.get("size_exceptions") or {}).items():
        if key.rsplit("-v", 1)[0] == k:
            return {**policy, "size_cap": e["size_cap"]}, e
    return policy, {}


def fetch(spec, policy, wt):
    """Fetch one dataset of a data plan into the read-only store. spec: {id, host, record, version, licence, files?}.
    Returns the public record (no values, no seed)."""
    host = spec["host"]
    if host not in policy["hosts"] or host not in ADAPTERS:
        raise DataError(f"host {host!r} is not on the allow list {sorted(policy['hosts'])}")
    if getattr(ADAPTERS[host], "must_name_files", False) and not spec.get("files"):
        raise DataError(f"a plan for {host} must name its files: patterns like sub-001/*_events.tsv are allowed, all files are not")
    meta = ADAPTERS[host].listing(spec["record"], policy) if host == "local" else \
        ADAPTERS[host].listing(spec["record"], spec.get("version")) if host in RECORD_ID else ADAPTERS[host].listing(spec["record"])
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
    wanted = chosen(wanted, by_name)
    missing = [n for n in wanted if n not in by_name]
    if missing:
        raise DataError(f"files not in the host listing: {missing[:5]}. The host lists: {sorted(by_name)[:60]}")
    if any(by_name[n]["restricted"] for n in wanted):
        raise DataError("restricted files need access rights: not fetched")
    key = store_key(host, spec["record"], meta["version"])
    policy, exc = size_policy(policy, host, spec["record"], meta["version"])
    sizes = {n: (by_name[n].get("size") or 0) + ((by_name[n].get("original") or {}).get("size") or 0) for n in wanted}
    if sum(sizes.values()) > policy["size_cap"]:
        raise DataError(f"dataset size {sum(sizes.values())} bytes is over the cap {policy['size_cap']}: "
                        + ", ".join(f"{n} {s}" for n, s in sorted(sizes.items(), key=lambda x: -x[1])[:10]))
    if getattr(ADAPTERS[host], "must_name_files", False):   # a part of a huge dataset: another choice of files is another store entry
        key += "-" + hashlib.sha256("\n".join(sorted(wanted)).encode()).hexdigest()[:10]
    root = store_dir(key)
    if (root / "catalogue.json").exists():   # fetched before: same files and, later, the same split for every project
        rec = json.loads((root / "catalogue.json").read_text())
        rec.update(reused=True, id=spec["id"], **plan_notes(spec))
        try:
            surveyed = ensure_survey(root, key)   # a key fetched before the readers gets its shape file now
        except (ReaderError, OSError) as e:   # never a new failure on reuse: the deposit stays usable, the code is recorded
            surveyed, rec["survey"] = None, {"code": e.code if isinstance(e, ReaderError) else "reader_error"}
        if surveyed:
            rec["survey"] = {"reader_sha256": surveyed}
        man = derived_manifest(root)
        if man:   # converted before: the kept spec, so this project can reuse it and its tables (one spec per key)
            rec["reader"] = {"spec": man["spec"], "unit_column": man["unit_column"], "spec_sha256": man["spec_sha256"]}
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
            p = ADAPTERS[host].get(f, tmp / "raw" / n, budget) if hasattr(ADAPTERS[host], "get") else \
                download(f["url"], tmp / "raw" / n, f.get("base", base), budget, f.get("size"))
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
            if exc.get("drop_archive"):
                if not (algo and val):
                    raise DataError(f"{n}: the archive can only be removed after unpacking when the host gives a checksum")
                p.unlink()   # sha256 and the host's checksum are verified above, zipfile and tarfile checked each member
                entry["archive_note"] = "archive removed after its checksum and unpacking were verified (size exception of the owner)"
        files.append(entry)
    tables = {}
    for e in files:
        if e["name"].lower().endswith(TABLE_EXT):
            tables[e["name"]] = columns_of(tmp / "raw" / e["name"])
    surveyed = survey(tmp, tmp / "schema", key, tmp / "text")   # the shape of every non-table file, without values
    rec = {"id": spec["id"], "key": key, "host": host, "record": spec["record"], "version": meta["version"], "licence": lic,
           "licence_as_seen": meta.get("licence_seen") or meta["licence"], "release_date": meta["release_date"], "landing": meta["landing"],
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
    if surveyed:
        rec["survey"] = {"reader_sha256": surveyed}
    tmp.rename(root)
    make_read_only(root)
    write_worktree_files(rec, root, wt)
    return rec


# ---------------- documents from owner-listed URLs (Lab A, D-036 item 4) ----------------

DOC_URL_USE = "agent reading only, never training, eval or export"


def check_doc_url(url):
    """An owner-listed document URL: https only, a plain host name or address. Returns the host."""
    u = urllib.parse.urlsplit(str(url))
    if u.scheme != "https" or not u.hostname or u.username or u.password:
        raise DataError("a document URL must be https://host/path, without user or password")
    return u.hostname


def doc_url_key(url):
    return "url-" + hashlib.sha256(str(url).encode()).hexdigest()[:16]


def fetch_doc_url(entry, allowed, wt, budget_cap=64 * 1024 * 1024):
    """Fetch one PDF from the owner's URL list into the store and its checked text into the worktree. entry: {id,
    url, licence}. allowed: the URLs the owner listed for this lab (from the ledger, never from an agent). The host must
    resolve to global addresses before the first request, redirects only to global addresses, and the file must
    start with %PDF. The register row names URL, sha256, the licence as the owner saw it and the use."""
    url = entry["url"]
    if url not in allowed:
        raise DataError("this URL is not on the owner's document list: only the owner adds URLs (factory doc-url)")
    host = check_doc_url(url)
    if not host_is_global(host):
        raise DataError(f"document host {host} is not a global address: refused before any request")
    key = doc_url_key(url)
    root = store_dir(key)
    if not (root / "catalogue.json").exists():
        tmp = root.with_name(root.name + ".fetching")
        shutil.rmtree(tmp, ignore_errors=True)
        name = safe_name(re.sub(r"[^A-Za-z0-9._-]+", "-", urllib.parse.urlsplit(url).path.rsplit("/", 1)[-1]).strip("-.") or "document")
        name = name if name.lower().endswith(".pdf") else name + ".pdf"
        base = f"https://{host}"
        dest = tmp / "raw" / name
        dest.parent.mkdir(parents=True)
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        budget = Budget(budget_cap)
        try:
            with opener(base).open(req, timeout=120) as r, open(dest, "wb") as f:
                for b in iter(lambda: r.read(1 << 20), b""):
                    budget.take(len(b), name)
                    f.write(b)
        except urllib.error.HTTPError as e:
            raise DataError(f"host answered {e.code} for the listed document")
        with open(dest, "rb") as f:
            if f.read(4) != b"%PDF":
                raise DataError("the listed document is not a PDF (it does not start with %PDF)")
        sha = survey(tmp, tmp / "schema", key, tmp / "text")
        rec = {"id": entry["id"], "key": key, "host": "url", "record": url, "version": "1", "licence": "owner-listed",
               "licence_as_seen": entry.get("licence") or "", "release_date": "", "landing": url,
               "fetched": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "files": [{"name": name, "sha256": sha256(dest)}], "tables": {}, "docs": [], "use": DOC_URL_USE}
        (tmp / "catalogue.json").write_text(json.dumps(rec, indent=2))
        tmp.rename(root)
        make_read_only(root)
        rec["survey"] = {"reader_sha256": sha} if sha else None
    else:
        rec = json.loads((root / "catalogue.json").read_text())
        rec.update(reused=True, id=entry["id"])
    if not rec.get("survey"):
        rec.pop("survey", None)
    write_worktree_files(rec, root, wt)
    return rec


def plan_notes(spec):
    """What the data plan states about use and terms (an agent's reading, shown as such in the register row)."""
    return {k: str(spec[k])[:600] for k in ("commercial_use", "licence_quote") if spec.get(k)}


def masked_members(entry):
    """A file entry for a worktree: the archive member names become masked patterns and a count bucket (a member name
    can hold a participant id, sub-017_cond-B.json)."""
    if "archive_members" not in entry:
        return entry
    from .sandbox_lib.readers import bucket, mask_names
    e = {k: v for k, v in entry.items() if k != "archive_members"}
    members = entry["archive_members"]
    e["archive_member_patterns"] = sorted(set(mask_names(members).values()))
    e["archive_member_count"] = bucket(len(members))
    return e


def write_worktree_files(rec, root, wt):
    """Docs (untrusted text for the agents), column names per table, and the register row."""
    docs = Path(wt) / "data" / "docs" / rec["id"]
    if docs.exists():
        shutil.rmtree(docs)   # no file of an older fetch or another deposit stays in this folder
    docs.mkdir(parents=True)
    # the current rule, not the list stored at the first fetch: it can drop files and add newly allowed ones
    sha = {e["name"]: e.get("sha256") for e in rec["files"]}
    ids = id_values(root, rec["files"])
    rec["docs"] = [{"name": n, "sha256": sha.get(n)} for n in doc_files(root, rec["files"], ids)] + \
                  [d for d in rec["docs"] if d["name"] == "codebook-ddi.xml"]
    for d in rec["docs"]:
        (docs / d["name"]).write_bytes((Path(root) / "raw" / d["name"]).read_bytes())
    texts, codes = pdf_texts(root, ids)   # PDF text replaces the PDF, each page checked with raw and derived ids
    for name, text, pages, held, src in texts:
        if name in {d["name"] for d in rec["docs"]}:
            continue
        f = docs / name   # a member text keeps its masked folders under data/docs/<id>
        if f.resolve().parent != docs.resolve() and docs.resolve() not in f.resolve().parents:
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
        rec["docs"].append({"name": name, "sha256": sha256(docs / name), "from": src, "pages": pages, "pages_withheld": held})
    if codes:
        rec["pdf_text"] = [{"name": n, "code": c} for n, c in codes]
    cat = Path(wt) / "data" / "catalogue"
    cat.mkdir(parents=True, exist_ok=True)
    (cat / f"{rec['id']}.columns.json").write_text(json.dumps(rec["tables"], indent=2))
    schema = Path(root) / "schema" / "schema.json"
    (cat / f"{rec['id']}.schema.json").unlink(missing_ok=True)
    if schema.is_file() and holds_values(schema, ids):   # a key or a name that slipped the key rule is a value: no copy
        rec["schema"] = "withheld: the shape file holds values"
    elif schema.is_file():
        (cat / f"{rec['id']}.schema.json").write_bytes(schema.read_bytes())
        rec["schema"] = {"file": f"data/catalogue/{rec['id']}.schema.json", "sha256": sha256(schema)}
    pub = {k: v for k, v in rec.items() if k not in ("tables",)}
    pub["files"] = [masked_members(e) for e in rec["files"]]   # member names only as patterns, as in the shape file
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
        f"| Access route | {'owner-listed URL' if rec['host'] == 'url' else rec['host'] + ' API'}, fetched by the runner on {rec['fetched']} |\n"
        f"| Files | {len(rec['files'])}, sha256 in the catalogue JSON |\n"
        + (f"| sha256 | {rec['files'][0]['sha256']} |\n| Use | {rec['use']} |\n" if rec.get("use") else "") +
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
    """Split every listed table of a fetched dataset by unit. units: {unit_column, outcome_columns, reference_tables,
    no_holdout}. Returns (public, private). public holds counts and exploration hashes, private the seed and confirmation
    hashes. Under the key lock: a parallel project on the same key waits and then reuses the split.
    signals {files, file_regex}: raw files that go to the scripts as they are, per unit, exploration units only.
    part_only: true, with no_holdout: only some persons of the record were fetched. They are explored in full and kept
    as seen for this record, the persons not fetched stay unseen.
    `no_holdout: true` (D-040) is the data engineer's declaration for a dataset under policy min_units: every unit goes
    to the exploration part, there is no confirmation part, and both records say `no_holdout` with the unit count.
    It is refused at or above the minimum. The caller refuses it for a confirmatory project."""
    with key_lock(key):
        return split_locked(key, units, policy)


def split_locked(key, units, policy):
    root = store_dir(key)
    cat = json.loads((root / "catalogue.json").read_text())
    ucol = units["unit_column"]
    refs = set(units.get("reference_tables") or [])
    nh, part_only, sig = units.get("no_holdout") is True, units.get("part_only") is True, units.get("signals") or None
    if part_only and not nh:
        raise DataError("part_only goes with no_holdout: the persons fetched are explored in full")
    meta_p = root / "split" / "meta.json"
    if meta_p.exists():
        meta = json.loads(meta_p.read_text())
        if meta["unit_column"] != ucol:
            raise DataError(f"dataset {key} is already split by {meta['unit_column']!r}, not {ucol!r}")
        if sorted(refs) != meta["public"]["reference_tables"]:
            raise DataError(f"dataset {key} is already split with reference tables {meta['public']['reference_tables']}")
        if bool(meta["public"].get("no_holdout")) != nh:   # never silent (D-040): the reuse names the same declaration
            was = "true" if meta["public"].get("no_holdout") else "false"
            raise DataError(f"dataset {key} is already split with no_holdout {was}: declare no_holdout {was} to reuse it")
        if bool(meta["public"].get("part_only")) != part_only:
            raise DataError(f"dataset {key} is already split with part_only {str(bool(meta['public'].get('part_only'))).lower()}: declare the same to reuse it")
        if ((meta["public"].get("signals") or {}).get("spec") or None) != sig:
            raise DataError(f"dataset {key} is already split with signals {json.dumps((meta['public'].get('signals') or {}).get('spec'))}: declare the same to reuse it")
        public = dict(meta["public"], outcome_columns=units.get("outcome_columns") or [], reused=True)   # outcomes belong to the project
        return public, meta["private"]
    man = derived_manifest(root)   # the reader's tables, made by convert before the split
    if not man:   # with a reader, archive table members pass through it
        for e in cat["files"]:
            for m in e.get("archive_members", []):
                if m.lower().endswith(TABLE_EXT):
                    raise DataError(f"table {m} inside the archive {e['name']} cannot be split: list it as its own file, "
                                    "or name a reader with format table")
    seed = unit_seed(cat["host"], cat["record"])
    ratio = float(policy["split_ratio"])
    src = {e["name"]: root / "raw" / e["name"] for e in cat["files"] if e["name"].lower().endswith(TABLE_EXT)}
    if man and (man.get("spec") or {}).get("own_tables"):   # the reader's tables stand for the files it read
        src = {n: p for n, p in src.items() if n not in man["inputs"]}
    seen, seen_sha = seen_units(seed_key(cat["host"], cat["record"]), None if nh else ucol)
    if part_only and not left_out(cat, units, ucol):
        raise DataError("part_only is declared, but no person of the record was left out of the fetch")
    for t in (man or {}).get("tables", {}):
        if t in src:
            raise DataError(f"the reader's table {t} has the name of a deposit table: name the records path differently")
        src[t] = root / "tables" / t
    tables = sorted(src)
    unknown = refs - set(tables)
    if unknown:
        raise DataError(f"reference tables not in the dataset: {sorted(unknown)}")
    work = root.with_name(root.name + ".split")
    shutil.rmtree(work, ignore_errors=True)
    pub_tables, priv_tables, all_units = [], [], set()
    for t in tables:
        delim, head, rows = iter_table(src[t])   # a stream: a converted table can be large
        header = [h.strip().strip('"') for h in head]
        ex_p = work / "explore" / t
        co_p = (work / "confirm" / t) if not nh else Path(os.devnull)   # no holdout (D-040): no confirmation part on disk
        ex_p.parent.mkdir(parents=True, exist_ok=True)
        if not nh:
            co_p.parent.mkdir(parents=True, exist_ok=True)
        if t in refs:
            if ucol in header:
                raise DataError(f"table {t} has the unit column {ucol!r}, so it holds person rows and cannot be a reference table")
            shutil.copyfile(src[t], ex_p)
            if not nh:
                shutil.copyfile(src[t], co_p)
            pub_tables.append({"file": t, "reference": True, "rows": sum(1 for _ in rows), "explore_sha256": sha256(ex_p)})
            priv_tables.append({"file": t} if nh else {"file": t, "confirm_sha256": sha256(co_p)})
            continue
        if ucol not in header:
            raise DataError(f"table {t} has no column {ucol!r}: name the right unit column, or mark the table as a reference table")
        k = header.index(ucol)
        n_ex = n_co = no_unit = short = 0
        units_ex, units_co = set(), set()
        with open(ex_p, "w", newline="") as fe, open(co_p, "w", newline="") as fc:
            we, wc = csv.writer(fe, delimiter=delim), csv.writer(fc, delimiter=delim)
            we.writerow(head); wc.writerow(head)
            for r in rows:
                if len(r) < len(header):
                    short += 1
                u = norm_unit(r[k]) if len(r) > k else ""
                if not u:
                    no_unit += 1
                    if nh:   # no confirmation part: every row stays in exploration, still counted
                        we.writerow(r); n_ex += 1
                    else:
                        wc.writerow(r); n_co += 1   # rows without a unit go to confirmation and are counted
                    continue
                if nh or u in seen or in_explore(seed, u, ratio):
                    we.writerow(r); n_ex += 1; units_ex.add(u)
                else:
                    wc.writerow(r); n_co += 1; units_co.add(u)
        all_units |= units_ex | units_co
        pub_tables.append({"file": t, "rows_explore": n_ex, "rows_confirm": n_co, "units_explore": len(units_ex),
                           "units_confirm": len(units_co), "rows_without_unit": no_unit, "short_rows": short,
                           "explore_sha256": sha256(ex_p)})
        priv_tables.append({"file": t} if nh else {"file": t, "confirm_sha256": sha256(co_p)})
    person = [p for p in pub_tables if not p.get("reference")]
    index = None
    if man:   # the unit list comes from the reader's unit index (owner decision 2026-11-02): every unit of a table is in it
        _, _, rows = iter_table(root / "tables" / man["unit_index"]["file"])
        index = {norm_unit(r[0]) for r in rows if r and norm_unit(r[0])}
        if all_units - index:
            raise DataError(f"{len(all_units - index)} units of the converted tables are not in the reader's unit index")
        all_units = index
    if index is None and len(person) > 1 and len(all_units) > 1.5 * max(p["units_explore"] + p["units_confirm"] for p in person):
        # the same persons under two spellings would land in both parts: refuse rather than guess
        raise DataError(f"the person tables share few unit ids in {ucol!r} ({len(all_units)} distinct over "
                        f"{[p['units_explore'] + p['units_confirm'] for p in person]} per table): check how the ids are written")
    sig_units = signal_units(root, sig, ucol, all_units | seen) if sig else {}
    if sig and not all_units:   # recordings only, no table with persons
        all_units = set(sig_units.values())
    if sig and not set(sig_units.values()) & all_units:
        raise DataError("no recording belongs to a unit of the tables: the unit is written differently in the file names")
    if not nh and seen - all_units:
        raise DataError(f"{len(seen - all_units)} persons of this record were explored before under ids that are not in {ucol!r}: "
                        "a confirmation part could hold them")
    min_units = policy.get("min_units", 50)
    if nh and len(all_units) >= min_units:
        raise DataError(f"no_holdout is declared but {ucol!r} has {len(all_units)} units, at least the minimum {min_units}: "
                        "a dataset of this size is split with a confirmation part")
    if not nh and len(all_units) < min_units:
        raise DataError(f"only {len(all_units)} units in {ucol!r}: at least {min_units} are needed for a split")
    public = {"key": key, "unit_column": ucol, "ratio": ratio, "units": len(all_units), "tables": pub_tables,
              "outcome_columns": units.get("outcome_columns") or [], "reference_tables": sorted(refs),
              "rule": "every unit once for the whole dataset: exploration if sha256(seed:unit) < ratio"}
    if nh:
        public.update(no_holdout=True, ratio=1.0, min_units=min_units,
                      rule=f"no holdout (D-040): all {len(all_units)} units in exploration, under the minimum of {min_units}, no confirmation part")
    if part_only:
        public.update(part_only=True, rule=f"part of the record: all {len(all_units)} units that were fetched are explored in full, "
                                           "the others were not fetched and stay unseen, no confirmation part")
    if sig:
        use = {rel: u for rel, u in sorted(sig_units.items()) if u in all_units and (nh or u in seen or in_explore(seed, u, ratio))}
        d = work / "explore" / SIGNALS
        d.mkdir(parents=True)
        names = {rel: rel.replace("/", "__") for rel in use}
        if len(set(names.values())) != len(names):
            raise DataError("two recordings have the same name")
        for rel, n in names.items():
            os.link(root / "raw" / rel, d / n)   # the same file, no second copy on the disk
        (work / "signals.json").write_text(json.dumps({names[rel]: u for rel, u in use.items()}, indent=1, sort_keys=True))
        public["signals"] = {"spec": sig, "folder": SIGNALS, "files_explore": len(use), "units_explore": len(set(use.values())),
                             "files_kept_back": len(sig_units) - len(use), "bytes_explore": sum((d / n).stat().st_size for n in names.values()),
                             "explore_sha256": hashlib.sha256(json.dumps({n: sha256(d / n) for n in sorted(names.values())}).encode()).hexdigest()}
    if man:   # what agents may know of the conversion: names, columns, hashes and buckets, no value
        from .sandbox_lib.readers import bucket
        cols = {t: {"columns": v["columns"]} for t, v in man["tables"].items()}
        text = "\n".join(" ".join([c] + c.split(".")) for v in cols.values() for c in v["columns"])
        if holds_values_bytes(text.encode("utf-8"), id_values(root, cat["files"])):   # a column name that slipped the key rule
            cols = "withheld: the column names hold values"
        public["reader"] = {"manifest_sha256": sha256(root / "tables" / "manifest.json"), "unit_index_sha256": man["unit_index"]["sha256"],
                            "match_share": man["match_share"], "counts": {k: bucket(v) for k, v in man["counts"].items()},
                            "tables": cols}
    private = {"seed_key": seed_key(cat["host"], cat["record"]), "seed": seed, "tables": priv_tables, "seen_sha256": seen_sha}
    if nh:
        private.update(no_holdout=True, units=len(all_units))
    (work / "meta.json").write_text(json.dumps({"unit_column": ucol, "public": public, "private": private}, indent=2))
    if nh:   # before the rename, so the mark exists whenever the explored split does (fail closed)
        if part_only:
            mark_seen(private["seed_key"], ucol, all_units)
        else:
            mark_no_holdout(private["seed_key"], key, len(all_units))
    os.chmod(root, 0o755)   # open the store for one rename, then everything is read-only again
    try:
        work.rename(root / "split")
    finally:
        make_read_only(root)
    return public, private


SIGNAL_EXT = (".edf", ".bdf", ".set", ".fdt", ".vhdr", ".vmrk", ".eeg")   # one recording of one person, never a table or an archive
SIGNALS = "signals"   # the folder of the raw recordings in the exploration part


def signal_units(root, sig, ucol, known=()):
    """{raw file: unit} of the recordings a signals spec names. The unit is the first match of the group `ucol` on
    the path. A name that also matches another unit of `known`, or of another recording, is refused: it may hold two persons."""
    out, every = {}, {}
    rels = [rel for rel in raw_files(root) if rel.lower().endswith(SIGNAL_EXT) and "__MACOSX" not in rel and not rel.rsplit("/", 1)[-1].startswith("._")
            and any(fnmatch.fnmatchcase(rel, g) or fnmatch.fnmatchcase(rel.rsplit("/", 1)[-1], g) for g in sig["files"])]
    for rel, hits in (regex_values(sig["file_regex"], rels) if rels else {}).items():
        us = [u for u in (norm_unit(g.get(ucol) or "") for g in hits) if u]
        if us:   # a file without a unit goes to nobody
            out[rel], every[rel] = us[0], set(us)
    units = set(known) | set(out.values())
    if any(len(us & units) > 1 for us in every.values()):
        raise DataError("the signals pattern finds more than one unit in one file name: write a pattern that fits the person only")
    if not out:
        raise DataError("the signals spec matches no file with a unit")
    return out


def signal_problems(key, sig, unit):
    """The data_units check of a signals spec."""
    names, p = named_groups(sig.get("file_regex") or "", "signals `file_regex`")
    if unit not in names:
        p.append(f"signals `file_regex` has no group {unit!r}, the unit column")
    if not sig.get("files"):
        p.append("signals names no file glob in `files`")
    if not p:
        try:
            signal_units(store_dir(key), sig, unit)
        except DataError as e:
            p.append(str(e))
    return p


def seen_file(sk):
    return DATA_ROOT / "seeds" / f"{sk}.seen.json"


def seen_units(sk, ucol=None):
    """(persons of this record that a project explored after a partial fetch, sha256 of that list or None). With ucol,
    for a split with a confirmation part: persons listed under another unit column are refused, they cannot be compared."""
    p = seen_file(sk)
    if not p.exists():
        return set(), None
    cols = json.loads(p.read_text())["columns"]
    if ucol is not None and set(cols) - {ucol}:
        raise DataError("persons of this record were explored before under another unit column: a confirmation part could hold them")
    return {u for v in cols.values() for u in v}, sha256(p)


def host_names(cat):
    """The names of every file the host lists for this record and version, also those not fetched."""
    a, v = ADAPTERS[cat["host"]], cat.get("version")
    m = a.listing(cat["record"], v) if cat["host"] in RECORD_ID else a.listing(cat["record"])
    return [f["name"] for f in m["files"]]


def left_out(cat, units, ucol):
    """True when the host lists files of persons this fetch did not bring, by the person pattern on the file names."""
    rx = (units.get("signals") or {}).get("file_regex") or (units.get("reader") or {}).get("file_regex")
    if not rx or f"(?P<{ucol}>" not in rx:
        raise DataError("part_only needs a `file_regex` that finds the person in the file names")
    who = lambda names: {norm_unit(g.get(ucol) or "") for v in regex_values(rx, names).values() for g in v} - {""}
    return bool(who(host_names(cat)) - who([e["name"] for e in cat["files"]]))


def mark_seen(sk, ucol, units):
    """Add persons to the seen list of a record. It only grows. Outside every worktree, next to the seed."""
    p = seen_file(sk)
    p.parent.mkdir(parents=True, exist_ok=True)
    with key_lock(f"seen-{sk}"):
        tmp = p.with_name(p.name + ".tmp")
        cols = json.loads(p.read_text())["columns"] if p.exists() else {}
        cols[ucol] = sorted(set(cols.get(ucol, [])) | set(units))
        tmp.write_text(json.dumps({"seed_key": sk, "columns": cols}, indent=1, sort_keys=True))
        tmp.replace(p)
        p.chmod(0o444)


# ---------------- views for the sandbox and the access log ----------------

def release_confirm(con, project, key):
    """The one gate in front of the confirmation part. Returns its host directory or raises DataError.
    It needs: the project is confirmatory (effective mode), its stage 3 statement verifies now with the current
    hashes, the project holds the holdout lock of the dataset's seed key, and the trust root is root-owned
    (test mode excepted)."""
    import importlib
    from . import gates, owner, owner_actions
    if holdout_burned(key):   # D-040: this key, or another version of the same record, was explored in full
        raise DataError(f"dataset {key} was split with no holdout (D-040), or another version of its record was: "
                        "it has no unseen confirmation part, a confirmatory test needs new data")
    proj = con.execute("SELECT * FROM projects WHERE id=?", (project,)).fetchone()
    if not proj or gates.effective_mode(con, project) != "confirmatory":
        raise DataError("the confirmation part is released only to a confirmatory project")
    hold = owner_actions.confirmatory_hold(con)
    if hold:   # 8.5 FIX NOW 3
        raise DataError(f"the confirmation part is not released: {hold}")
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
    priv = json.loads((root / "split" / "meta.json").read_text())["private"] if (root / "split" / "meta.json").exists() else {}
    if seen_units(store_seed_key(key))[1] != priv.get("seen_sha256"):   # persons were explored after this split was made
        raise DataError(f"the confirmation part of {key} is not released: persons of this record were explored in part after its split")
    if not (root / "split" / "confirm").exists():
        raise DataError(f"dataset {key} is not split yet")
    return root / "split" / "confirm"


def is_no_holdout(key):
    """True when the stored split of this key says no_holdout (D-040), public or private."""
    m = store_dir(key) / "split" / "meta.json"
    if not m.exists():
        return False
    meta = json.loads(m.read_text())
    return bool((meta.get("public") or {}).get("no_holdout") or (meta.get("private") or {}).get("no_holdout"))


def no_holdout_mark(sk):
    """The no holdout mark of a seed key (host plus record, D-040 adjudication): kept next to the seed, outside every worktree."""
    return DATA_ROOT / "seeds" / f"{sk}.noholdout"


def mark_no_holdout(sk, key, units):
    """Write the mark once per seed key and add the store key: every version of the record then counts as explored."""
    p = no_holdout_mark(sk)
    p.parent.mkdir(parents=True, exist_ok=True)
    old = json.loads(p.read_text()) if p.exists() else {"seed_key": sk, "keys": {}, "created": time.time()}
    old["keys"][key] = units
    if p.exists():
        p.chmod(0o644)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(old, indent=2))
    tmp.replace(p)
    p.chmod(0o444)


def store_seed_key(key):
    """The seed key of a store key: from its split meta, else from the catalogue's host and record, else None."""
    root = store_dir(key)
    m = root / "split" / "meta.json"
    if m.exists():
        sk = (json.loads(m.read_text()).get("private") or {}).get("seed_key")
        if sk:
            return sk
    c = root / "catalogue.json"
    if c.exists():
        cat = json.loads(c.read_text())
        if cat.get("host") and cat.get("record"):
            return seed_key(cat["host"], cat["record"])
    return None


def holdout_burned(key):
    """True when this key was split with no holdout, or any key of the same host and record was (D-040 adjudication 1):
    a confirmation part of another version would hold units a no holdout project has seen in full."""
    if is_no_holdout(key):
        return True
    sk, m = store_seed_key(key), store_dir(key) / "split" / "meta.json"
    if sk and m.exists() and seen_units(sk)[1] != json.loads(m.read_text())["private"].get("seen_sha256"):
        return True   # persons of this record were explored in part after this split: its confirmation part may hold them
    return bool(sk) and no_holdout_mark(sk).exists()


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
    if not units and (root / "split" / "signals.json").is_file():
        units = set(json.loads((root / "split" / "signals.json").read_text()).values())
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
    if (Path(src) / SIGNALS).is_dir():
        who = json.loads((store_dir(key) / "split" / "signals.json").read_text())
        link_signals(src, tmp, [n for n, u in who.items() if u in keep])
    tmp.rename(dst)
    make_read_only(dst)
    return dst


def link_signals(src, dst, names):
    (Path(dst) / SIGNALS).mkdir()
    for n in sorted(names):
        os.link(Path(src) / SIGNALS / n, Path(dst) / SIGNALS / n)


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
    if (Path(src) / SIGNALS).is_dir():
        link_signals(src, tmp, [f.name for f in (Path(src) / SIGNALS).iterdir()])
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
    L = ["| Store key | Record | Version | Licence | Fetched | Unit | Reader manifest | Projects |", "|---|---|---|---|---|---|---|---|"]
    for r in con.execute("SELECT * FROM datasets ORDER BY key"):
        projects = ", ".join(sorted({x[0] for x in con.execute("SELECT DISTINCT project FROM data_access WHERE dataset=?", (r["key"],)) if x[0]}))
        split = json.loads(r["split_public"] or "{}")
        man = (split.get("reader") or {}).get("manifest_sha256")
        L.append(f"| {r['key']} | {r['record']} | {r['version']} | {r['licence']} | {r['fetched']} | {split.get('unit_column', 'not split')} "
                 f"| {man[:16] if man else '-'} | {projects} |")
    return "\n".join(L)
