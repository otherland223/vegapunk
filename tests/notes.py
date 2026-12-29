"""The text of a release, from CHANGELOG.md: all versions since the release before.
Usage: python3 tests/notes.py v0.2.0 [v0.1.0] [--dry-run]   (--dry-run: a version that has no date yet is fine)"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def number(v):
    return tuple(int(x) for x in v.lstrip("v").split("."))


def notes(tag, before, text, dry=False):
    out = []
    for p in re.split(r"(?m)^(?=## \d+\.\d+\.\d+, )", text):
        m = re.match(r"## (\d+\.\d+\.\d+), (.*)\n", p)
        if not m or number(m[1]) > number(tag) or (number(m[1]) <= number(before) if before else number(m[1]) != number(tag)):
            continue
        if not dry and not re.fullmatch(r"\d{4}-\d\d-\d\d", m[2].strip()):
            sys.exit(f"CHANGELOG.md: {m[1]} has no date (\"{m[2].strip()}\"). Write ## {m[1]}, YYYY-MM-DD")
        body = p[m.end():].strip()
        out.append(body if number(m[1]) == number(tag) else f"### Also new since {before}: {m[1]}, {m[2]}\n\n{body}")
    return "\n\n".join(out)


def main():
    args = [a for a in sys.argv[1:] if a != "--dry-run"]
    tag = args[0]
    if len(args) > 1:
        before = args[1]
    else:
        r = subprocess.run(["gh", "release", "list", "--limit", "1", "--json", "tagName", "--jq", ".[].tagName"], capture_output=True, text=True, cwd=ROOT)
        known = r.stdout.strip()
        before = known if known and number(known) < number(tag) else ""
    text = notes(tag, before, (ROOT / "CHANGELOG.md").read_text(), "--dry-run" in sys.argv)
    if not text:
        sys.exit(f"CHANGELOG.md has nothing about {tag}")
    print(text)
    print("\nUpdate: `git pull` in your clone, then restart the pilot. Read the lines that begin with \"Changed\" first.")


if __name__ == "__main__":
    main()
