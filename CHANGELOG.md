<!-- TetraTrace — b1tw1z:3 -->
# Changelog

## v1.0.1

- **Accessibility and keyboard**: a skip link on every page, one visible focus ring for keyboard
  users, labels for every control, WCAG AA contrast in light and dark, valid landmarks, headings
  and ARIA; Escape returns focus to the assistant or settings button. axe-core finds 0 violations on
  all 15 pages in both themes (251 affected elements before).
- **Assistant**: case briefings from the 3B model are no longer discarded for length; the prompt
  asks for at most 60 words and the guard trims long briefings instead of dropping them.
- **Docs**: the documents and the evaluation describe Qwen2.5 3B, ten templates and the current
  test counts (559 server, 688 interface, 103 worker).

## v1.0.0 — first release

TetraTrace turns OpenRelik into a complete, self-hosted forensic triage platform.

### Analysis
- 11 TetraTrace workers, one container each: Disk (The Sleuth Kit, auto analysis with deleted files,
  fragmentation and unallocated remnants), Memory (Volatility 3), Network (TShark), IDS (Suricata,
  ET Open), Malware (YARA + pefile), Antivirus (ClamAV), Logs (auth/syslog, Windows EVTX, web
  access), Email (.eml/.msg: SPF/DKIM/DMARC, spoofing, links, attachments), Documents (oletools,
  PDF active content), IOC extractor, Metadata (ExifTool).
- Every task reports SUCCESS/FAILED with a priority (INFO … CRITICAL); verdict stamps in the UI.
- 10 ready-made templates: disk, memory and network triage, phishing email, suspicious document,
  log review, disk deep dive, Windows artefacts (EZ Tools), strings and FLOSS, bulk_extractor.
- Optional upstream OpenRelik workers (Plaso, Extraction, Hayabusa, capa, FLOSS, EZ Tools,
  bulk_extractor, strings, grep) with `./start.sh` (skip with `--minimal`).

### Cases and evidence
- n8n-style canvas workflow editor, run guard and live progress, cancel and retry tasks.
- Admin tabs for workers (who answers, queues, active tasks), groups, templates and retention.
- PDF report per workflow with evidence and output hashes, time-zone aware (IST default).
- Case timeline from every dated line in the reports (list or swimlanes), chain of custody with
  re-hash verification, case export ZIP, read-only evidence shares analysed in place.
- Home dashboard: cases, flagged findings, running tasks, worker health, recent activity.

### Assistant
- Local model (Qwen2.5 3B via Ollama, offline, CPU) behind a floating chat: FAQ answers without a
  model, grounded case summaries, case questions from the findings, general security questions;
  streaming replies; every model answer labelled as possibly wrong. Skip with `--no-ai`.

### Accounts and security
- Roles admin, lead, analyst, auditor, viewer; registration with admin approval; admin page;
  audit log of sign-ins, changes, downloads, exports and verifications; sign-in lockout.
- Secrets generated per install; leaked upstream keys purged from history and rotated.
- Worker arguments restricted to allow-lists; HTML previews sanitised.

### Interface
- "Case file" design: landing page, FAQ, terms, API docs (`/api`, with your key filled in), 404
  and 500 pages, loading screen, top bar navigation, light and dark.
- API: 107 endpoints in 17 categories (`docs/ENDPOINTS.md`, `docs/API.md`).

### Quality
- Server, UI (with lint) and all worker test suites in CI; an end-to-end showcase of every template
  on benign and malicious sample sets; two interactive browser QA passes over every screen
  (141 test cases, 62 fixes) before this release.

### Install
- `install.sh` / `install.bat` check and install Docker or Podman; `start.sh` / `start.bat` run
  everything, create the admin and seed the templates.

Made by b1tw1z:3. Licence: WTFPL; OpenRelik-derived parts Apache-2.0 (see NOTICE).
