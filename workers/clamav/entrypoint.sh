#!/bin/sh
# Update the ClamAV signatures, then start the worker (or whatever command was given).
# A failed update (no internet) is fine as long as an older database exists.
if [ -z "$(ls -A /var/lib/clamav 2>/dev/null)" ] || [ "${FRESHCLAM_ON_START:-1}" = "1" ]; then
  echo "Updating ClamAV signatures (freshclam)..."
  freshclam --stdout --foreground || echo "freshclam failed; using the existing database if there is one."
fi
if [ -z "$(ls /var/lib/clamav/*.c[vl]d 2>/dev/null)" ]; then
  echo "WARNING: no ClamAV database yet. Scans will report FAILED until freshclam succeeds."
fi
exec "$@"
