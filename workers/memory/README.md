# TetraTrace Memory Analysis Worker

Celery worker for TetraTrace that runs **Volatility 3** on files from a workflow.
Task: `tetratrace-worker-memory.tasks.analyze` (queue `tetratrace-worker-memory`).

## Configuration

| Field | Description |
|-------|-------------|
| Volatility Plugin | **Blank (default): full Windows triage.** Or one or more plugins separated by commas, e.g. `windows.pslist.PsList, windows.malfind.Malfind`. Case-insensitive. |
| Plugin Arguments | Optional, e.g. `--pid 1234`. Only used when a single plugin is selected. |

### Triage

With the plugin field blank (or set to `triage`), one task runs `windows.info.Info`, then
`windows.pstree.PsTree`, `windows.cmdline.CmdLine` and `windows.malfind.Malfind` in
parallel, plus `windows.netscan.NetScan` on Vista and later (it does not support XP). If
`windows.info.Info` can't identify a Windows image, triage stops there and reports why.

## Output

Triage writes a **triage summary** (OS, capture time, process count, processes with
injected executable code, and a verdict) plus one full report per plugin. A single plugin
writes one report with the resolved plugin name, Volatility output, exit code and any
errors. Windows symbols are downloaded automatically on first use, so the worker needs internet access.

## Development

```bash
uv sync --group test
uv run --group test pytest
# Run against a local Redis:
REDIS_URL=redis://localhost:6379/0 uv run celery --app=src.app worker --loglevel=INFO -Q tetratrace-worker-memory
```

The worker is built and started by `deployment/Dockerfile/docker-compose_latest.yml`.
