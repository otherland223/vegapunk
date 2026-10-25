"""The one plotting helper for analysis scripts (mounted read-only at /factorylib in the sandbox).

figure() draws, saves /out/figures/<name>.png and writes the figure's facts next to it:
its labels (each must be in /job/vocabulary.csv) and the plotted n. n_inferential names the
number in results() that holds the n of the inference, and the runner checks that it equals the
plotted n.
"""
import json
import os


def figure(name, kind, x, y=None, labels=(), n_inferential="", title=""):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    os.makedirs("/out/figures", exist_ok=True)
    fig, ax = plt.subplots(figsize=(6, 4))
    if kind == "scatter":
        ax.scatter(x, y, s=8)
        n = len(x)
    elif kind == "bar":
        ax.bar(range(len(x)), y)
        ax.set_xticks(range(len(x)), x)
        n = len(x)
    elif kind == "hist":
        ax.hist(x, bins=30)
        n = len(x)
    elif kind == "line":
        ax.plot(x, y)
        n = len(x)
    else:
        raise ValueError(f"figure kind {kind!r} is not supported")
    labels = list(labels)
    if labels:
        ax.set_xlabel(labels[0])
    if len(labels) > 1:
        ax.set_ylabel(labels[1])
    if title:
        ax.set_title(title)
    fig.tight_layout()
    fig.savefig(f"/out/figures/{name}.png", dpi=120)
    plt.close(fig)
    with open(f"/out/figures/{name}.json", "w") as f:
        json.dump({"name": name, "kind": kind, "labels": labels, "n_plotted": n, "n_inferential": n_inferential}, f)


def results(numbers, **extra):
    """Write /out/results.json. numbers: {name: value} or {name: {"value": v, "tolerance": t}}."""
    os.makedirs("/out", exist_ok=True)
    with open("/out/results.json", "w") as f:
        json.dump({"numbers": numbers, **extra}, f, indent=2)
