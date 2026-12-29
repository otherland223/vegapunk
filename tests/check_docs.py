"""Quick checks of the texts and figures: python3 tests/check_docs.py links | length | figures | patterns | private

links    every link and picture in a Markdown file points to a file, and every #anchor to a heading
length   no page has more words than LIMITS allows: what is new replaces something, it is not put on top
figures  every SVG is well-formed XML with a size, has no script and loads nothing from outside
patterns the counts in docs/COMPARISON.md, in its picture and in README.md are those of its tables, the page with the
         sources has the same patterns with two independent sources each, and each `name` in a link to a program starts a name in that program
private  no path of a private computer, no mail address, no reference to a record that is not published. These are only
         general shapes. Your own patterns (names, codes of studies, data sets) stand in .git/info/private-words, one
         a line. That list is private itself, so it is used where it exists and is never committed.
"""
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = re.compile(r"(?<![\w*])/home/(?!(?:x|trial|runner|USER)\b)\w+|[\w.+-]+@(?!example\.|localhost)[\w-]+\.(?:com|net|org|de)\b"
                     r"|(?<![A-Z])D-0\d\d\b|\bPHASE\d\w*-(?:LOG|PLAN)\b|\b(?!BUILD)[A-Z]+(?:-[A-Z]+)*-PLAN\b|\bdocs/review/"
                     r"|\b(?:task|point) \d{4,}\b|\bincident of 20\d\d")
# test data and the format of a decision log
ALLOWED = {"docs/OPERATIONS.md", "tests/test_consistency.py", "tests/check_docs.py"}

# The most words of a page, as a reader sees them: code blocks and addresses of links do not count.
# A page in docs/ that is not named here is a guide and has GUIDE. A higher limit needs its reason.
GUIDE = 1000
LIMITS = {
    "README.md": 1200,
    "docs/CORE.md": 2000,          # reference: each part of the core
    "docs/HIPS.md": 1700,          # each question, and who may answer it
    "cp/README.md": 1000,
    "docs/RENTED-GPU.md": 1200,    # costs money and sends data out, so each limit is named
    "docs/OPERATIONS.md": 1700,    # the longest guide: daily work, what leaves the machine, known limits
    "docs/SOFTWARE.md": 1700,      # the rules of one team
    "docs/TEAMS.md": 2000,         # reference: each field of team.toml
    "docs/COMPARISON.md": 3000,  # many systems and features
}
NO_LIMIT = {"docs/COMPARISON-SOURCES.md"}   # evidence with links, for looking things up


def words(path):
    text = re.sub(r"(?ms)^ *```.*?^ *```|<!--.*?-->|^\[[^\]]+\]: .*?$", "", path.read_text())
    text = re.sub(r"\]\([^)\s]*\)|\]\[[^\]]*\]", "]", re.sub(r"<[^>]+>", " ", text.replace("&shy;", "")))
    return len(re.findall(r"\S*\w\S*", text))


def length():
    pages = [p for p in tracked("docs/*.md") if p.parent == ROOT / "docs"] + [ROOT / p for p in LIMITS if not p.startswith("docs/")]
    names = {str(p.relative_to(ROOT)): p for p in pages}
    return [f"{p}: limit for a page that does not exist" for p in LIMITS if p not in names or not names[p].is_file()] + [
        f"{n}: {w} words, at most {top}. Shorten it, or move something to the page where it belongs" for n, p in names.items()
        if n not in NO_LIMIT and p.is_file() and (w := words(p)) > (top := LIMITS.get(n, GUIDE))]


def tracked(*patterns):
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *patterns], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout
    return [ROOT / f for f in out.split("\0") if f and (ROOT / f).is_file()]


def anchors(path):
    """The anchors GitHub makes from the headings of a page."""
    text, seen, out = re.sub(r"(?ms)^```.*?^```", "", path.read_text()), {}, set()
    for h in re.findall(r"(?m)^#{1,6} +(.+?)\s*$", text):
        h = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", h)
        a = re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-")
        out.add(a if a not in seen else f"{a}-{seen[a]}")
        seen[a] = seen.get(a, 0) + 1
    return out | set(re.findall(r'(?:id|name)="([^"]+)"', text))


def links():
    bad = []
    for p in tracked("*.md"):
        text = re.sub(r"(?ms)^```.*?^```|`[^`\n]+`", "", p.read_text())
        for l in re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'(?:src|href)="([^"]+)"', text):
            if re.match(r"[a-z]+:", l) or re.match(r"(?:\.\./)+(?:actions/|releases$)", l):
                continue
            rel, _, anchor = l.partition("#")
            t = (p.parent / rel).resolve() if rel else p
            if not t.exists():
                bad.append(f"{p.relative_to(ROOT)}: {l} does not exist")
            elif anchor and t.suffix == ".md" and anchor not in anchors(t):
                bad.append(f"{p.relative_to(ROOT)}: {l} has no such heading")
    return bad


def figures():
    bad = []
    for p in tracked("*.svg"):
        try:
            root = ET.parse(p).getroot()
        except ET.ParseError as e:
            bad.append(f"{p.relative_to(ROOT)}: {e}")
            continue
        text = p.read_text()
        if not root.tag.endswith("svg") or not (root.get("viewBox") or root.get("width")):
            bad.append(f"{p.relative_to(ROOT)}: no svg with a size")
        if "<script" in text or re.search(r"""(?:href|src)=["']https?:|url\(["']?https?:|@import""", text):
            bad.append(f"{p.relative_to(ROOT)}: a script or something from outside")
    return bad


def patterns():
    sys.path.insert(0, str(ROOT / "assets"))
    import figures as f
    page, sources, bad = (ROOT / "docs/COMPARISON.md").read_text(), (ROOT / "docs/COMPARISON-SOURCES.md").read_text(), []
    rows, n, c = [r for _, g in f.GROUPS for r in g], sum(f.COUNT.values()), f.COUNT
    want = lambda ok, text: ok or bad.append(text)
    # every row of the nine tables is read, and they are numbered 1, 2, 3
    want([r[0] for r in rows] == list(range(1, n + 1)) and len(f.GROUPS) == 9 and n == len(re.findall(r"(?m)^\| \*\*\d+\. ", page)),
         "docs/COMPARISON.md: a row is not numbered in order or has no known state")
    want(f"We collected {n} patterns" in page and f"Of {n} patterns, Vegapunk covers **{c['Covered']}**, covers **{c['Partly']}** partly, leaves out "
         f"**{c['Left out on purpose']}** on purpose, and **{c['Missing']}** are missing." in page, f"docs/COMPARISON.md: the text does not have the counts of the tables: {n}, {c}")
    share = {g: (sum(r[2] == "Covered" for r in t), len(t)) for g, t in f.GROUPS}
    best, *low = re.findall(r"(Check|[A-Z][a-z]+ (?:\w+ )?\w+), with (\d+) of (\d+)", page)
    want(all(share.get(g) == (int(a), int(b)) for g, a, b in [best, *low]) and share[best[0]][0] == max(a for a, _ in share.values())
         and {g for g, *_ in low} == set(sorted(share, key=lambda g: share[g][0] / share[g][1])[:2]), "docs/COMPARISON.md: the strongest and weakest groups are others")
    for state, head in [("Left out on purpose", "What it leaves out on purpose"), ("Missing", "What is missing, and what to use instead")]:
        part = page.split(f"\n## {head}\n")[1].split("\n## ")[0]
        want(re.findall(r"(?m)^(?:\| |- \*\*)(.+?) \((\d+)\)", part) == [(name, str(k)) for k, name, s in rows if s == state], f"docs/COMPARISON.md: {head}: not the rows of the tables")
    want(f'alt="{f.pattern_text()}"' in page, "docs/COMPARISON.md: the text of the picture is not that of assets/figures.py")
    for name in ("pattern-coverage", "pattern-coverage-phone"):
        want((ROOT / f"assets/{name}.svg").read_text() == f.MADE[name].svg(), f"assets/{name}.svg is old: run python3 assets/figures.py")
    want(re.findall(r"(?m)^\| (\d+)\. (.+?) \|", sources) == [(str(k), name) for k, name, _ in rows], "docs/COMPARISON-SOURCES.md: other patterns than the page")
    # two sources of one company count as one
    owner = {"Symphony": "OpenAI", "Claude Code": "Anthropic", "Gas Town": "Gas City", "The AI Scientist": "AI Scientist-v2"}
    named = {k: re.findall(r"(?:\| |<br>)([^|<>\[\]]+): \[", line) for k, line in re.findall(r"(?m)^\| (\d+)\. .+?( \| .*)$", sources)}
    for k, shown in re.findall(r"(?m)^\| \*\*(\d+)\. .* \| ([^|]+) \|$", page):
        want(len({owner.get(x, x) for x in named.get(k, [])}) >= 2, f"docs/COMPARISON-SOURCES.md: pattern {k} has no two independent sources")
        want(set(shown.split(", ")) <= set(named.get(k, [])), f"docs/COMPARISON.md: pattern {k} names a system without a source")
    want(f"[{n} factory patterns: {c['Covered']} covered, {c['Partly']} partly, {n - c['Covered'] - c['Partly']} not](docs/COMPARISON.md)" in (ROOT / "README.md").read_text(),
         "README.md: other counts of factory patterns")
    for name, path in re.findall(r"\[`(\w+)`\]\(\.\./([^)#]+\.py)\)", page):
        want(re.search(rf"\b{name}", (ROOT / path).read_text()), f"docs/COMPARISON.md: {name} is not in {path}")
    return bad


def private():
    lists = Path(ROOT / subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=ROOT, capture_output=True, text=True).stdout.strip())
    words = lists / "info" / "private-words"
    own = [w for w in words.read_text().splitlines() if w.strip() and w != "-"] if words.is_file() else []
    mine = re.compile("|".join(own), re.I) if own else None
    bad = []
    for p in tracked():
        rel = str(p.relative_to(ROOT))
        try:
            text = p.read_text()
        except UnicodeDecodeError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if len(line) > 20000:   # a packed library
                continue
            # only the address of the repository and of its pages may have the name of the account
            line = re.sub(r"github\.com/[\w-]+/[\w-]+|https://[\w-]+\.github\.io/[\w-]+", "", line)
            if (rel not in ALLOWED and PRIVATE.search(line)) or (mine and mine.search(line)):
                bad.append(f"{rel}:{n}: {line.strip()[:160]}")
    return bad


if __name__ == "__main__":
    found = {"links": links, "length": length, "figures": figures, "patterns": patterns, "private": private}[sys.argv[1]]()
    print("\n".join(found))
    sys.exit(1 if found else 0)
