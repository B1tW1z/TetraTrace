# TetraTrace

TetraTrace is a digital forensics and investigation platform built on the OpenRelik
workflow engine. Investigators upload evidence through one web UI, build a workflow,
and four dedicated workers analyse it and return text reports.

| Worker | Tool | Input | Container / queue |
|--------|------|-------|-------------------|
| Disk Analysis | The Sleuth Kit (`fsstat`, `fls`, `mmls`, `istat`, `ils`, `img_stat`) | Disk / filesystem images | `tetratrace-worker-disk` |
| Network Analysis | TShark | PCAP / PCAPNG | `tetratrace-worker-network` |
| Memory Analysis | Volatility 3 | RAM dumps (`.raw`, `.vmem`, `.mem`, ...) | `tetratrace-worker-memory` |
| Malware Analysis | YARA + pefile | Any file | `tetratrace-worker-malware` |

## Architecture

- **UI** (`ui/`, built locally): Vue 3 frontend at http://localhost:8711
- **Server**: FastAPI backend at http://localhost:8710 (upstream `openrelik-server` image)
- **Mediator**: tracks Celery task state and writes results to the database
- **Redis**: Celery message broker. **PostgreSQL**: application data
- **Prometheus + metrics exporter**: task metrics
- **Workers** (`workers/`, built locally): one container per forensic tool

The server discovers workers via Celery and routes each task to the queue named by the
prefix of its task name (e.g. `tetratrace-worker-disk.tasks.analyze` goes to
`tetratrace-worker-disk`).

## Quick start

Requires Docker with Compose v2 (Podman with podman-compose also works).

```bash
cd deployment/Dockerfile
./start.sh                                   # prints a generated admin password
# or choose the password:
TETRATRACE_ADMIN_PASSWORD='choose-one' ./start.sh
```

`start.sh` starts every container (building the UI and worker images only the first
time), runs the database migrations and creates the `admin` user. It is safe to re-run:
running containers are left alone and stopped ones are started, and setting
`TETRATRACE_ADMIN_PASSWORD` again changes the admin password. Then open
http://localhost:8711 and log in as `admin`.

On first run `start.sh` also generates the secrets: the Postgres password in
`secrets.env` and the session and JWT signing keys in `config/settings.toml` (made from
`config/settings.toml.template`). Both files are git-ignored and readable only by you;
keep them private. It uses Docker Compose v2 if present, otherwise `podman-compose`.

After changing code in `ui/` or `workers/`, rebuild and recreate the containers with:

```bash
./start.sh --rebuild
```

Manual equivalent (run `./start.sh` once first: it generates `secrets.env` and
`config/settings.toml`):

```bash
cd deployment/Dockerfile
set -a; . ./secrets.env; set +a   # load POSTGRES_PASSWORD
docker compose --env-file config_latest.env -f docker-compose_latest.yml up -d --build
docker exec tetratrace-server bash -c "cd /app/openrelik/datastores/sql && alembic upgrade head"
docker exec tetratrace-server python admin.py create-user admin --password '...' --admin
```

## Running an analysis

1. Create a folder and upload evidence.
2. Select the file and choose **Create workflow**, then add a TetraTrace task.
3. Optionally click the gear icon on the task card to configure it (Sleuth Kit command,
   TShark display filter, Volatility plugin, or custom YARA rules), then run it. A
   workflow can hold several tasks: click the file's **+** again to add more, and they
   run in parallel.
4. Open the generated report in the workflow output.

Notes:
- **Memory**: with the plugin field blank, one task runs a full Windows triage (info,
  process tree, command lines, malfind, plus netscan on Vista and later) and writes a
  summary report with a verdict (SUSPICIOUS, clean, or INCOMPLETE when malfind could not
  run). Plugin names are case-insensitive (`windows.info.info` resolves to
  `windows.info.Info`). Plugin arguments accept options and plain values such as
  `--pid 1234`; file paths are refused. Windows symbol tables download on first use, so
  the worker needs internet access; they are kept in the `vol3-symbols` volume and
  survive rebuilds. Linux and macOS images need a matching ISF symbol file: copy it in
  with `docker cp linux.json.xz tetratrace-worker-memory:/var/lib/tetratrace/vol3-symbols/linux/`.
- **Disk**: the default `auto` command reads the partition table with `mmls` and runs
  `fsstat` on every partition (or on the image itself when it has no partition table).
  The other Sleuth Kit commands take their usual options, e.g. `-o 2048` for a
  partition offset; for `istat` end the arguments with the inode address (`12` or NTFS
  `12-128-1`). Only known options are accepted, so arguments cannot name other files.
- **Malware**: YARA matches and PE checks (packed sections, forged timestamps, very few
  imports) are weighed into one assessment. Custom rules without a `severity` meta count
  as high priority; two medium signals together are raised to high.
- Every report states SUCCESS/FAILED and includes the tool's error output, so a failed
  run never leaves a silently empty artifact. Invalid configuration (an unknown plugin,
  broken YARA rules, refused arguments) also produces a FAILED report.
- Each task also returns a summary with a priority. The workflow view shows it, and the
  task's stamp reads **Flagged** for high-priority findings and **Failed** when the tool
  failed.

## More workers

`./start.sh --extras` also starts ready-made OpenRelik workers from the upstream project
(images are pulled on first use, several GB in total):

| Worker | What it adds |
|--------|--------------|
| Plaso | Super-timeline of everything with a timestamp (log2timeline / psort) |
| Extraction | Pulls artifacts out of disk images and archives, to feed the other workers |
| Hayabusa | Sigma-based detections and timeline from Windows event logs (EVTX) |
| EZ Tools | Eric Zimmerman's parsers: registry, prefetch, LNK, jump lists, MFT |
| capa | What a binary can do, mapped to MITRE ATT&CK |
| FLOSS | Strings, including deobfuscated and stack strings, from binaries |
| bulk_extractor | Emails, URLs, credit card numbers and more from any data |
| ExifTool | File metadata |
| strings, grep | Plain strings and pattern search |

Chain them in one workflow, for example: disk image, then Extraction, then Hayabusa on
the event logs and the TetraTrace malware worker on the extracted executables.

## Troubleshooting

```bash
docker ps --filter name=tetratrace          # all containers should be Up
docker logs -f tetratrace-worker-memory     # worker logs
curl -s localhost:8710/api/v1/taskqueue/tasks/registered   # needs a login/API key
```

## Development

Each worker is a standalone uv project:

```bash
cd workers/malware
uv sync --group test && uv run --group test pytest
```

After changing a worker, rebuild just that service (`--force-recreate` is needed with
podman-compose, which otherwise keeps the old container running):

```bash
cd deployment/Dockerfile
docker compose --env-file config_latest.env -f docker-compose_latest.yml up -d --build --force-recreate tetratrace-worker-malware
```
