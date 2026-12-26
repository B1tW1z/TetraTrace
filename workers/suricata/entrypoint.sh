#!/bin/sh
# Fetch or refresh the Suricata rules (ET Open), then start the worker.
# Without internet an existing rule set is reused; with none, scans report FAILED.
RULES=/var/lib/suricata/rules/suricata.rules
if [ ! -s "$RULES" ] || [ "${SURICATA_UPDATE_ON_START:-1}" = "1" ]; then
  echo "Updating Suricata rules (suricata-update, ET Open)..."
  suricata-update --no-test --no-reload -q || echo "suricata-update failed; using the existing rules if there are any."
fi
[ -s "$RULES" ] || echo "WARNING: no Suricata rules yet at $RULES."
exec "$@"
