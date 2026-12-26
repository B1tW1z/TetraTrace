# TetraTrace ClamAV Scan worker

Scan files with the ClamAV antivirus engine and its signature database (updated with freshclam).

Queue: `tetratrace-worker-clamav`. Development:

```bash
uv sync --group test && uv run --group test pytest
```
