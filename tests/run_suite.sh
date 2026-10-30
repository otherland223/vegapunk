#!/bin/sh
# Runs the whole suite with its temporary folders on disk, not in the RAM-backed /tmp, and removes them afterwards.
# The tests make many temporary state folders; under /tmp they once filled 16 GB of RAM (PHASE4-LOG item 20).
# Exits non-zero when a test fails or when fewer than FACTORY_MIN_TESTS tests ran (default 250), so an empty run never passes.
set -u
base="${XDG_CACHE_HOME:-$HOME/.cache}/factory-test-tmp"
run="$base/run-$(date +%Y%m%d-%H%M%S)-$$"
mkdir -p "$run"
cd "$(dirname "$0")/.." || exit 1
# The disk floor (8.1) is 30 GB for the live factory. The tests write little, so the suite runs with no floor unless
# FACTORY_DISK_FLOOR is set (bytes). test_hardening sets its own floors.
# FACTORY_STATE points at a fresh folder in the run folder, so nothing can reach the live ledger (8.3). Each test module
# sets its own state before it imports the factory.
TMPDIR="$run" FACTORY_STATE="$run/state" FACTORY_DISK_FLOOR="${FACTORY_DISK_FLOOR:-0}" python3 -W ignore -m unittest discover -s tests "$@" 2> "$run.log"
rc=$?
cat "$run.log" >&2
n=$(sed -n 's/^Ran \([0-9]*\) test.*/\1/p' "$run.log" | tail -1)
chmod -R u+w "$run" 2>/dev/null
rm -rf "$run" "$run.log"
if [ "$rc" -eq 0 ] && [ "${n:-0}" -lt "${FACTORY_MIN_TESTS:-250}" ] && [ $# -eq 0 ]; then
    echo "run_suite: only ${n:-0} tests ran, expected at least ${FACTORY_MIN_TESTS:-250}" >&2
    exit 1
fi
exit $rc
