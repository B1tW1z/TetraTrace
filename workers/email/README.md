# TetraTrace Email Analysis worker

Email files (.eml, .msg): sender authentication (SPF, DKIM, DMARC), spoofing, relay path, links and attachments, with attachments extracted for other workers.

Queue: `tetratrace-worker-email`. Development:

```bash
uv sync --group test && uv run --group test pytest
```
