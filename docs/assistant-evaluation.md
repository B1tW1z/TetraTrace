# Local assistant evaluation

How the TetraTrace assistant answered 16 typical questions and summarised the two showcase sample sets,
on CPU through Ollama 0.40.26 (rootless Podman, same machine as the stack). Script:
`scripts/assistant-eval.py`. Greetings and FAQ answers never touch the model.

| Question | Route | Qwen2.5 0.5B | Qwen2.5 1.5B |
|---|---|---|---|
| hi | greeting | 0.0 s | 0.0 s |
| hello there! | greeting | 0.0 s | 0.0 s |
| thanks | thanks | 0.0 s | 0.0 s |
| how do I upload evidence? | faq | 0.0 s | 0.0 s |
| what do the stamps mean? | faq | 0.0 s | 0.0 s |
| is my evidence sent to the cloud? | faq | 0.0 s | 0.0 s |
| how do I change the time zone? | faq | 0.0 s | 0.0 s |
| can I add my own yara rules? | faq | 0.0 s | 0.0 s |
| who can delete a case? | faq | 0.0 s | 0.0 s |
| how do I get a pdf report? | faq | 0.0 s | 0.0 s |
| I forgot my password | faq | 0.0 s | 0.0 s |
| what is the difference between a HIGH and CRITICAL finding? | faq | 0.0 s | 0.0 s |
| what is the audit log for? | faq | 0.0 s | 0.0 s |
| can the canvas export bpmn diagrams? | fallback | 2.3 s | 4.1 s |
| explain kerberoasting | fallback | 0.0 s | 0.0 s |
| which disk image formats work? | faq | 0.0 s | 0.0 s |
| summarise malicious set | summary | 2.8 s | 5.5 s |
| summarise benign set | summary (no model) | 0.0 s | 0.0 s |

## Case briefings

- **0.5b, summarise malicious set** (summary, 2.8 s): The case presents significant threats, including critical document analysis (Suspicious documents), phishing email detection (Phishing emails with attachments) high severity disk image triage issues (Disk Image Triage Issues), and suspicious file detections in the Disk Deep Dive process for additional evidence.
- **0.5b, summarise benign set** (summary (no model), 0.0 s): No high-severity findings: 26 task(s) ran across 6 workflow(s) and the most severe result is MEDIUM. Review the MEDIUM items below; they are often benign.
- **1.5b, summarise malicious set** (summary, 5.5 s): This analysis reveals multiple threats, including suspicious documents with active content (Office files) found across six instances; phishing emails containing malicious headers, links, and attachments identified twice each time they were sent or received; a disk image triage flagged one file out of the total scanned as potentially harmful due to YARA scans on its contents. Additionally, ClamAV detected suspicious activity in two documents from those files analyzed for Phishing email detections.
- **1.5b, summarise benign set** (summary (no model), 0.0 s): No high-severity findings: 26 task(s) ran across 6 workflow(s) and the most severe result is MEDIUM. Review the MEDIUM items below; they are often benign.

## What we changed after the first run

- The first prompt (digest in, bullet points out) made the 0.5B model copy the digest and then loop
  for 30 s; it also invented menus ("Settings → YARA editor") for open questions.
- Now: compact one-sentence facts instead of the digest, a 160-token cap and repeat penalty 1.3, a
  guard that drops briefings that copy the digest, end mid-list or claim a severity the findings do
  not have, no model at all below HIGH (small models dramatise clean evidence), and open questions
  answered only from the three closest FAQ entries with a fixed refusal line.
- The grounded findings list is always shown under the model's briefing, labelled as such.

## General questions

The assistant now answers more than the FAQ. Routing (`lib/assistant.classify`):

| Route | When | What answers |
|---|---|---|
| greeting / thanks | "hi", "thanks" | fixed text, no model |
| faq | the FAQ question itself, an app question with a matching entry, or 3+ keyword hits | the FAQ answer, no model |
| summary | "summarise / findings / overview" with a case or workflow open | grounded digest + model briefing (unchanged) |
| app | mentions TetraTrace or its UI (upload, workflow, template, report, PDF, settings, admin, role, canvas, folder, button, page, ...) but no FAQ entry fits | model limited to the 3 closest FAQ entries; a refusal becomes a fallback with suggestions |
| general | everything else | model from its own knowledge as a DFIR assistant (150-word brief, "say when unsure, never claim to have run tools"), last 6 turns as context; with a case open the grounded findings are added and the answer is labelled `case` |

Guards on general answers: 220-token cap, repeat penalty 1.3, headings, list marks and code
blocks removed, filler and prompt-echo sentences dropped ("let me know", "the user requested",
"I cannot run tools beyond..."), repeated sentences end the answer, at most 6 sentences and about
170 words, a sentence cut off by the token cap is dropped. Case answers that name an IP address or
domain that is not in the findings are replaced by "The findings I have for this case do not show
that." The chat panel labels these answers "Local model · general knowledge, may be wrong" or
"Local model · using this case's findings, may be wrong".

Run: 15 general DFIR questions and 3 questions on the malicious showcase case (folder 55), same
prompt, options and guards as the server, streamed from Ollama on CPU. Script run inside the server
container; the 0.5B model was also checked end to end through `POST /api/v1/assistant/chat/stream`.

| | Qwen2.5 0.5B (default) | Qwen2.5 1.5B |
|---|---|---|
| first token (median) | 0.04 s | 0.10 s |
| whole answer (median / max) | 1.3 s / 2.9 s | 6.2 s / 7.1 s |
| answer length (median) | 82 words | 146 words |
| general questions broadly right | 3 of 15 | 7 of 15 |
| case questions grounded | 2 of 3 | 3 of 3 |

Verdict per question (R = broadly right, P = partly right / muddled, W = wrong or invented):

| Question | 0.5B | 1.5B |
|---|---|---|
| What is kerberoasting? | W (invents "Kerberos roboScoop") | P (describes Kerberos, then wrong steps) |
| What is a hash collision? | R | R |
| MD5 vs SHA-256 for evidence hashes? | W (says MD5 is "more likely correct") | P (MD5 not recommended, but wrong bit strengths) |
| Event 4625 vs 4624? | W | W (process termination) |
| How do I spot lateral movement? | W (footsteps and motion) | R (logons, unusual connections, credential dumping) |
| What is Volatility used for? | W | W (VMs from disk images) |
| What is a C2 beacon? | P | R |
| What is DKIM? | P (calls it encryption) | R (minor errors) |
| How should I preserve evidence? | W (backups, antivirus) | P (isolate, image, chain of custody; wrong tool details) |
| What is timeline analysis? | R | R |
| What is a YARA rule? | W | P (pattern matching right, details invented) |
| What does event 4720 mean? | W (faulty disk) | W (log size) |
| Full disk image vs logical copy? | P | R |
| What is pass-the-hash? | W | W |
| What is SPF? | P | P |
| Case: what should I look at first? | R (lists the CRITICAL findings) | R (phishing emails and documents first) |
| Case: how many IDS alerts? | R (33 in 2 captures) | R (33 in 2 captures) |
| Case: which hosts are involved? | P (vague; in an earlier run it invented `example.com`, which the new host guard now replaces) | R (says the reports do not name hosts) |

Honest summary: both models are good at turning the case findings into answers (counts, what to
look at first) and fast enough with streaming, but neither is a reliable source of general DFIR
facts. The 0.5B model is wrong on most knowledge questions, often confidently (event IDs,
Volatility, lateral movement); the 1.5B model is right about half the time, writes fuller answers
and still gets Windows event IDs and tool details wrong. Answers are labelled "may be wrong" for this
reason. The default stays Qwen2.5 0.5B; switching `TETRATRACE_AI_MODEL` to `qwen2.5:1.5b` roughly
doubles the useful answers at about 5x the time to a complete answer (first words still appear in
about 0.1 s). A larger model (7B class) would be needed for dependable general answers.

## Qwen2.5 3B (the default from now)

Same 18 questions, prompt, options and guards, run inside the server container on the same CPU.
On this run the machine was otherwise idle, which is why 3B came out faster than 1.5B did above.

| | Qwen2.5 0.5B | Qwen2.5 1.5B | Qwen2.5 3B |
|---|---|---|---|
| first token (median) | 0.04 s | 0.10 s | 0.28 s |
| whole answer (median / max) | 1.3 s / 2.9 s | 6.2 s / 7.1 s | 2.6 s / 8.0 s |
| general questions broadly right | 3 of 15 | 7 of 15 | 10 of 15 |
| case questions grounded | 2 of 3 | 3 of 3 | 3 of 3 |
| model download | 0.4 GB | 1.0 GB | 1.9 GB |

3B verdicts: R for hash collision, MD5 vs SHA-256, lateral movement, Volatility, C2 beacon, DKIM,
preserving evidence, timeline analysis, full image vs logical copy, SPF; P for kerberoasting (right
idea, wrong tools named), YARA (invents a "YARADetector"), pass-the-hash ("hash and salt"); W for
events 4624/4625 (swapped) and 4720 (described as a system logon; it is "user account created").
Case questions: a sensible first step from the findings, the right IDS alert count (33), and an
honest "the findings do not name the hosts" instead of invented ones.

Decision: 3B is the default (`TETRATRACE_AI_MODEL` in `config_latest.env`); 0.5B remains an option
for slow machines. Every model answer stays labelled as possibly wrong.
