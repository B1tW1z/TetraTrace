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
