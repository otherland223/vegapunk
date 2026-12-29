#!/bin/bash
# A new version: checks, then the tag. GitHub runs all tests and makes the release. Usage: .github/release.sh
# Before: the number in factory/__init__.py, and its text with a date at the top of CHANGELOG.md, merged to main.
set -euo pipefail
cd "$(dirname "$0")/.."; tag=v$(sed -n 's/^__version__ = "\(.*\)"/\1/p' factory/__init__.py)
words=$(git rev-parse --git-common-dir)/info/private-words      # one pattern a line: names that must never be in the repository
[ "$(git branch --show-current)" = main ] || { echo "not on main"; exit 1; }
[ -z "$(git status --porcelain)" ] || { echo "there are changes that are not committed"; exit 1; }
[ -s "$words" ] || { echo "$words is missing: one pattern a line, or a line with only a dash when there is none"; exit 1; }
git fetch -q origin main --tags
[ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] || { echo "main here and on GitHub differ"; exit 1; }
if git rev-parse -q --verify "refs/tags/$tag" > /dev/null; then echo "$tag exists: a published tag is never moved"; exit 1; fi
tests/check.sh
python3 tests/notes.py "$tag" > /dev/null
git tag -a "$tag" -m "Vegapunk ${tag#v}"; git push -q origin "$tag"; echo "$tag: GitHub tests it and makes the release"
