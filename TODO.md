# TetraTrace to-do

Working list from the full review (2026-12-26). `[x]` done, `[ ]` open, `[~]` partly done.

## Security and broken behaviour
- [x] Remove committed session/JWT secrets from `deployment/Dockerfile/config/settings.toml`; `start.sh` generates them on first run (and rotates the leaked ones)
- [x] Postgres password generated on first run instead of the fixed `openrelik`
- [x] Leaked keys removed from git history (rewritten and force-pushed 2026-12-26); start scripts rotate them on old installs
- [x] Remove the stale `deployment/docker/` copy (its workers listened on `openrelik-worker-*` queues, so tasks never ran)
- [x] `start.sh`: changing `TETRATRACE_ADMIN_PASSWORD` on re-run updates the admin password
- [x] `start.sh`: use podman-compose when Docker Compose v2 is missing
- [x] `start.sh`: fix `tr | head` dying of SIGPIPE under `pipefail`
- [x] Disk worker: only known Sleuth Kit options are allowed
- [x] Memory worker: plugin arguments refuse file paths

## Workers
- [x] Every report states SUCCESS/FAILED, including config errors (bad YARA rules, unknown plugin, bad arguments)
- [x] Network: timeout, streamed fields pass, capped statistics; display filter also applied to the statistics
- [x] Network/malware: status line and error in every report
- [x] Every worker returns a `task_report` (summary + priority); UI stamps read Flagged / Failed from it
- [x] Memory: summary and verdict written even when `windows.info` or malfind fails
- [x] Disk: `istat` accepts NTFS addresses like `12-128-1`
- [x] Disk: `auto` mode as the default: per partition health, allocation, deleted files with metadata, fragmentation, unallocated remnants
- [x] Malware: PE indicators (packed sections, packer names, forged timestamps, few imports) and a combined assessment
- [x] Volatility symbol cache volume so symbols survive container rebuilds; ISF files can be copied in
- [ ] Shared report/run helpers across the four workers (needs build context `workers/` + a `common/` package)
- [ ] Non-root worker containers (needs a uid that can write the shared data volume; test with the full stack)
- [ ] Multi-stage worker images without build-essential in the final layer
- [ ] Structured sidecar output (JSON or SQLite) so the UI can show sortable tables
- [ ] Disk: extract files (icat/tsk_recover) as outputs that feed the malware worker
- [ ] Network: `tshark --export-objects` for HTTP/SMB files, fed to the malware worker

## More workers
- [x] Optional upstream workers behind `./start.sh --extras`: Plaso, Extraction, Hayabusa, EZ Tools, capa, FLOSS, bulk_extractor, strings, grep
- [x] Metadata (ExifTool) worker of our own, in every template (replaces the upstream ExifTool worker)
- [ ] Hashing service so the mediator stops hashing inline
- [x] New TetraTrace workers: IOC extractor (with CIRCL hashlookup), ClamAV, log analysis (Linux, EVTX, web), email/phishing, Office/PDF documents, Suricata IDS
- [ ] More workers: Zeek, VirusTotal/MalwareBazaar/MISP enrichment, RegRipper, ALEAPP/iLEAPP, Hindsight
- [ ] Memory: Linux triage once an ISF is supplied; carve executables from memory for the malware worker

## Workflows (n8n-style, end to end)
- [x] Node canvas is the default editor; n8n-style cards, icon tile per worker kind, dotted grid, status edges, stamps
- [x] Seven templates: disk triage, memory triage, network triage, phishing email (attachments chained into YARA, ClamAV, documents), suspicious document, log review, disk deep dive (extraction into every analyser, Hayabusa, capa, Plaso)
- [ ] Node palette grouped by stage (acquire, extract, analyse, timeline) instead of one flat task list
- [ ] Grid that pans with the canvas; minimap; keyboard shortcuts

## Assistant and case tools
- [x] Local assistant: Ollama + Qwen2.5 0.5B, FAQ offline, grounded case briefings (`docs/assistant-evaluation.md`)
- [x] Case timeline, chain-of-custody verification, case export ZIP, dashboard API
- [ ] Streaming assistant replies
- [ ] Timeline: parse structured worker output instead of report text once workers write JSON sidecars

## UI
- [x] Rename files, folders and workflows from visible pencils (file rename changes only the display name; hashes untouched)
- [x] Run buttons guard against double clicks (no duplicate runs or outputs) and show a spinner; live "X of Y tasks finished" progress on the canvas
- [x] PDF report per workflow (verdict, evidence hashes, tasks, findings, outputs with hashes, full reports appendix) next to Copy workflow
- [x] Time zone setting: IST default, UTC or local, under Settings > Time; PDFs follow it
- [ ] Show the running progress in the folder list too (not only inside the workflow)
- [ ] Report screenshots: render text reports at full height instead of a fixed frame
- [x] Case file rebrand: Evidence tag palette, Fira Sans + Fira Code, sharp corners, tetrahedron logo and favicon, two-panel sign-in
- [x] Verdict stamp on finished workflow tasks (tree view) and stamps on canvas nodes
- [ ] Self-host Fira fonts so air-gapped labs don't fall back to system fonts
- [ ] Rename leftover `openrelik-*` localStorage keys (needs a migration so saved settings survive)
- [ ] Fix pre-existing lint errors so `yarn lint` can run in CI

## Accounts and RBAC
- [x] Server image built from `server/` (and the mediator from the same image)
- [x] Platform roles admin / lead / analyst / auditor / viewer; read-only roles enforced on every write API
- [x] Self-registration ("Create account") with admin approval and a configurable default role
- [x] Admin page: approve, change role, disable, reset password, create users
- [x] Audit log of sign-ins, registrations, changes and evidence downloads, with its own tab
- [x] `admin.py set-role` and `create-user --role`
- [ ] Invite links and password reset by email
- [ ] Hide upload/run buttons for read-only roles (the server already refuses them)
- [ ] Audit file *views* in the UI (today only downloads and changes are logged)
- [ ] Document OIDC (Keycloak/Authentik) setup for single sign-on, mapping IdP groups to roles

## Install and start
- [x] `install.sh` / `install.bat`: check dependencies, ask y/n before installing each
- [x] `start.sh` / `start.bat`: start everything (with the upstream workers; `--minimal` without)
- [ ] Signed release bundles (images pushed to GHCR) so a start does not need to build

## Samples and showcase
- [x] samples/benign and samples/malicious with rich disk images, PCAPs, emails, documents, logs and files
- [x] scripts/showcase.py + showcase-screens.mjs: run every sample set, save reports, PDFs and dark-mode screenshots

## CI and repo
- [x] CI: UI unit tests, start.sh syntax, compose validation, no-secrets check; stop building the unused vendored `server/`
- [x] `e2e_test.py` uses the real sample names, streams uploads and doesn't write into `samples/`
- [x] Remove Volatility 2 `memory_profiles/`
- [x] WTFPL for TetraTrace's own work, NOTICE for the Apache-2.0 OpenRelik parts
- [ ] Ask GitHub support to purge cached views of the old commits (PR #1 still references them); the keys are rotated, so this is housekeeping
- [ ] Run `e2e_test.py` in CI against the full compose stack
- [ ] Move sample binaries to Git LFS or generate them in CI
