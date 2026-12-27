# TetraTrace assistant — b1tw1z:3
"""The TetraTrace chat assistant.

Greetings and the built-in FAQ are answered offline without a model. Case and workflow
summaries are built from the stored task reports (so they are always grounded), and the
local model, when one is configured, only rewrites that digest into a short briefing.
Questions about using TetraTrace that the FAQ does not answer go to the local model limited
to the closest help entries. Everything else (general DFIR and security questions, and
questions about the open case) goes to the local model as a general assistant, with the
open case's grounded findings as context. Nothing here sends evidence anywhere: the model
runs in the stack (Ollama).
"""

import re

LEVELS = [(80, "CRITICAL"), (40, "HIGH"), (20, "MEDIUM"), (10, "LOW"), (5, "INFO")]

GREETING = re.compile(r"^\s*(hi+|hey+|hello+|hiya|yo|namaste|good (morning|afternoon|evening)|sup)\b[\s!.,?]*", re.I)
THANKS = re.compile(r"^\s*(thanks|thank you|thx|ty|cheers|great|awesome|nice|ok(ay)?|cool)\b[\s!.,]*$", re.I)
SUMMARY = re.compile(r"\b(summar(y|ise|ize|ies)|tl;?dr|brief(ing)?|overview|what (did|was) (it |we )?(find|found)|findings|results?)\b", re.I)

SUGGESTIONS = ["Summarise this case", "How do I run a workflow?", "What do the stamps mean?", "Is my evidence sent anywhere?"]

# Each entry: keywords that must appear (any of each group), and the answer.
FAQ = [
    {
        "q": "What is TetraTrace?",
        "topic": "Getting started",
        "keys": [["what is", "about", "tetratrace", "this app", "this tool", "who made", "who built"]],
        "a": "TetraTrace is a digital forensics platform: upload evidence, run a workflow of analysis "
             "workers (disk, memory, network, IDS, malware, antivirus, logs, email, documents, IOCs, "
             "metadata) and read prioritised findings, reports and a PDF per workflow. It runs "
             "entirely on your own machine.",
    },
    {
        "q": "How do I upload evidence?",
        "topic": "Getting started",
        "keys": [["upload", "add file", "add evidence", "import", "drag"]],
        "a": "Open a case folder and use **Upload** (or drag files onto the folder). Every file is "
             "hashed (MD5, SHA1, SHA256) on arrival; you can see the hashes in the file view.",
    },
    {
        "q": "How do I run a workflow?",
        "topic": "Workflows",
        "keys": [["workflow", "analy", "run", "start", "process", "scan"], ["how", "run", "start", "create", "make", "use"]],
        "a": "Select files in a case, choose **Analyse with a template** (e.g. Phishing email, Disk "
             "image triage) or build your own on the canvas, then press **Run**. The button locks while "
             "it starts and the progress bar shows tasks as they finish.",
    },
    {
        "q": "Which templates are there?",
        "topic": "Workflows",
        "keys": [["template", "preset", "ready-made", "ready made"]],
        "a": "Seven templates are built in: Disk image triage, Memory triage, Network triage, Phishing "
             "email, Suspicious document, Log review and Disk deep dive. Each also runs the metadata "
             "(ExifTool) step. You can save your own workflow as a template too.",
    },
    {
        "q": "What do the stamps and priorities mean?",
        "topic": "Results & reports",
        "keys": [["stamp", "priority", "flagged", "critical", "severity", "verdict", "colour", "color", "high", "medium"]],
        "a": "Every task reports a priority: INFO 5, LOW 10, MEDIUM 20, HIGH 40, CRITICAL 80. A task "
             "stamp reads **Flagged** at HIGH or above, **Failed** if the task failed, **No output** if "
             "it produced nothing, otherwise **Complete**. Findings are leads to confirm, not verdicts.",
    },
    {
        "q": "How do I get a PDF report?",
        "topic": "Results & reports",
        "keys": [["pdf", "report"]],
        "a": "Open a workflow and press **PDF report** next to Copy workflow. The PDF has the verdict, "
             "evidence hashes, every task with its findings and each output file with its hashes, in "
             "your chosen time zone.",
    },
    {
        "q": "How do roles work?",
        "topic": "Accounts, roles & audit",
        "keys": [["role", "permission", "admin", "analyst", "auditor", "viewer", "lead", "access", "rbac"]],
        "a": "Platform roles are admin, lead, analyst, auditor and viewer. Auditors and viewers are "
             "read-only on every write API. Admins approve new accounts, change roles, disable users "
             "and reset passwords on the Admin page. Case folders can also be shared per user or group.",
    },
    {
        "q": "How do I get an account?",
        "topic": "Getting started",
        "keys": [["register", "sign up", "signup", "account", "approve", "approval", "pending"]],
        "a": "Use **Request access** on the sign-in page. An admin approves the request and picks your "
             "role (viewer by default); until then you cannot sign in.",
    },
    {
        "q": "I forgot my password",
        "topic": "Getting started",
        "keys": [["password", "forgot", "reset", "locked"]],
        "a": "Ask an admin: the Admin page has **Reset password**. Admins of the server can also run "
             "`python admin.py change-password` inside the server container.",
    },
    {
        "q": "How do I change the time zone?",
        "topic": "Results & reports",
        "keys": [["time zone", "timezone", "ist", "utc", "time", "clock"]],
        "a": "Open **Settings → Time** and pick India (IST), UTC or your browser's local zone. Times "
             "in the app and in PDF reports follow it. The default is IST.",
    },
    {
        "q": "How do I rename a case or file?",
        "topic": "Accounts, roles & audit",
        "keys": [["rename", "name"]],
        "a": "Use the ⋮ menu on a folder or file and choose **Rename**. The change is recorded in the "
             "audit log.",
    },
    {
        "q": "Is my evidence sent anywhere?",
        "topic": "Privacy & evidence",
        "keys": [["privacy", "private", "cloud", "sent", "send", "upload to", "offline", "internet", "safe", "secure", "local"]],
        "a": "No. Analysis runs in containers on this machine and the assistant uses a small local model "
             "(Qwen2.5 3B via Ollama). The only optional outbound lookups are signature updates "
             "(ClamAV, Suricata) and the optional CIRCL hash lookup in the IOC worker.",
    },
    {
        "q": "What is the audit log?",
        "topic": "Accounts, roles & audit",
        "keys": [["audit", "log of", "who did", "history", "custody"]],
        "a": "The audit log (Admin → Audit log) records sign-ins including failures, registrations, "
             "every change made through the API and every evidence download, with user, time and IP.",
    },
    {
        "q": "Which evidence types are supported?",
        "topic": "Privacy & evidence",
        "keys": [["support", "file type", "formats", "evidence type", "what can", "accept"]],
        "a": "Disk images (raw/E01 via The Sleuth Kit), memory images (Volatility 3), PCAPs (TShark, "
             "Suricata), executables (YARA, pefile, ClamAV), logs (auth/syslog, EVTX, web access), "
             "email (.eml/.msg), Office and PDF documents (oletools), and any file for IOCs and metadata.",
    },
    {
        "q": "Can I use my own YARA rules?",
        "topic": "Workflows",
        "keys": [["yara", "rule", "signature"], ["own", "custom", "my", "add", "write", "upload"]],
        "a": "Yes. In a workflow, open the **Malware (YARA + pefile)** step's settings and paste your "
             "rules into **rules**. Matches from your own rules count as HIGH unless the rule sets a "
             "severity in its meta. Leave it empty to use the built-in rules.",
    },
    {
        "q": "Who can delete a case?",
        "topic": "Accounts, roles & audit",
        "keys": [["delete", "remove", "erase"], ["case", "folder", "file", "workflow", "who", "can"]],
        "a": "Only the folder's owner can delete a case folder; editors can change its contents. "
             "Auditors and viewers are read-only. Deletions are recorded in the audit log.",
    },
    {
        "q": "Can I add my own workers?",
        "topic": "Workflows",
        "keys": [["worker", "tool", "plugin", "integration"], ["add", "own", "new", "custom", "write", "build"]],
        "a": "Yes: a worker is a Celery task in its own container. Copy one of the workers/ folders, "
             "change the task, add it to docker-compose_latest.yml and it appears on the canvas.",
    },
    {
        "q": "What does the assistant know?",
        "topic": "Assistant",
        "keys": [["you", "can you", "help", "what can"]],
        "a": "I answer questions about using TetraTrace and summarise the results of the case or "
             "workflow you have open. I am a small local model, so I keep to the findings the workers "
             "produced and I may be wrong: always check the reports.",
    },
]

SYSTEM_PROMPT = (
    "Answer the user's question about the TetraTrace app using ONLY the help entries below. If they do "
    "not answer it, reply exactly: \"I don't know that one. Try the FAQ page or ask an admin.\" "
    "Two sentences at most.\n\nHelp entries:\n"
)

SUMMARY_INSTRUCTIONS = "You are a forensic analyst writing a short briefing. Use only the facts given. Never invent details."
SUMMARY_PROMPT = (
    "Case facts: {tasks} analysis tasks ran; the most severe result is {level}. {facts}\n\n"
    "Write a briefing of 2 or 3 short sentences, at most 60 words, in your own words for the lead "
    "investigator: what kind of threat this evidence shows and what to look at first."
)


def level(priority):
    for threshold, name in LEVELS:
        if (priority or 0) >= threshold:
            return name
    return "NONE"


def normalise(text):
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def match_faq(message):
    """Return the best FAQ entry for the message, or None."""
    return faq_match(message)[0]


def faq_match(message):
    """The best FAQ entry for the message and its score (exact question text adds 2)."""
    text = normalise(message)
    best, best_score = None, 0
    for entry in FAQ:
        groups = entry["keys"]
        hits = [sum(1 for k in group if _has(text, k)) for group in groups]
        if not all(hits):
            continue
        score = sum(hits) + (2 if normalise(entry["q"]).rstrip("?") in text else 0)
        if score < 2 and len(text.split()) > 5:
            continue  # one generic word in a long question is not enough ("export" != PDF)
        if score > best_score:
            best, best_score = entry, score
    return best, best_score


def _has(text, key):
    return re.search(r"(?<![a-z])" + re.escape(key), text) is not None


def related_faq(message, limit=3):
    """The FAQ entries sharing the most words with the message (context for the model)."""
    words = set(re.findall(r"[a-z]{3,}", normalise(message)))
    scored = []
    for entry in FAQ:
        vocab = set(re.findall(r"[a-z]{3,}", normalise(entry["q"] + " " + entry["a"])))
        scored.append((len(words & vocab), entry))
    scored.sort(key=lambda x: -x[0])
    return [e for score, e in scored[:limit] if score]


def public_faq():
    """The FAQ as the FAQ page shows it (no keywords)."""
    return [{"q": e["q"], "a": e["a"], "topic": e["topic"]} for e in FAQ]


def faq_facts(entries=None):
    return "\n".join(f"- {e['q']} {e['a']}" for e in (entries or FAQ))


def sentences(text, limit):
    parts = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text or "").strip())
    return " ".join(parts[:limit]).strip()


SEVERITY_WORDS = {"critical": 80, "high": 40, "severe": 40, "medium": 20, "moderate": 20}


BRIEFING_MAX_WORDS = 90


def clean_briefing(text, top_priority, digest):
    """Keep a model briefing only if it is short, new and does not overstate severity."""
    text = re.sub(r"[#*`]+", "", text or "")
    text = sentences(text.split("\n\n")[0] if len(text) > 400 else text, 3)
    if len(text) < 30 or text.rstrip().endswith(":"):
        return None  # empty, or cut off before its list
    words = set(re.findall(r"[a-z]+", text.lower()))
    if any(w in words and p > max(top_priority, 0) for w, p in SEVERITY_WORDS.items()):
        return None  # claims a severity the findings don't have
    copied = sum(1 for line in digest.splitlines()[1:] if line[2:60] and line[2:60] in text)
    if copied >= 2:
        return None  # parroted the digest
    if any(n not in digest for n in re.findall(r"\b\d+\b", text)):
        return None  # cites a count the findings don't contain
    # Larger models write longer sentences: trim to fewer sentences before giving up.
    for count in (2, 1):
        if len(text.split()) <= BRIEFING_MAX_WORDS:
            break
        text = sentences(text, count)
    if len(text.split()) > BRIEFING_MAX_WORDS:
        return None  # one run-on sentence; the findings list is clearer
    return text


REFUSAL = "I don't know that one. Try the FAQ page or ask an admin."


# Words that make a question about using TetraTrace rather than about forensics in general.
APP_WORDS = re.compile(
    r"\b(tetra ?trace|upload(s|ed|ing)?|workflows?|templates?|reports?|pdf|settings?|admins?|"
    r"roles?|canvas|case folders?|folders?|buttons?|pages?|tabs?|sign(ing)?[ -]?(in|up|out)|"
    r"log ?in|passwords?|accounts?|stamps?|dashboard|time ?zones?|renam(e|ing)|audit log|"
    r"workers?|faq|api keys?|this (app|tool|platform|site)|the (app|ui|assistant)|work offline|"
    r"approv(e|al)|register|rbac|permissions?)\b",
    re.I,
)


def is_app_question(message):
    return APP_WORDS.search(message or "") is not None


# "...in this case", "the evidence", "our incident": a question about the open case, which
# the model answers from the case findings even when it also says "accounts" or "admin".
CASE_REF = re.compile(
    r"\b(?:this|the|my|our|current|open) (?:case|evidence|investigation|incident|findings?|workflows?|results?)\b"
    r"|\bin (?:this|the) (?:case|evidence)\b",
    re.I,
)


def classify(message, has_context):
    """greeting | thanks | summary | faq | app | general

    faq: a strong FAQ match (the question itself, an app question with a matching entry,
    or several keyword hits). app: about TetraTrace but not in the FAQ (the model answers
    from the closest entries only). general: everything else (DFIR knowledge, the open case).
    """
    if GREETING.match(message or "") and len(normalise(message).split()) <= 4:
        return "greeting"
    if THANKS.match(message or ""):
        return "thanks"
    if SUMMARY.search(message or "") and has_context:
        return "summary"
    app = is_app_question(message)
    entry, score = faq_match(message)
    exact_faq = bool(entry) and normalise(entry["q"]).rstrip("?") in normalise(message)
    if has_context and CASE_REF.search(message or "") and not exact_faq:
        return "general"
    if entry and (app or score >= 3 or exact_faq):
        return "faq"
    return "app" if app else "general"


GENERAL_INSTRUCTIONS = (
    "You are the TetraTrace assistant, helping a digital forensics and incident response (DFIR) "
    "investigator. Answer from your own knowledge: concise and practical, at most 150 words, in "
    "plain sentences without headings. If you are not sure, say so. Never claim to have run tools, "
    "opened files or seen evidence beyond what is written here."
)
CASE_FACTS_INSTRUCTIONS = (
    "\n\nFindings from the case the investigator has open (from the analysis workers' reports; "
    "this is all you know about the case):\n{facts}\n\nUse these findings when the question is "
    "about this case. If they do not answer it, say the reports do not show it."
)
HISTORY_TURNS = 6


def case_facts(workflows, limit=1600):
    """The grounded findings of the open case, compact enough for a small model's context."""
    digest, _ = digest_workflows(workflows, max_findings=8)
    return digest[:limit]


def general_prompt(message, history=(), facts=None):
    """System instructions and prompt for a general question, with the last turns."""
    system = GENERAL_INSTRUCTIONS + (CASE_FACTS_INSTRUCTIONS.format(facts=facts) if facts else "")
    lines = []
    for turn in list(history)[-HISTORY_TURNS:]:
        role = "User" if turn["role"] == "user" else "Assistant"
        content = re.sub(r"\s+", " ", turn["content"]).strip()[:600]
        lines.append(f"{role}: {content}")
    lines.append(f"User: {message.strip()}")
    lines.append("Assistant:")
    return system, "\n".join(lines)


_LIST_MARK = re.compile(r"^\s*(?:\d+[.)]|[-*\u2022])\s+")
_HEADING = re.compile(r"^\s*#{1,6}\s*")
_ABBREVIATIONS = re.compile(r"\b(e\.g|i\.e|etc|vs|approx)\.", re.I)
# Filler and talk about the prompt itself, which small models add (seen in the evaluation).
_FILLER = re.compile(
    r"(let me know|feel free to ask|i apologi[sz]e|is that correct\?|hope (this|that) helps|"
    r"^the user (has|requested|asked|wants)|i cannot (run|open)|beyond what is)",
    re.I,
)


def clean_general(text, max_sentences=6, max_words=170):
    """Tidy a general answer: no headings, list marks, code fences, filler, repeats or loops."""
    text = re.sub(r"^\s*(assistant|answer)\s*:\s*", "", text or "", flags=re.I)
    text = re.split(r"\b(?:User|Assistant)\s*:", text)[0]  # it went on to write the next turns
    lines, in_code = [], False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue  # commands and code read badly in a chat line
        line = _LIST_MARK.sub("", _HEADING.sub("", line)).strip()
        if not re.search(r"[a-z0-9]", line, re.I):
            continue  # empty, or only markdown and punctuation
        if not re.search(r"[.!?:;]$", line):
            line += "."  # a list item or heading becomes its own sentence
        lines.append(line)
    flat = re.sub(r"\s+", " ", " ".join(lines)).strip()
    flat = _ABBREVIATIONS.sub(lambda m: m.group(1) + "\u2024", flat)  # not a sentence end
    parts = [p.replace("\u2024", ".") for p in re.split(r"(?<=[.!?])\s+", flat) if p]
    if len(parts) > 1 and not re.search(r"[.!?]$", parts[-1]):
        parts.pop()  # cut off mid-sentence by the token limit
    kept, seen = [], set()
    for part in parts:
        key = re.sub(r"[^a-z0-9 ]", "", part.lower()).strip()
        if key in seen:
            break  # the model started looping
        seen.add(key)
        if _FILLER.search(part):
            continue
        kept.append(part)
        if len(kept) >= max_sentences:
            break
    while kept and re.search(r":\W*$", kept[-1]) and len(kept) > 1:
        kept.pop()  # ends on the lead-in to a list it never wrote
    while len(kept) > 2 and len(" ".join(kept).split()) > max_words:
        kept.pop()
    result = " ".join(kept).strip()
    if result.endswith(":"):
        result = result[:-1].rstrip() + "."
    return result if len(result) >= 15 else None


_IP = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
_DOMAIN = re.compile(r"\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|net|org|io|local|lan|corp|ru|cn|xyz|info|biz)\b", re.I)
NOT_IN_FINDINGS = ("The findings I have for this case do not show that. Open the case timeline or the task "
                   "reports for the details.")


def invents_case_details(answer, facts):
    """Whether a case answer names addresses or hosts that are not in the case findings."""
    named = set(_IP.findall(answer or "")) | {d.lower() for d in _DOMAIN.findall(answer or "")}
    known = (facts or "").lower()
    return any(name.lower() not in known for name in named)


def _task_status(task):
    """done | failed | not_applicable | cancelled | running (lib/case_tools.task_outcome)."""
    from lib.case_tools import task_outcome

    return task_outcome(task)


def _current_tasks(wf):
    """The workflow's tasks without attempts a retry replaced."""
    try:
        from lib.task_control import current_tasks

        return current_tasks(wf)
    except Exception:  # plain objects in tests, workflows without a spec
        return list(getattr(wf, "tasks", None) or [])


def digest_workflows(workflows, max_findings=8):
    """A grounded, deterministic digest of workflows (models from datastores.sql.models)."""
    lines, findings, failed, running, total = [], [], [], 0, 0
    not_applicable = 0
    top = 0
    for wf in workflows:
        tasks = _current_tasks(wf)
        total += len(tasks)
        for task in tasks:
            status = _task_status(task)
            name = task.display_name or "task"
            report = task.task_report
            prio = (report.priority or 0) if report else 0
            top = max(top, prio)
            if status == "failed":
                failed.append(f"{name} ({wf.display_name})")
            elif status == "not_applicable":
                not_applicable += 1
            elif status == "running":
                running += 1
            elif report and prio >= 20:
                summary = re.sub(r"^SUCCESS:\s*", "", report.summary or "").strip()
                findings.append((prio, f"[{level(prio)}] {name} in {wf.display_name}: {summary[:220]}"))
    findings.sort(key=lambda f: -f[0])
    skipped = f", {not_applicable} not applicable (no input they could read)" if not_applicable else ""
    lines.append(f"Overall: {level(top)} across {len(workflows)} workflow(s) and {total} task(s); "
                 f"{len(failed)} failed{skipped}, {running} still running.")
    for _, text in findings[:max_findings]:
        lines.append(f"- {text}")
    if len(findings) > max_findings:
        lines.append(f"- ... and {len(findings) - max_findings} more finding(s) at MEDIUM or above.")
    if not findings and total:
        lines.append("- Nothing at MEDIUM or above: the workers reported only informational results.")
    for name in failed[:5]:
        lines.append(f"- Failed: {name}")
    return "\n".join(lines), top


def briefing_prompt(workflows):
    """The prompt for the model: compact facts it can rephrase but not copy line by line."""
    digest, top = digest_workflows(workflows)
    facts = []
    for wf in workflows:
        for task in wf.tasks or []:
            report = task.task_report
            prio = (report.priority or 0) if report else 0
            if report and prio >= 20 and _task_status(task) == "done":
                summary = re.sub(r"^SUCCESS:\s*", "", report.summary or "").strip()
                facts.append((prio, f"{level(prio).lower()} severity: {wf.display_name} ({task.display_name}) "
                                    f"found {summary[:160]}."))
    facts.sort(key=lambda f: -f[0])
    tasks = sum(len(wf.tasks or []) for wf in workflows)
    text = " ".join(f for _, f in facts[:6]) or "Nothing at medium severity or above was found."
    return SUMMARY_PROMPT.format(tasks=tasks, level=level(top), facts=text), digest, top


def quiet_headline(workflows, top):
    """Briefing for results below HIGH, written without the model (small models dramatise)."""
    tasks = sum(len(wf.tasks or []) for wf in workflows)
    if top >= 20:
        return (f"No high-severity findings: {tasks} task(s) ran across {len(workflows)} workflow(s) and the "
                f"most severe result is {level(top)}. Review the MEDIUM items below; they are often benign.")
    return (f"Nothing notable: {tasks} task(s) ran across {len(workflows)} workflow(s) and none reported "
            "anything at MEDIUM or above.")


def greeting_reply(username=None):
    who = f", {username}" if username else ""
    return (f"Hi{who}! I'm the TetraTrace assistant. I can summarise the case or workflow you have "
            "open and answer questions about using TetraTrace.")
