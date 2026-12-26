#!/usr/bin/env bash
# TetraTrace — b1tw1z:3
# Download the clean Windows XP memory image used by the "Memory triage" showcase
# into samples/benign/memory/ (git-ignored: 512 MB is too large for the repository).
#
# Image: win-xp-laptop-2005-06-25.img, a Windows XP SP2 laptop captured by NIST for
# the CFReDS project, now published by the Volatility Foundation as Volatility 3 test
# data (https://github.com/volatilityfoundation/volatility3-test-data, release v0.0.1).
# It is an ordinary laptop: no malware. Licence: Volatility Software License 1.0
# (https://www.volatilityfoundation.org/license/vsl-v1.0); we do not redistribute it,
# this script fetches it from the upstream release. See samples/README.md.
#
# Usage: scripts/get-memory-sample.sh     (needs curl, gzip and sha256sum)
set -euo pipefail
cd "$(dirname "$0")/../samples/benign"

url="https://github.com/volatilityfoundation/volatility3-test-data/releases/download/v0.0.1/win-xp-laptop-2005-06-25.img.gz"
gz_sha256="4cbdd5725adbb9505c8b3f4a51f0f042bac8dd53bf1dcc4b3bb7c71a6c8a74cd"
img_sha256="c4aeeb1b461378eef796944884d1d60adaa99cbae4d035923c144b08deee1e6e"
out="memory/win-xp-laptop-2005-06-25.img"

mkdir -p memory
if [[ -f "$out" ]] && echo "$img_sha256  $out" | sha256sum -c --status; then
  echo "Already here and verified: samples/benign/$out"
  exit 0
fi

tmp="$(mktemp memory/.download.XXXXXX)"
trap 'rm -f "$tmp" "$tmp.img"' EXIT
echo "Downloading $url (172 MB, 512 MB unpacked)"
curl -fL --retry 3 -o "$tmp" "$url"
echo "$gz_sha256  $tmp" | sha256sum -c --status || { echo "Checksum mismatch for the download" >&2; exit 1; }
gzip -dc "$tmp" > "$tmp.img"
echo "$img_sha256  $tmp.img" | sha256sum -c --status || { echo "Checksum mismatch for the image" >&2; exit 1; }
mv "$tmp.img" "$out"
echo "Saved samples/benign/$out ($(du -h "$out" | cut -f1)). Run it with the template 'TetraTrace: Memory triage'."
