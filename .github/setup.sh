#!/bin/bash
# What the full tests need on a fresh Ubuntu 24.04, so that no test has to be skipped. All downloads happen here: the tests need no network.
# It writes to /usr and is made for a throw-away machine. Before: uv, and Node on the PATH.
set -euo pipefail
cd "$(dirname "$0")/.."
again() { for _ in 1 2 3; do "$@" && return; echo "again: $*"; done; return 1; }      # with a time limit in "$@": a download that hangs is stopped and tried again
docs/ubuntu/bubblewrap.sh
again sudo DEBIAN_FRONTEND=noninteractive timeout -k 10 150 apt-get install -yq --no-install-recommends openssh-client poppler-utils python3-numpy python3-pil systemd
node=$(dirname "$(dirname "$(readlink -f "$(command -v node)")")")      # the sandbox sees only /usr/bin
[ "$node" = /usr ] || { sudo cp -a "$node/bin/." /usr/bin/; sudo cp -a "$node/lib/." /usr/lib/; }
again timeout -k 10 120 uv tool install -q strictdoc==0.33.1
again sudo timeout -k 10 200 npx --yes playwright@1.66.1 install-deps chromium
again timeout -k 10 150 npx --yes playwright@1.66.1 install chromium      # with its headless shell: screenshots, and the tests of the control plane in a real browser
state=$(mktemp -d); trap 'chmod -R u+w "$state"; rm -rf "$state"' EXIT
FACTORY_STATE="$state" bin/factory env      # fills the cache of uv: two tests build this environment again, offline
echo UV_OFFLINE=1 >> "${GITHUB_ENV:-/dev/stdout}"      # from here on uv uses only that cache: no test needs the network
