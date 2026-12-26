# TetraTrace Log Analysis worker

Linux auth/syslog, Windows event logs (EVTX) and web access logs: brute force, logins after failures, new accounts, privilege use, services, log clearing, web attacks.

Queue: `tetratrace-worker-logs`. Development:

```bash
uv sync --group test && uv run --group test pytest
```
