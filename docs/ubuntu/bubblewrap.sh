#!/bin/bash
# Bubblewrap for Ubuntu 24.04, whose own package (0.9.0) is too old: the software team needs --overlay, which came with 0.11.
# Builds the release into /usr/local/bin and lets it make its sandbox. It asks for your password (sudo).
# Usage: docs/ubuntu/bubblewrap.sh
set -euo pipefail
version=0.13.1 sum=0e85c8702248b8dd64144f594147553650cdd0e4c951690345faace79c217c4d
here=$(cd "$(dirname "$0")" && pwd); tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
sudo apt-get update -q
sudo DEBIAN_FRONTEND=noninteractive apt-get install -yq --no-install-recommends ca-certificates curl gcc libc6-dev libcap-dev meson pkg-config xz-utils
curl -fsSL --retry 3 -o "$tmp/src.tar.xz" "https://github.com/containers/bubblewrap/releases/download/v$version/bubblewrap-$version.tar.xz"
echo "$sum  $tmp/src.tar.xz" | sha256sum -c -
tar -xJf "$tmp/src.tar.xz" -C "$tmp"
meson setup "$tmp/build" "$tmp/bubblewrap-$version" --prefix=/usr/local --buildtype=release -Dman=disabled -Dselinux=disabled -Dtests=false > "$tmp/log" || { cat "$tmp/log"; exit 1; }
sudo meson install -C "$tmp/build"
[ -e /usr/bin/bwrap ] || sudo ln -s ../local/bin/bwrap /usr/bin/bwrap      # one check of the experiment team calls it by this path
if [ -d /sys/kernel/security/apparmor ]; then
  sudo install -m 644 "$here/bwrap.apparmor" /etc/apparmor.d/bwrap
  sudo apparmor_parser -r /etc/apparmor.d/bwrap
fi
bwrap --version
bwrap --ro-bind / / --unshare-all --proc /proc --dev /dev true && echo "the sandbox works"
