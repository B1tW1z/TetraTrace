<!-- TetraTrace — b1tw1z:3 -->
# Handoff

Everything someone taking over TetraTrace needs: what it is, where each part lives, how to run and
test it, the decisions already made, and what is left. Rules for changes: [CONTRIBUTING.md](../CONTRIBUTING.md).

## What it is

A self-hosted digital forensics platform built on the OpenRelik workflow engine. Investigators
upload evidence into a case, run a workflow of analysis workers (one container each), and read
prioritised findings, a PDF report per workflow, a case timeline and a chain-of-custody record.
A local language model (Qwen2.5 3B via Ollama) summarises cases and answers questions offline.

## Map of the repository

| Path | What |
|---|---|
| `workers/<name>/` | The 11 TetraTrace workers: disk, memory, network, suricata, malware, clamav, logs, email, documents, ioc, metadata. `src/tasks.py` + `tests/` + `Dockerfile` each. |
| `server/src/` | FastAPI server (OpenRelik plus TetraTrace). TetraTrace parts: `lib/platform_roles.py` (roles), `lib/login_lockout.py`, `lib/tetratrace_templates.py` (10 templates), `lib/pdf_report.py`, `lib/case_tools.py` (timeline, custody, export), `lib/assistant.py` (chat routing and guards), `lib/endpoint_catalog.py`, `lib/retention.py`, `lib/task_control.py`; routes in `api/v1/{admin_users,assistant,cases,endpoints,maintenance,storage}.py`. |
| `ui/src/` | Vue 3 + Vuetify. Public pages `views/{Landing,Faq,Terms,ApiDocs,NotFound,ServerError}.vue`; app pages `views/{Home,Folder,File,CaseTimeline,CaseCustody,Admin}.vue`; `components/{case,public,apidocs,WorkflowCanvas}/`, `AssistantChat.vue`, `HomeDashboard.vue`; top bar `layouts/default/`. |
| `deployment/Dockerfile/` | `docker-compose_latest.yml` (profiles `extra` = upstream workers, `ai` = Ollama), `config_latest.env`, `start.sh` (secrets, migrations, admin, templates, model), `e2e_test.py`, optional `docker-compose.evidence.yml` (read-only evidence share). |
| `install.*`, `start.*` | One-command install and start for Linux/macOS and Windows. |
| `samples/` | Harmless benign and malicious evidence sets (see `samples/README.md`); the clean memory image is downloaded by `scripts/get-memory-sample.sh`. |
| `scripts/` | `showcase.py` (run every sample through every template), `showcase-screens.mjs` (screenshots), `assistant-eval.py`, `gen-endpoints.py`, `get-memory-sample.sh`, `purge-secrets.sh`. |
| `docs/` | `API.md` (keys, curl, recipes), `ENDPOINTS.md` (generated), `assistant-evaluation.md`, `PRODUCT_CHECKLIST.md`, `HANDOFF.md`, `report-assets/`. |

Not in git: the academic documents (Synopsis, SRS, Report, IEEE paper), the design pickers and every
screenshot set live in `tetratrace-docs` (a zip copy is kept in the owner's Documents folder).

## Run it

`./install.sh` then `./start.sh` (Windows: `install.bat`, `start.bat`); the README has the
step-by-step version, including the admin password and adding accounts. The UI is on :8711 and the
API on :8710; `/api` in the UI documents the API with your own key filled in.

Development on NixOS (nothing installed globally) worked with `nix-shell -p nodejs_22 yarn` for the
UI, `nix-shell -p uv python312 file` for the server and workers (the server tests need libmagic on
`LD_LIBRARY_PATH`), and rootless `nix-shell -p podman podman-compose` for the stack.

## Decisions already made

- **Design "Case file"**: graphite/white, evidence-tag yellow, custody red, Fira Sans/Code, sharp
  corners, verdict stamps, top bar only. Pages were chosen from local HTML pickers: landing "Evidence
  board" with a live console, FAQ and Terms as search-first accordions, "Exhibit 404" and "Chain
  broken" error pages, a self-drawing tetrahedron loading screen, home dashboard, timeline as a
  dated list with a swimlane toggle.
- **Roles** admin, lead, analyst, auditor, viewer; self-registration needs admin approval (viewer).
- **Lockout** after 5 failed sign-ins in 15 minutes for 15 minutes, counted from the audit log.
- **Assistant**: greetings and FAQ offline; summaries grounded in task reports with the model
  only rewriting them (and only at HIGH or above); general questions answered by the model and
  labelled; app questions limited to FAQ entries. Model: Qwen2.5 3B (see `assistant-evaluation.md`).
- **Priorities** INFO 5 … CRITICAL 80; Flagged at HIGH; "no input files" is not a failure.
- **Evidence** is hashed on upload; custody verification re-hashes and is audited; the case export
  carries hashes, never the evidence itself.
- **Licence** WTFPL for TetraTrace's own work, Apache-2.0 for OpenRelik-derived parts.
- **Secrets** generated per install; leaked keys were purged from history and are rotated by start.

## Quality status

Server, UI and worker test suites run in CI on every push (all green at handoff). The showcase ran
every template on both sample sets: benign 30 tasks, 0 failed, nothing flagged; malicious 42 tasks,
0 failed, 2 CRITICAL and 9 HIGH. An interactive browser QA pass of every screen is recorded under
`tetratrace-docs/qa/`.

## What is left

- `docs/PRODUCT_CHECKLIST.md`: open items (fresh install on Windows, air-gapped install, keyboard
  pass, `yarn lint` in CI).
- `TODO.md`: engineering backlog (non-root worker images, structured worker output, more workers
  such as Zeek and enrichment, Linux memory triage).
- PR #1 on GitHub can only be removed by GitHub Support (the request text is in the owner's notes).
