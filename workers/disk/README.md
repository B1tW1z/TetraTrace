# TetraTrace Disk Analysis Worker

Celery worker for TetraTrace that runs **The Sleuth Kit** on files from a workflow.
Task: `tetratrace-worker-disk.tasks.analyze` (queue `tetratrace-worker-disk`).

## Configuration

| Field | Description |
|-------|-------------|
| Sleuth Kit Command | One of `fsstat` (default), `fls`, `mmls`, `istat`, `ils`, `img_stat` |
| Arguments | Extra arguments, e.g. `-r -p` (fls), `-o 2048` (partition offset), `2` (inode for istat) |

## Output

A text report with the command, exit status, Sleuth Kit output and any errors.

## Development

```bash
uv sync --group test
uv run --group test pytest
# Run against a local Redis:
REDIS_URL=redis://localhost:6379/0 uv run celery --app=src.app worker --loglevel=INFO -Q tetratrace-worker-disk
```

The worker is built and started by `deployment/Dockerfile/docker-compose_latest.yml`.
