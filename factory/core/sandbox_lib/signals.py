"""Raw recordings for analysis scripts, importable in the sandbox next to factoryplot. They lie in
/data/<dataset id>/signals/, exploration units only.

    import signals
    rec = signals.read(path)          # .edf, or EEGLAB .set (with its .fdt next to it)
    rec["labels"], rec["rate"]        # channel names, samples per second per channel
    x = signals.channel(rec, "Cz")    # one channel as float64, in the unit the file states
    rec["events"]                     # [(onset in seconds, label)], EEGLAB only
    signals.markers(path)             # [(sample, type, description)] of a BrainVision .vmrk file
Samples are read from the disk per channel, so a long recording needs little memory."""
import re
from pathlib import Path

import numpy as np


def read(path):
    p = Path(path)
    if p.suffix.lower() == ".edf":
        return read_edf(p)
    if p.suffix.lower() == ".set":
        return read_eeglab(p)
    raise ValueError(f"no reader for {p.suffix!r} files")


def read_edf(p):
    size = p.stat().st_size
    with open(p, "rb") as f:
        h = f.read(256)
        text = lambda b: b.decode("latin-1").strip()
        head, n_rec, dur, ns = int(text(h[184:192])), int(text(h[236:244])), float(text(h[244:252])), int(text(h[252:256]))
        if head != 256 * (ns + 1):
            raise ValueError("the EDF header length does not fit its number of signals")
        s = f.read(256 * ns)
    at, col = 0, {}
    for name, w in (("label", 16), ("transducer", 80), ("unit", 8), ("pmin", 8), ("pmax", 8), ("dmin", 8), ("dmax", 8), ("filter", 80), ("n", 8), ("rest", 32)):
        col[name] = [text(s[at + i * w: at + (i + 1) * w]) for i in range(ns)]
        at += ns * w
    n = np.array([int(v) for v in col["n"]])
    whole = (size - head) // (2 * int(n.sum()))
    if n_rec < 0:   # -1: the length was never written
        n_rec = whole
    if whole < n_rec:
        raise ValueError(f"the EDF file ends after {whole} of {n_rec} data records")
    if dur <= 0:
        raise ValueError("the EDF file states no record duration")
    keep = [i for i, l in enumerate(col["label"]) if l not in ("EDF Annotations", "BDF Annotations")]
    return {"format": "edf", "path": str(p), "labels": [col["label"][i] for i in keep], "rate": [n[i] / dur for i in keep],
            "units": [col["unit"][i] for i in keep], "seconds": n_rec * dur, "events": [],
            "_edf": {"head": head, "n_rec": n_rec, "n": n, "keep": keep, **{k: [float(v or 0) for v in col[k]] for k in ("pmin", "pmax", "dmin", "dmax")}}}


def read_eeglab(p):
    import scipy.io as sio
    m = sio.loadmat(p, squeeze_me=True, struct_as_record=False)   # a v7.3 file raises NotImplementedError
    e = m["EEG"] if "EEG" in m else type("EEG", (), m)
    nch, pnts, trials, rate = int(e.nbchan), int(e.pnts), int(e.trials), float(e.srate)
    names = [str(getattr(c, "labels", "")) for c in np.atleast_1d(e.chanlocs)] if np.size(e.chanlocs) else []
    rec = {"format": "eeglab", "path": str(p), "labels": names if len(names) == nch else [f"ch{i + 1}" for i in range(nch)],
           "rate": [rate] * nch, "units": ["uV"] * nch, "seconds": pnts * trials / rate, "trials": trials,
           "events": [((float(v.latency) - 1) / rate, str(v.type)) for v in np.atleast_1d(getattr(e, "event", [])) if hasattr(v, "latency")]}
    data = getattr(e, "data", None)
    if isinstance(data, np.ndarray) and data.dtype.kind == "f":
        rec["_x"] = data.reshape(nch, -1, order="F")
    else:   # the samples lie in the .fdt file of the same name (its name inside the .set is the one before the download)
        fdt = p.with_suffix(".fdt")
        if not fdt.is_file():
            raise ValueError("the .set file has no .fdt file next to it")
        if fdt.stat().st_size != 4 * nch * pnts * trials:
            raise ValueError("the .fdt file does not have the size the .set file states")
        rec["_x"] = np.memmap(fdt, dtype="<f4", mode="r").reshape(nch, -1, order="F")
    return rec


def channel(rec, name):
    """The samples of one channel, by name or number."""
    i = name if isinstance(name, int) else rec["labels"].index(name)
    if rec["format"] == "eeglab":
        return np.asarray(rec["_x"][i], dtype=np.float64)
    h = rec["_edf"]
    k, n = h["keep"][i], h["n"]
    raw = np.memmap(rec["path"], dtype="<i2", mode="r", offset=h["head"], shape=(h["n_rec"], int(n.sum())))
    a = int(n[:k].sum())
    x = np.asarray(raw[:, a: a + int(n[k])], dtype=np.float64).ravel()
    span = h["dmax"][k] - h["dmin"][k]
    if not span:
        raise ValueError(f"channel {rec['labels'][i]!r} states no digital range")
    return (x - h["dmin"][k]) * (h["pmax"][k] - h["pmin"][k]) / span + h["pmin"][k]


def markers(path):
    out = []
    for l in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"Mk\d+=([^,]*),([^,]*),(\d+)", l)
        if m:
            out.append((int(m.group(3)) - 1, m.group(1), m.group(2)))
    return out
