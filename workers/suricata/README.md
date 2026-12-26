# TetraTrace Suricata IDS worker

Run Suricata with the ET Open rules on packet captures and report alerts by severity, plus protocol and flow statistics.

Queue: `tetratrace-worker-suricata`. Development:

```bash
uv sync --group test && uv run --group test pytest
```
