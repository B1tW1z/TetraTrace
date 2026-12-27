<!-- TetraTrace — b1tw1z:3 -->
# Product checklist

What has to be true before calling a TetraTrace build done. `[x]` checked with the evidence
named, `[ ]` open, `[~]` partly. Tick an item only with its proof (test, run, screenshot).
The engineering backlog lives in [TODO.md](../TODO.md).

## Install and start
- [x] `install.sh` / `install.bat` find or install Docker (Compose v2) or Podman, `--check` only reports
- [x] `start.sh` / `start.bat` generate secrets, migrate, create the admin, seed 7 templates
- [x] Leaked keys from old installs are rotated (hash check in all three start scripts)
- [x] `--minimal` skips upstream workers, `--no-ai` skips the model; `--help` lists every option
- [ ] Fresh install from a clean clone on Linux and Windows, timed, with screenshots
- [ ] Air-gapped install: self-hosted Fira fonts, pre-pulled images, model copied into `ai-models/`

## Analysis
- [x] 11 TetraTrace workers, each with unit tests (96 in total) and a CI image build
- [x] Every task reports SUCCESS/FAILED with a priority; the UI stamps follow it
- [x] Malicious sample set: every expected artefact class flagged (showcase run, `SUMMARY.md`)
- [x] Benign sample set: nothing at HIGH, one MEDIUM (real PsExec entries in a Windows System log); re-run after the metadata fix, 30/30 tasks succeeded
- [x] Memory triage in the end-to-end run (clean NIST image via scripts/get-memory-sample.sh)
- [ ] Disk deep dive extracts `.txt`/`.com` files from `/tmp` (extraction filter)

## Results and evidence handling
- [x] PDF report per workflow with evidence and output hashes, time-zone aware
- [x] Case timeline from all report dates (596 events for the final malicious case, the sample attack in order)
- [x] Chain of custody: re-hash verification logged in the audit log (181 of 181 verified)
- [x] Case export ZIP: custody, timeline, evidence hashes, reports, PDFs
- [x] Audit log: sign-ins (incl. failed), registrations, API writes, downloads, exports, verifications

## Accounts and access
- [x] Roles admin/lead/analyst/auditor/viewer enforced on every write API (server tests)
- [x] Registration needs admin approval; default role viewer
- [x] Assistant and custody verification usable by read-only roles (read-only POSTs)
- [~] Lockout after repeated failed sign-ins (done); password policy open

## Assistant (local AI)
- [x] Ollama + Qwen2.5 3B in the stack; Settings shows AI available
- [x] Greetings and FAQ answered without the model; FAQ shared with the public FAQ page
- [x] Briefings guarded against copying, looping, cut-off lists and overstated severity
- [x] Evaluation recorded for 0.5B and 1.5B (`docs/assistant-evaluation.md`)
- [x] Streaming replies

## Interface
- [x] Case file design system, light and dark, sharp corners, tetrahedron logo
- [x] Canvas editor default, rename everywhere, run guard and live progress
- [x] Landing page (A1 with A2 console), FAQ and Terms (E1), 404/500 (D1), loading (C1)
- [x] Assistant chatbot (B1), home dashboard (F1), case timeline (F2 list + F3 swimlanes), custody view
- [x] Every new screen screenshotted in light and dark (1440 px; public pages also 390 px)
- [x] Keyboard and accessibility: axe-core 0 violations on 15 pages in light and dark, skip link, focus ring, focus return (v1.0.1)
- [x] `yarn lint` clean and in CI

## Documentation
- [x] README covers install, roles, templates, reports, case tools, assistant
- [x] Synopsis, SRS, Project Report and IEEE paper (docx + pdf, no dates)
- [ ] Screenshots of the new screens in the Report (4), SRS (4) and paper (1)
- [~] Re-run the showcase after the metadata fix (done) and update the result tables in the documents

## Release
- [x] CI green on main (workers, UI, server, deployment checks)
- [x] Author signature `b1tw1z:3` in the code, every footer, the sign-in page and the browser console
- [x] Tag a release with a changelog (v1.0.0)
- [ ] Tear down the local test stack and its data after the final screenshots
