# TetraTrace IOC Extractor worker

Extract IPs, domains, URLs, emails, hashes, Bitcoin addresses, Windows paths and registry keys from any file, defanged, with a CSV.

Queue: `tetratrace-worker-ioc`. Development:

```bash
uv sync --group test && uv run --group test pytest
```
