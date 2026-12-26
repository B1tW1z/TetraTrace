# TetraTrace assistant tests — b1tw1z:3
"""Tests for the assistant endpoint and its offline logic."""

from types import SimpleNamespace

from lib import assistant


def task(name, priority, summary, status="SUCCESS"):
    report = SimpleNamespace(priority=priority, summary=summary)
    return SimpleNamespace(display_name=name, status_short=status, task_report=report)


def workflow(name, *tasks):
    return SimpleNamespace(display_name=name, tasks=list(tasks))


def test_classify():
    assert assistant.classify("hi", False) == "greeting"
    assert assistant.classify("Hello there!", True) == "greeting"
    assert assistant.classify("thanks", False) == "thanks"
    assert assistant.classify("summarise this case", True) == "summary"
    assert assistant.classify("summarise this case", False) != "summary"
    assert assistant.classify("how do I get a pdf report?", False) == "faq"
    assert assistant.classify("explain the kerberos golden ticket attack", False) == "open"


def test_faq_picks_the_right_answer():
    assert assistant.match_faq("what do the stamps mean")["q"].startswith("What do the stamps")
    assert assistant.match_faq("how do I change the timezone to IST")["q"].startswith("How do I change the time")
    assert assistant.match_faq("is my evidence sent to the cloud")["q"].startswith("Is my evidence")
    assert assistant.match_faq("how do I run a workflow")["q"].startswith("How do I run")


def test_digest_orders_findings_and_lists_failures():
    wfs = [
        workflow("Phishing", task("Email", 80, "SUCCESS: 2 message(s), CRITICAL"), task("IOCs", 5, "SUCCESS: 3 IOCs")),
        workflow("Logs", task("Logs", 40, "SUCCESS: brute force then login"),
                 task("Metadata", 0, "FAILED: exiftool missing", status="FAILURE")),
    ]
    digest, top = assistant.digest_workflows(wfs)
    lines = digest.splitlines()
    assert top == 80
    assert lines[0].startswith("Overall: CRITICAL across 2 workflow(s) and 4 task(s); 1 failed")
    assert lines[1].startswith("- [CRITICAL] Email in Phishing")
    assert lines[2].startswith("- [HIGH] Logs in Logs")
    assert "IOCs" not in digest  # INFO results stay out of the briefing
    assert "- Failed: Metadata (Logs)" in lines


def test_digest_says_when_nothing_was_found():
    digest, top = assistant.digest_workflows([workflow("Clean", task("Disk", 10, "SUCCESS: ok"))])
    assert top == 10 and "Nothing at MEDIUM or above" in digest


def test_chat_greeting_and_faq_need_no_model(fastapi_test_client, mocker):
    gen = mocker.patch("api.v1.assistant._generate")
    r = fastapi_test_client.post("/assistant/chat", json={"message": "hello"})
    assert r.status_code == 200 and r.json()["source"] == "greeting"
    assert "TetraTrace assistant" in r.json()["reply"] and r.json()["suggestions"]
    r = fastapi_test_client.post("/assistant/chat", json={"message": "How do I get a PDF report?"})
    assert r.json()["source"] == "faq" and "PDF report" in r.json()["reply"]
    gen.assert_not_called()


def test_chat_summary_uses_digest_and_model(fastapi_test_client, mocker):
    wf = workflow("Phishing", task("Email", 80, "SUCCESS: spoofed sender"))
    wf.folder = object()
    mocker.patch("api.v1.assistant.get_workflow_from_db", return_value=wf)
    mocker.patch("api.v1.assistant.check_user_access", return_value=True)

    async def fake_generate(prompt, system):
        assert "spoofed sender" in prompt
        return "A critical phishing email with a spoofed sender was found. Start with its attachments.", "qwen2.5:0.5b"

    mocker.patch("api.v1.assistant._generate", side_effect=fake_generate)
    r = fastapi_test_client.post("/assistant/chat", json={"message": "summarise", "workflow_id": 1})
    body = r.json()
    assert body["source"] == "summary" and body["model"] == "qwen2.5:0.5b"
    assert body["reply"].startswith("A critical phishing email") and "[CRITICAL] Email" in body["details"]


def test_quiet_results_are_described_without_the_model(fastapi_test_client, mocker):
    wf = workflow("Clean", task("Metadata", 20, "SUCCESS: 1 with anomalies"))
    wf.folder = object()
    mocker.patch("api.v1.assistant.get_workflow_from_db", return_value=wf)
    mocker.patch("api.v1.assistant.check_user_access", return_value=True)
    gen = mocker.patch("api.v1.assistant._generate")
    body = fastapi_test_client.post("/assistant/chat", json={"message": "summarise", "workflow_id": 1}).json()
    assert body["reply"].startswith("No high-severity findings") and "[MEDIUM] Metadata" in body["details"]
    gen.assert_not_called()


def test_chat_summary_without_model_returns_digest(fastapi_test_client, mocker):
    wf = workflow("Logs", task("Logs", 40, "SUCCESS: log cleared"))
    wf.folder = object()
    mocker.patch("api.v1.assistant.get_workflow_from_db", return_value=wf)
    mocker.patch("api.v1.assistant.check_user_access", return_value=True)
    mocker.patch("api.v1.assistant._generate", return_value=(None, None))
    r = fastapi_test_client.post("/assistant/chat", json={"message": "summary please", "workflow_id": 1})
    assert r.json()["reply"].startswith("Overall: HIGH") and r.json()["model"] is None


def test_chat_refuses_folders_without_access(fastapi_test_client, mocker, folder_db_model):
    mocker.patch("api.v1.assistant.get_folder_from_db", return_value=folder_db_model)
    mocker.patch("api.v1.assistant.check_user_access", return_value=False)
    r = fastapi_test_client.post("/assistant/chat", json={"message": "summarise", "folder_id": 1})
    assert r.status_code == 403


def test_chat_open_question_falls_back_without_model(fastapi_test_client, mocker):
    mocker.patch("api.v1.assistant._generate", return_value=(None, None))
    r = fastapi_test_client.post("/assistant/chat", json={"message": "explain kerberoasting"})
    assert r.json()["source"] == "fallback" and r.json()["suggestions"]


def test_faq_matches_whole_words_only():
    assert assistant.match_faq("list my files") is None or not assistant.match_faq("list my files")["q"].startswith("How do I change the time")
    assert assistant.match_faq("can I add my own yara rules")["q"] == "Can I use my own YARA rules?"
    assert assistant.match_faq("who can delete a case")["q"] == "Who can delete a case?"
    assert assistant.match_faq("does it work offline")["q"] == "Is my evidence sent anywhere?"


def test_briefing_guard_rejects_overstated_and_copied_text():
    wfs = [workflow("Docs", task("Metadata", 20, "SUCCESS: 2 file(s), 1 with anomalies"))]
    prompt, digest, top = assistant.briefing_prompt(wfs)
    assert "medium severity: Docs (Metadata) found 2 file(s), 1 with anomalies." in prompt
    good = "The documents show a medium-level metadata anomaly. Check the document with the mismatch first."
    assert assistant.clean_briefing(good, top, digest) == good
    assert assistant.clean_briefing("This is a critical breach that needs urgent action now.", top, digest) is None
    assert assistant.clean_briefing("ok", top, digest) is None
    assert assistant.clean_briefing("This case presents two types of threats:", top, digest) is None
    assert assistant.clean_briefing("The metadata check found 7 anomalies across the documents here.", top, digest) is None
    assert assistant.clean_briefing(" ".join(["word"] * 80) + ".", top, digest) is None
    assert assistant.match_faq("can the canvas export bpmn diagrams?") is None
    long = "One. Two is here. Three is here. Four is here."
    assert assistant.clean_briefing(long * 2, 80, "Overall") == "One. Two is here. Three is here."


def test_open_question_uses_related_entries_and_refusal(fastapi_test_client, mocker):
    calls = []

    async def fake_generate(prompt, system, max_tokens=160):
        calls.append(system)
        return "I don't know that one. Try the FAQ page or ask an admin.", "qwen2.5:0.5b"

    mocker.patch("api.v1.assistant._generate", side_effect=fake_generate)
    r = fastapi_test_client.post("/assistant/chat", json={"message": "can the workflow canvas export bpmn diagrams"})
    assert r.json()["source"] == "fallback"
    assert calls and "Help entries" in calls[0] and calls[0].count("\n- ") <= 3


def test_public_faq_lists_every_entry_with_a_topic(mocker):
    from api.v1.assistant import get_faq
    entries = get_faq()
    assert len(entries) == len(assistant.FAQ) and all(e["topic"] and e["a"] for e in entries)
    assert "keys" not in entries[0]
