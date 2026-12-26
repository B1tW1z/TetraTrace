#!/usr/bin/env python3
# TetraTrace assistant evaluation — b1tw1z:3
"""Run the assistant's question routing and case briefings against a local Ollama.

Usage: python3 scripts/assistant-eval.py MODEL SHOWCASE_DIR [OLLAMA_URL]
  MODEL         e.g. qwen2.5:0.5b
  SHOWCASE_DIR  output of scripts/showcase.py (with benign/ and malicious/ reports)
  OLLAMA_URL    default http://127.0.0.1:11434 (publish the port or run on the host)

Prints one line per question and writes eval-<model>.json next to the showcase output.
Uses the same logic as server/src/api/v1/assistant.py, so it needs server/src on the path.
"""

import json
import os
import re
import sys
import time
import urllib.request
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server", "src"))
from lib import assistant as A  # noqa: E402

QUESTIONS = ["hi", "hello there!", "thanks", "how do I upload evidence?", "what do the stamps mean?",
             "is my evidence sent to the cloud?", "how do I change the time zone?", "can I add my own yara rules?",
             "who can delete a case?", "how do I get a pdf report?", "I forgot my password",
             "what is the difference between a HIGH and CRITICAL finding?", "what is the audit log for?",
             "can the canvas export bpmn diagrams?", "explain kerberoasting", "which disk image formats work?"]


def load_summary(path):
    """Workflows and task reports from a showcase SUMMARY.md."""
    workflows, current = [], None
    for line in open(path, encoding="utf-8"):
        if line.startswith("## "):
            current = NS(display_name=line[3:].split(":")[0].strip(), tasks=[])
            workflows.append(current)
        m = re.match(r"- \*\*.*?: (.*?)\*\*: (\w+) \| (.*) \(priority (\S+)\)", line)
        if m and current:
            prio = int(m.group(4)) if m.group(4).isdigit() else 0
            current.tasks.append(NS(display_name=m.group(1), status_short=m.group(2),
                                    task_report=NS(priority=prio, summary=m.group(3))))
    return workflows


def main():
    model, showcase = sys.argv[1], sys.argv[2]
    url = (sys.argv[3] if len(sys.argv) > 3 else "http://127.0.0.1:11434").rstrip("/")

    def generate(prompt, system, max_tokens):
        body = json.dumps({"model": model, "prompt": prompt, "system": system, "stream": False,
                           "options": {"temperature": 0.2, "num_predict": max_tokens, "repeat_penalty": 1.3}})
        start = time.time()
        with urllib.request.urlopen(urllib.request.Request(f"{url}/api/generate", body.encode()), timeout=300) as r:
            return json.load(r)["response"].strip(), time.time() - start

    rows = []
    for q in QUESTIONS:
        kind, secs = A.classify(q, False), 0.0
        if kind == "greeting":
            reply = A.greeting_reply("admin")
        elif kind == "thanks":
            reply = "Any time."
        elif kind == "faq":
            reply = A.match_faq(q)["a"]
        else:
            entries, text = A.related_faq(q), None
            if entries:
                text, secs = generate(f"Question: {q}", A.SYSTEM_PROMPT + A.faq_facts(entries), 120)
                text = A.sentences(text, 2)
            kind, reply = ("llm", text) if text and "don't know" not in text.lower() else ("fallback", "(suggestions)")
        rows.append({"q": q, "source": kind, "secs": round(secs, 1), "reply": reply})
    for name in ("malicious", "benign"):
        workflows = load_summary(os.path.join(showcase, name, "reports", "SUMMARY.md"))
        prompt, digest, top = A.briefing_prompt(workflows)
        if top < 40:
            rows.append({"q": f"summarise {name} set", "source": "summary (no model)", "secs": 0.0,
                         "reply": A.quiet_headline(workflows, top)})
            continue
        raw, secs = generate(prompt, A.SUMMARY_INSTRUCTIONS, 160)
        brief = A.clean_briefing(raw, top, digest)
        rows.append({"q": f"summarise {name} set", "secs": round(secs, 1),
                     "source": "summary" if brief else "summary (guard fired, digest only)", "reply": brief or raw})
    out = os.path.join(showcase, f"eval-{model.replace(':', '_')}.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=1)
    for r in rows:
        print(f"[{r['source']:<10}] {r['secs']:>5}s  {r['q']}\n      -> {r['reply'][:300]}")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
