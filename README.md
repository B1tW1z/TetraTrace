# TetraTrace

TetraTrace is a digital forensics and investigation platform built on the OpenRelik
workflow engine. Investigators upload evidence through one web UI, build a workflow (or
pick a ready-made one), and eleven TetraTrace workers analyse it and return reports with a
verdict, chained so one worker's output feeds the next.

| Worker | Tool | Input | Finds |
|--------|------|-------|-------|
| Disk | The Sleuth Kit | Disk and filesystem images | Partitions, filesystem health, allocation, deleted files, fragmentation, remnants in unallocated space |
| Network | TShark | PCAP / PCAPNG | Protocol and conversation statistics, port scans, NXDOMAIN bursts, cleartext protocols |
| Memory | Volatility 3 | RAM images | Windows triage with a verdict: processes, command lines, injected code, connections |
| Malware | YARA + pefile | Any file | Rule matches, PE metadata, packing and forged-timestamp indicators |
| ClamAV | ClamAV | Any file | Antivirus signature matches (signatures refreshed with freshclam) |
| IOC extractor | TetraTrace patterns | Any file | IPs, domains (also DNS on the wire), URLs, emails, hashes, Bitcoin, paths, registry keys, defanged, with a CSV |
| Logs | python-evtx + rules | auth.log, syslog, EVTX, web access logs | Brute force, logins after it, new accounts, privilege changes, services, log clearing, web attacks |
| Email | Python email + extract-msg | .eml, .msg | SPF/DKIM/DMARC, spoofing, relay path, deceptive links, risky attachments (extracted for the next workers) |
| Documents | oletools + PDF scanner | Office files, RTF, PDF | VBA and auto-exec, XLM, DDE, remote templates, PDF JavaScript, OpenAction, Launch, embedded files |
| Suricata | Suricata + ET Open | PCAP | IDS alerts by severity, DNS, HTTP and TLS metadata, eve.json |
| Metadata | ExifTool | Any file | Authors, software, every date, GPS, camera/device, document properties; type-vs-extension mismatches, forged PDF producers, remote templates |

Each worker's queue is `tetratrace-worker-<name>`. `./start.sh` also starts nine optional
upstream OpenRelik workers (Plaso, Extraction, Hayabusa, capa, ...; see [More workers](#more-workers)).

## Architecture

- **UI** (`ui/`, built locally): Vue 3 frontend at http://localhost:8711
- **Server** (`server/`, built locally): FastAPI backend at http://localhost:8710. The
  OpenRelik server plus TetraTrace roles, self-registration, audit log and workflow templates
- **Mediator** (same image as the server): tracks Celery task state and writes results to the database
- **Redis**: Celery message broker. **PostgreSQL**: application data
- **Prometheus + metrics exporter**: task metrics
- **Workers** (`workers/`, built locally): one container per forensic tool

The server discovers workers via Celery and routes each task to the queue named by the
prefix of its task name (e.g. `tetratrace-worker-disk.tasks.analyze` goes to
`tetratrace-worker-disk`).

## Quick start

| | Linux / macOS | Windows |
|---|---|---|
| 1. Check and install dependencies | `./install.sh` | `install.bat` |
| 2. Start everything | `./start.sh` | `start.bat` |

### How to run, step by step

1. **Get the code**: `git clone https://github.com/B1tW1z/TetraTrace && cd TetraTrace`.
2. **Install what is missing**: `./install.sh` (Windows: `install.bat`). It only asks before
   installing a container engine and curl; `./install.sh --check` just reports.
3. **Start**: `./start.sh` (Windows: `start.bat`). The first run downloads and builds the
   images (allow 15-30 minutes and about 15 GB; `--minimal --no-ai` needs far less), then
   prints a line like `Created user 'admin' with password: Xy7...`. **Copy that password**:
   it is shown only once. To choose it yourself: `TETRATRACE_ADMIN_PASSWORD='choose-one' ./start.sh`.
4. **Sign in**: open http://localhost:8711, choose **Sign in**, user `admin` and the
   password from step 3. Signed-out visitors see the landing page, FAQ and terms first.
5. **Lost the admin password?** Run `TETRATRACE_ADMIN_PASSWORD='new-one' ./start.sh` again,
   or `docker exec tetratrace-server python admin.py change-password admin --password 'new-one'`.
6. **Add the team** (any of these):
   - they press **Create an account** on the sign-in page; you approve them under
     profile menu > **Admin** > Users and pick a role (they start as `viewer`);
   - you create them under **Admin** > Users > **Create user**;
   - from the command line: `docker exec -it tetratrace-server python admin.py create-user alice --role analyst`
     (prompts for a password), then `admin.py set-role alice lead` to change it later and
     `admin.py list-users` to see everyone. See [Accounts and roles](#accounts-and-roles).
7. **First analysis**: **New case**, upload evidence (or the files in `samples/`), select
   it, **Analyse with a template**, **Run**. Open the workflow for findings and the PDF
   report; the case's **Timeline** and **Chain of custody** tabs cover the whole case.
8. **Scripts and the API**: create an API key under profile menu > **API keys**, then follow
   http://localhost:8711/api (or [docs/API.md](docs/API.md)) for the curl setup.
9. **Stop / start again / update**: `docker compose` (or `podman-compose`) `stop` in
   `deployment/Dockerfile` with the same `--env-file` and `-f` options, or just stop the
   containers; `./start.sh` starts them again. After `git pull`, run `./start.sh --rebuild`.

| Address | What |
|---|---|
| http://localhost:8711 | Web interface (landing page, sign-in, the app, `/api` docs) |
| http://localhost:8710 | API server (`/api/v1/...`, `/api/v1/openapi.json`) |

`install.sh` checks for a container engine (Docker with Compose v2, or Podman with
podman-compose) and curl, and asks y/n before installing each missing one with your
package manager (apt, dnf, zypper, pacman, apk or Homebrew; on NixOS it prints the
configuration to add). `install.bat` does the same with winget and Docker Desktop.
`./install.sh --check` only reports.

`start.sh` / `start.bat` start **everything**, including the optional upstream workers
(see [More workers](#more-workers)) and the local AI model (see [Assistant](#assistant));
add `--minimal` (`-Minimal` on Windows) to skip the upstream workers and `--no-ai` (`-NoAI`)
to skip the model (Ollama image and Qwen2.5 3B, about 7 GB).
The first run prints the generated `admin` password; choose one with
`TETRATRACE_ADMIN_PASSWORD='choose-one' ./start.sh`. Then open http://localhost:8711.

The top-level scripts call `deployment/Dockerfile/start.sh`, which you can also run
directly (`--extras` adds the upstream workers there).

`start.sh` starts every container (building the UI and worker images only the first
time), runs the database migrations, creates the `admin` user and adds the ready-made
workflow templates. It is safe to re-run:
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

## Accounts and roles

Sign in as `admin` and open **Admin** from the profile menu (top right).

- **Create account**: the sign-in page offers it. New accounts get the `viewer` role and
  stay inactive until an admin approves them under Admin > Users (pending accounts are
  listed first). Configure it in `config/settings.toml` under `[auth.registration]`:
  `enabled`, `require_approval` and `default_role` (never admin).
- **Roles** apply across TetraTrace; folder sharing (Owner / Editor / Viewer) still
  decides which cases someone can see.

  | Role | Can |
  |------|-----|
  | admin | Everything, including users and the audit log |
  | lead | Analyst rights plus reading the audit log |
  | analyst | Create cases, upload evidence, build and run workflows (default for admin-created users) |
  | auditor | Read-only access to shared cases, plus the audit log |
  | viewer | Read-only access to shared cases (default for self-registered users) |

- **Audit log** (Admin > Audit log): sign-ins (also failed ones), registrations, every
  change made through the API and every evidence download, with user, time, address and
  result. Readable by admins, leads and auditors.
- From the command line: `docker exec tetratrace-server python admin.py set-role alice analyst --activate`,
  or `create-user bob --role auditor`.

The server is built from `server/`, which adds a database migration (roles and the audit
log). Fresh installs get it from `start.sh`. An install whose database was already
migrated by a newer upstream OpenRelik image than the code in `server/` cannot go back.

## Ready-made workflows

`start.sh` adds these templates. Select the evidence, open the **Create workflow** menu and pick one under **Templates**.
Each one runs several workers on the same evidence, and the deep dive chains them: the
output of one step is the input of the next.

| Template | Steps |
|----------|-------|
| Disk image triage | Partitions, filesystems, deleted files, unallocated space, health (auto) + YARA, ClamAV and IOC scans of the image |
| Memory triage | Windows triage with verdict + YARA and IOC scans of raw memory |
| Network triage | TShark assessment + DNS and cleartext passes + Suricata IDS + IOCs |
| Phishing email | Email checks, then YARA + ClamAV + document analysis on the extracted attachments; IOCs |
| Suspicious document | Office/PDF active content + YARA + ClamAV + IOCs |
| Log review | Log rules (Linux, Windows EVTX, web) + IOCs |
| Disk deep dive (extras) | Partitions; Extraction (logs, executables, documents, email), then Hayabusa, capa and every TetraTrace analyser on them; Plaso super-timeline |
| Windows artefacts with EZ Tools (extras) | Extraction pulls the SYSTEM hive, `.lnk` files and Recycle Bin `$I` files out of a Windows image; AppCompatCacheParser (Shimcache), LECmd and RBCmd parse them to CSV |
| Strings and FLOSS (extras) | For executables: strings (ASCII and UTF-16), FLOSS (stack and decoded strings), capa, YARA and PE checks, IOCs |
| bulk_extractor (extras) | bulk_extractor carves e-mail addresses, URLs, domains, card numbers, packets and more from a disk or memory image; the IOC extractor then runs on its feature files |

Every template also runs the metadata worker (ExifTool) on the evidence. The `(extras)`
templates need the upstream workers (the default `start.sh`, or `--extras`). If they
were not running, run `start.sh` again later and the templates are added then (or
`docker exec tetratrace-server python admin.py seed-templates`). An EZ Tools step that
finds nothing to parse (e.g. a Linux image, or no Recycle Bin files) ends as failed with
"No input files provided"; the other steps are unaffected.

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
- **Cancel and retry** (API; Editor or Owner on the folder):
  `POST /api/v1/folders/{folder}/workflows/{workflow}/tasks/{task}/cancel` stops a pending
  or running task (the worker process is terminated) together with the tasks waiting for
  its output, and marks them REVOKED ("Cancelled by ..."). `.../tasks/{task}/retry` runs a
  failed or cancelled task and the steps below it again with the same settings and the
  same input; the earlier attempt stays in the workflow for the record. Retry needs the
  parent step to have succeeded and works for workflows run with this version or later.

## Reports, renaming and time zones

- **PDF report**: every workflow has **Download PDF report** next to **Copy workflow**:
  overall verdict, case and workflow details, the evidence with MD5/SHA1/SHA256, every
  task with status, runtime, priority and summary, the findings per task, the files each
  task produced with their hashes, and the full text reports as an appendix.
- **Rename**: the pencil on a file or folder row renames it (files keep their stored
  content and hashes; only the shown name changes). Folder and workflow titles have one too.
- **Running feedback**: a workflow shows "Running: X of Y tasks finished" while it runs, and
  the Run button ignores repeat clicks.
- **Time zone**: times show in IST by default. Switch to UTC or your computer's zone under
  Settings > Time (gear icon, top right); PDF reports use the same zone.

## Case timeline, chain of custody and export

Each case folder has three more views:

- **Timeline**: every dated line in the workers' reports (log entries, email dates, IDS
  alerts, deleted-file times, document metadata, ...) merged with the evidence uploads,
  oldest first, filterable by source and severity. Syslog dates have no year; those are
  marked approximate. API: `GET /api/v1/cases/{id}/timeline`.
- **Chain of custody**: every file with MD5/SHA1/SHA256, where it came from (upload or
  which task produced it) and who added it, plus the audit-log entries that touched the
  case. **Verify evidence** re-hashes every file on disk against the hashes recorded when it
  arrived and writes the result to the audit log (`evidence.verify`).
- **Export case ZIP**: custody record (JSON and CSV), timeline CSV, evidence hashes, every
  text report and a PDF per workflow. Evidence files themselves are not included.

The home page shows a dashboard of your cases: flagged findings, running and failed tasks,
recent activity and which workers are answering.

## Assistant

The yellow button at the bottom right of every page opens the case assistant:

- Greetings and the built-in FAQ (the same answers as the public FAQ page) are answered
  instantly without a model.
- **Summarise this case** builds a list of findings from the task reports of the case you
  have open. When something is HIGH or above, a local model (Qwen2.5 3B, served by
  Ollama in the stack, CPU only, offline) writes a two-to-three-sentence briefing on top,
  labelled as possibly wrong; below HIGH the summary is written without the model.
- Questions about the open case ("which hosts are involved?") are answered from its findings.
- General security questions ("what is kerberoasting?") get an answer from the model's own
  knowledge, labelled as possibly wrong; answers stream in as they are written.
- Questions about using TetraTrace with no FAQ entry are answered only from the closest FAQ
  entries, so the assistant cannot invent menus or features.

The same model turns on the file summaries, file chat and workflow naming under
Settings > AI. On a slow machine use the smaller model with `TETRATRACE_AI_MODEL=qwen2.5:0.5b ./start.sh`
(about twice as fast, but right on only 3 of 15 general questions against about 10 for 3B); see
`docs/assistant-evaluation.md` for measurements.
Nothing is sent outside the machine.

## Showcase

`scripts/showcase.py` runs every file in `samples/benign` and `samples/malicious` through the
matching workflows and saves all reports; `scripts/showcase-screens.mjs` then takes dark-mode
screenshots of the case, each workflow and each report (see the scripts for usage).

## More workers

`./start.sh --extras` also starts ready-made OpenRelik workers from the upstream project
(images are pulled on first use, several GB in total):

| Worker | What it adds |
|--------|--------------|
| Plaso | Super-timeline of everything with a timestamp (log2timeline / psort) |
| Extraction | Pulls artifacts out of disk images and archives, to feed the other workers |
| Hayabusa | Sigma-based detections and timeline from Windows event logs (EVTX) |
| EZ Tools | Eric Zimmerman's AppCompatCacheParser (Shimcache), LECmd (LNK) and RBCmd (Recycle Bin) |
| capa | What a binary can do, mapped to MITRE ATT&CK |
| FLOSS | Strings, including deobfuscated and stack strings, from binaries |
| bulk_extractor | Emails, URLs, credit card numbers and more from any data |
| strings, grep | Plain strings and pattern search |

Chain them in one workflow, for example: disk image, then Extraction, then Hayabusa on
the event logs and the TetraTrace malware worker on the extracted executables. The
`(extras)` templates above do this for common cases. Hayabusa's HTML report opens as a
rendered page in the file view (sanitised, no scripts, in a sandboxed frame), set by
`allowed_data_types_preview` in `config/settings.toml`.

### Workers and queues

The API already reports on the Celery workers (any signed-in user; an Admin tab in the UI
is planned):

| Endpoint (`/api/v1/taskqueue/...`) | Returns |
|-------------------------------------|---------|
| `GET tasks/registered` | Every task the running workers offer, with its config form |
| `GET workers/ping/` | Which workers answer right now |
| `GET workers/stats/` | Per-worker pool size, processed tasks, uptime |
| `GET tasks/active/`, `tasks/scheduled/`, `tasks/reserved/`, `tasks/revoked/` | What each worker is running, waiting on or refusing |
| `GET workers/configurations/`, `workers/reports/`, `queues/active/` | Worker settings, versions and the queues they listen on |

Files that are SQLite or DuckDB databases (Plaso's `.plaso` storage files, uploaded browser
history such as Chrome `History` or Firefox `places.sqlite`, Windows app databases) get a
**SQL** tab in the file view: run read-only queries, see the schema, or let the local
model draft a query (`POST /api/v1/files/{id}/sql/query`, `GET .../sql/schemas`).

## Analyse evidence in place (read-only share)

Large images do not have to be uploaded: TetraTrace can read them from a directory you
mount read-only, and nothing is copied into `data/` or written to the share.

1. Put the evidence in `deployment/Dockerfile/evidence-ro/` (git-ignored), or point
   `TETRATRACE_EVIDENCE_DIR` at an existing directory or network mount:
   `TETRATRACE_EVIDENCE_DIR=/mnt/cases ./start.sh --rebuild`.
2. When that variable is set or `evidence-ro/` exists, `start.sh` adds
   `docker-compose.evidence.yml`, which mounts the directory at `/mnt/evidence:ro` in the
   server, the mediator and every worker, and adds this storage provider to
   `config/settings.toml` (the commented `read_only_storage` example there is the same idea):

   ```toml
   [server.storage.providers.evidence]
   display_name = "Evidence share (read-only)"
   path = "/mnt/evidence"
   mode = "ro"
   ```

   Use `--rebuild` (or restart the stack) the first time so every container gets the mount.
   The mount has no SELinux relabel (`:z`), so the share is not touched; on SELinux hosts
   label it yourself (`chcon -R -t container_file_t DIR`).
3. Add files from it to a case folder (Editor or Owner on the folder; a UI picker is
   planned):

   ```bash
   H="x-openrelik-access-token: $TOKEN"   # access token from your API key, see docs/API.md
   curl -s -H "$H" localhost:8710/api/v1/storage/providers
   curl -s -H "$H" "localhost:8710/api/v1/storage/providers/evidence/files?path=case-42"
   curl -s -H "$H" -H 'content-type: application/json' \
     -d '{"folder_id": 12, "paths": ["case-42/disk.E01"]}' \
     localhost:8710/api/v1/storage/providers/evidence/import
   ```

   Each file becomes a normal file in the folder (size, type and hashes are recorded) whose
   `storage_provider`/`storage_key` point at the original. Workflows, the file view and
   downloads read it from the share. Deleting it, or purging deleted files, only removes the
   reference, never the original. Paths outside the share (`..`, symlinks out) are refused.
   Do not pick the evidence provider as a folder's storage: uploads cannot be written there.

## Maintenance (retention)

Deleted files keep their content on disk until they are purged. Admins can do that from the
API (each call is in the audit log as `admin.change`) or the CLI; both use the same code
and both default to a dry run in the API:

```bash
curl -s -H "$H" -H 'content-type: application/json' -d '{"retention": "30D", "dry_run": true}' \
  localhost:8710/api/v1/maintenance/purge-deleted-files
# {"dry_run": true, "matched_files": 12, "matched_bytes": 734003200, "purged_files": 0, "freed_bytes": 0, ...}
curl -s -H "$H" -H 'content-type: application/json' -d '{"dry_run": true}' \
  localhost:8710/api/v1/maintenance/soft-delete-empty-folders
docker exec -it tetratrace-server python admin.py purge-deleted-files --older-than 30D
docker exec -it tetratrace-server python admin.py soft-delete-empty-folders --dry-run
```

`retention` is `<number><unit>` with m (minutes), h, D/d, W/w, M (30 days) or Y; leave it
out for no age limit. Send `"dry_run": false` to act.

## Troubleshooting

```bash
docker ps --filter name=tetratrace          # all containers should be Up
docker logs -f tetratrace-worker-memory     # worker logs
curl -s localhost:8710/api/v1/taskqueue/tasks/registered   # needs a login/API key
```

## License

TetraTrace's own work is under the WTFPL (see `LICENSE`). It is built on OpenRelik, whose
files keep their Apache 2.0 license: see `NOTICE`.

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
