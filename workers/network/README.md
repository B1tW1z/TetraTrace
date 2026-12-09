# TetraTrace Network Analysis Worker

Celery worker for TetraTrace that runs **TShark** on files from a workflow.
Task: `tetratrace-worker-network.tasks.analyze` (queue `tetratrace-worker-network`).

## Configuration

| Field | Description |
|-------|-------------|
| TShark Display Filter | Optional, e.g. `dns` or `tcp.port==80` |

## Output

A threat assessment: protocol hierarchy, IP conversations and heuristic findings (port scans, NXDOMAIN bursts, FTP/Telnet/HTTP cleartext) with an overall risk level.

## Development

```bash
uv sync --group test
uv run --group test pytest
# Run against a local Redis:
REDIS_URL=redis://localhost:6379/0 uv run celery --app=src.app worker --loglevel=INFO -Q tetratrace-worker-network
```

The worker is built and started by `deployment/Dockerfile/docker-compose_latest.yml`.
