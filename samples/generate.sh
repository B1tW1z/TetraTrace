#!/usr/bin/env bash
# Regenerate the TetraTrace sample trees benign/ and malicious/ (see README.md).
#
#   src/make_disks.sh     disk images: benign/disk/workstation.img, malicious/disk/web01-compromised.img
#   src/make_samples.py   PCAPs, emails, documents, logs and files for both trees; copies or
#                         downloads the third-party Office and EVTX test files
#   src/make_pcap.py      malicious/network/suspicious-traffic.pcap (called by make_samples.py)
#   src/benign_pe.c       malicious/files/benign-test.exe (only rebuilt when zig is installed)
#
# Everything is deterministic: running it twice gives the same bytes.
#
# Needs: python3 with scapy; for the disks e2fsprogs, util-linux, dosfstools, mtools, gawk
# (sleuthkit optional, for the self-check); zig (optional) for the test executable.
# On NixOS, everything at once:
#   nix-shell -p 'python3.withPackages (p: [ p.scapy ])' e2fsprogs util-linux dosfstools \
#     mtools sleuthkit gawk zig --run ./generate.sh
# Only the non-disk samples:
#   nix-shell -p 'python3.withPackages (p: [ p.scapy ])' --run 'python3 src/make_samples.py'
#
# make_samples.py options: --only network,email,documents,logs,files,thirdparty
#                          --third-party DIR (use already downloaded third-party files)
set -euo pipefail
cd "$(dirname "$0")"

# ---------------------------------------------------------------- disk images
if [ -f src/make_disks.sh ]; then
  echo "[disk] src/make_disks.sh"
  bash src/make_disks.sh
else
  echo "[disk] src/make_disks.sh not found, skipping the disk images"
fi

# ---------------------------------------------------------------- test executable
if command -v zig >/dev/null 2>&1; then
  echo "[files] compiling harmless Windows test binary: malicious/files/benign-test.exe"
  mkdir -p malicious/files
  zig cc -target x86_64-windows-gnu -O1 -s -o malicious/files/benign-test.exe src/benign_pe.c
  rm -f malicious/files/benign-test.pdb
  # The linker writes a content hash into the PE timestamp (shows as year 2050).
  # Set a fixed, realistic compile time instead: 2026-11-20 03:14:00 UTC.
  python3 - malicious/files/benign-test.exe <<'EOF'
import struct, sys
from datetime import datetime, timezone
path = sys.argv[1]
data = bytearray(open(path, "rb").read())
pe = struct.unpack_from("<I", data, 0x3C)[0]          # e_lfanew -> "PE\0\0"
stamp = int(datetime(2026, 11, 20, 3, 14, tzinfo=timezone.utc).timestamp())
struct.pack_into("<I", data, pe + 8, stamp)            # FILE_HEADER.TimeDateStamp
open(path, "wb").write(data)
EOF
else
  echo "[files] zig not found: keeping the committed malicious/files/benign-test.exe"
fi

# ---------------------------------------------------------------- everything else
python3 src/make_samples.py "$@"

# ---------------------------------------------------------------- memory
if [ ! -e benign/memory/win-xp-laptop-2005-06-25.img ]; then
  echo "[memory] no memory image (not in git): run ../scripts/get-memory-sample.sh (see README.md)."
fi

echo "done"
