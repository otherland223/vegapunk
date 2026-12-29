#!/bin/bash
# The quick checks, without a sandbox or an agent: a few seconds. They need Python, git and Node. Usage: tests/check.sh
cd "$(dirname "$0")/.."; bad=0; log=$(mktemp); trap 'rm -f "$log"' EXIT
say() { if "${@:2}" > "$log" 2>&1; then echo "ok    $1"; else echo "WRONG $1"; cat "$log"; bad=1; fi; }
scripts() { for f in $(git ls-files -co --exclude-standard '*.sh' 'bin/*' cp/factory-cp); do bash -n "$f" || return 1; done; }
modules() {
  for f in $(git ls-files -co --exclude-standard 'cp/static/*.js'); do node --check "$f" || return 1; done
  node --no-warnings -e 'const fs = require("node:fs"), { stripTypeScriptTypes } = require("node:module"); for (const f of process.argv.slice(1)) try { stripTypeScriptTypes(fs.readFileSync(f, "utf8")) } catch (e) { console.log(f + ": " + e.message); process.exitCode = 1 }' $(git ls-files -co --exclude-standard 'cp/*.ts')
}
version() {      # the same number in the program and at the top of the list of changes
  v=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' factory/__init__.py)
  grep -m1 '^## ' CHANGELOG.md | grep -q "^## $v, " || { echo "CHANGELOG.md does not start with $v"; return 1; }
}
say "Python: syntax" python3 -m compileall -q factory tests
say "shell scripts" scripts
say "TypeScript and JavaScript" modules
say "version and list of changes" version
say "links in the documentation" python3 tests/check_docs.py links
say "length of the pages" python3 tests/check_docs.py length
say "figures" python3 tests/check_docs.py figures
say "factory patterns: the same counts everywhere" python3 tests/check_docs.py patterns
say "no private words" python3 tests/check_docs.py private
say "requirements have code and tests" python3 -m unittest tests.test_software_trace.SystemTrace.test_every_requirement_is_traced
exit $bad
