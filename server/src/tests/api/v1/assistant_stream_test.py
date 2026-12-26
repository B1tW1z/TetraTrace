# TetraTrace — b1tw1z:3
"""Tests for POST /assistant/chat/stream (NDJSON events, guards on the streamed text)."""

import json
import threading
from types import SimpleNamespace

import pytest

from api.v1 import assistant as assistant_api
from lib import platform_roles


def task(name, priority, summary, status="SUCCESS"):
    report = SimpleNamespace(priority=priority, summary=summary)
    return SimpleNamespace(display_name=name, status_short=status, task_report=report)


def workflow(name, *tasks):
    wf = SimpleNamespace(display_name=name, tasks=list(tasks))
    wf.folder = object()
    return wf


def events(response):
    assert response.headers["content-type"].startswith("application/x-ndjson")
    return [json.loads(line) for line in response.text.splitlines() if line.strip()]


class FakeOllama:
    """Stands in for the ollama provider: client.generate(stream=True) yields chunks."""

    calls = []

    def __init__(self, chunks=None, error=None):
        self.chunks, self.error = chunks or [], error

    def provider(self, **kwargs):
        fake = self

        class Provider:
            def __init__(self, **_):
                self.client = self

            def generate(self, **call):
                FakeOllama.calls.append(call)
                if fake.error:
                    raise fake.error
                for text in fake.chunks:
                    yield {"response": text, "done": False}
                yield {"response": "", "done": True}

        return Provider


@pytest.fixture
def model(mocker):
    """`model(chunks)` makes the active LLM an ollama model that streams these chunks."""
    FakeOllama.calls = []

    def use(chunks=None, error=None, provider="ollama"):
        fake = FakeOllama(chunks, error)
        mocker.patch("api.v1.assistant._llm", return_value=(provider, "qwen2.5:0.5b"))
        manager = mocker.patch("api.v1.assistant.manager.LLMManager")
        manager.return_value.get_provider.return_value = fake.provider()
        return fake

    return use


@pytest.fixture
def case(mocker):
    wf = workflow("Phishing", task("Email", 80, "SUCCESS: spoofed sender"), task("IOCs", 5, "SUCCESS: 3 IOCs"))
    mocker.patch("api.v1.assistant.get_workflow_from_db", return_value=wf)
    mocker.patch("api.v1.assistant.check_user_access", return_value=True)
    return wf


def test_read_only_roles_may_stream():
    assert not platform_roles.is_write_request("POST", "/api/v1/assistant/chat/stream")


def test_greeting_and_faq_are_one_final_event(fastapi_test_client, mocker):
    gen = mocker.patch("api.v1.assistant._generate_stream")
    body = events(fastapi_test_client.post("/assistant/chat/stream", json={"message": "hello"}))
    assert [e["type"] for e in body] == ["final"]
    assert body[0]["source"] == "greeting" and body[0]["suggestions"]
    body = events(fastapi_test_client.post("/assistant/chat/stream", json={"message": "How do I get a PDF report?"}))
    assert len(body) == 1 and body[0]["source"] == "faq" and "PDF report" in body[0]["reply"]
    gen.assert_not_called()


def test_quiet_summary_is_one_final_event(fastapi_test_client, mocker):
    wf = workflow("Clean", task("Metadata", 20, "SUCCESS: 1 with anomalies"))
    mocker.patch("api.v1.assistant.get_workflow_from_db", return_value=wf)
    mocker.patch("api.v1.assistant.check_user_access", return_value=True)
    gen = mocker.patch("api.v1.assistant._generate_stream")
    body = events(fastapi_test_client.post("/assistant/chat/stream", json={"message": "summarise", "workflow_id": 1}))
    assert len(body) == 1 and body[0]["reply"].startswith("No high-severity findings")
    assert "[MEDIUM] Metadata" in body[0]["details"]
    gen.assert_not_called()


def test_summary_streams_details_then_tokens_then_final(fastapi_test_client, model, case):
    model(["A critical phishing ", "email with a spoofed sender ", "was found. ", "Start with its attachments."])
    body = events(fastapi_test_client.post("/assistant/chat/stream", json={"message": "summarise", "workflow_id": 1}))
    kinds = [e["type"] for e in body]
    assert kinds == ["details", "token", "token", "token", "token", "final"]
    assert body[0]["source"] == "summary" and body[0]["model"] == "qwen2.5:0.5b"
    assert "[CRITICAL] Email in Phishing" in body[0]["details"]
    assert "".join(e["text"] for e in body if e["type"] == "token").startswith("A critical phishing email")
    final = body[-1]
    assert final["reply"] == "A critical phishing email with a spoofed sender was found. Start with its attachments."
    assert final["source"] == "summary" and final["model"] == "qwen2.5:0.5b" and final["details"] == body[0]["details"]
    call = FakeOllama.calls[0]
    assert call["stream"] is True and call["options"]["num_predict"] == 160 and "spoofed sender" in call["prompt"]
    assert call["options"]["stop"] == ["\nUser:", "\nAssistant:"] and call["options"]["repeat_penalty"] == 1.3


def test_guard_rejection_replaces_the_streamed_text_with_the_digest(fastapi_test_client, model, case):
    # Cites a number the findings do not contain: clean_briefing rejects it.
    model(["The email ", "contained 7 ", "malicious links that stole data."])
    body = events(fastapi_test_client.post("/assistant/chat/stream", json={"message": "summarise", "workflow_id": 1}))
    streamed = "".join(e["text"] for e in body if e["type"] == "token")
    final = body[-1]
    assert "7 malicious" in streamed
    assert final["type"] == "final" and final["reply"] != streamed
    assert final["reply"].startswith("Overall: CRITICAL") and final["model"] is None and final["details"] is None
    # Same answer as the non-streaming endpoint gives for the same model text.
    body_plain = fastapi_test_client.post("/assistant/chat", json={"message": "summarise", "workflow_id": 1}).json()
    assert body_plain["reply"] == final["reply"]


def test_streamed_briefing_is_cleaned_by_the_guards(fastapi_test_client, model, case):
    model(["**A critical** phishing email was found. ", "Check the sender. ", "Then the links. ", "Then the rest."])
    final = events(fastapi_test_client.post("/assistant/chat/stream",
                                            json={"message": "summarise", "workflow_id": 1}))[-1]
    assert final["reply"] == "A critical phishing email was found. Check the sender. Then the links."


def test_model_failure_falls_back_to_the_digest(fastapi_test_client, model, case):
    model(error=ConnectionError("ollama is down"))
    body = events(fastapi_test_client.post("/assistant/chat/stream", json={"message": "summarise", "workflow_id": 1}))
    assert [e["type"] for e in body] == ["details", "final"]
    assert body[-1]["reply"].startswith("Overall: CRITICAL")


def test_no_model_configured_gives_the_digest(fastapi_test_client, mocker, case):
    mocker.patch("api.v1.assistant._llm", return_value=(None, None))
    body = events(fastapi_test_client.post("/assistant/chat/stream", json={"message": "summarise", "workflow_id": 1}))
    assert [e["type"] for e in body] == ["details", "final"] and body[0]["model"] is None
    assert body[-1]["reply"].startswith("Overall: CRITICAL")


def test_other_providers_send_one_chunk(fastapi_test_client, mocker, case):
    mocker.patch("api.v1.assistant._llm", return_value=("vertexai", "gemini"))
    provider = mocker.MagicMock()
    provider.return_value.generate.return_value = "A critical phishing email was found. Check its sender first."
    mocker.patch("api.v1.assistant.manager.LLMManager").return_value.get_provider.return_value = provider
    body = events(fastapi_test_client.post("/assistant/chat/stream", json={"message": "summarise", "workflow_id": 1}))
    assert [e["type"] for e in body] == ["details", "token", "final"]
    assert body[-1]["reply"] == "A critical phishing email was found. Check its sender first."


def test_open_question_streams_and_refusal_becomes_the_fallback(fastapi_test_client, model):
    model(["Use **Upload** ", "in the case folder. ", "Files are hashed."])
    body = events(fastapi_test_client.post("/assistant/chat/stream", json={"message": "can the workflow canvas export bpmn diagrams"}))
    assert body[0] == {"type": "details", "source": "llm", "model": "qwen2.5:0.5b", "details": None}
    assert body[-1]["source"] == "llm" and body[-1]["reply"] == "Use **Upload** in the case folder. Files are hashed."
    assert FakeOllama.calls[-1]["options"]["num_predict"] == 120

    model(["I don't know that one. ", "Try the FAQ page or ask an admin."])
    body = events(fastapi_test_client.post("/assistant/chat/stream", json={"message": "can the workflow canvas export bpmn diagrams"}))
    assert body[-1]["source"] == "fallback" and body[-1]["suggestions"]
    assert any(e["type"] == "token" for e in body)


def test_stream_checks_access_like_chat(fastapi_test_client, mocker, folder_db_model):
    mocker.patch("api.v1.assistant.get_folder_from_db", return_value=folder_db_model)
    mocker.patch("api.v1.assistant.check_user_access", return_value=False)
    response = fastapi_test_client.post("/assistant/chat/stream", json={"message": "summarise", "folder_id": 1})
    assert response.status_code == 403 and response.json()["detail"] == "No access to folder"
    mocker.patch("api.v1.assistant.get_workflow_from_db", return_value=None)
    assert fastapi_test_client.post("/assistant/chat/stream",
                                    json={"message": "summarise", "workflow_id": 9}).status_code == 403


@pytest.mark.asyncio
async def test_generate_stream_times_out_and_stops_the_worker(mocker, monkeypatch):
    release = threading.Event()
    stopped = threading.Event()

    class Slow:
        def __init__(self, **_):
            self.client = self

        def generate(self, **_):
            yield {"response": "first "}
            release.wait(2)
            stopped.set()
            yield {"response": "late"}

    mocker.patch("api.v1.assistant.manager.LLMManager").return_value.get_provider.return_value = Slow
    monkeypatch.setattr(assistant_api, "LLM_TIMEOUT_SECONDS", 0.3)
    result = assistant_api._StreamResult()
    pieces = [p async for p in assistant_api._generate_stream("p", "s", 10, result, "ollama", "m")]
    release.set()
    assert pieces == ["first "] and result.ok is False
    assert stopped.wait(2)


def test_general_question_streams_and_the_final_is_cleaned(fastapi_test_client, model):
    model(["# Kerberoasting\n", "It cracks service tickets offline. ", "It cracks service tickets offline. ",
           "Watch for event 4769"])
    body = events(fastapi_test_client.post("/assistant/chat/stream", json={"message": "what is kerberoasting"}))
    assert body[0] == {"type": "details", "source": "general", "model": "qwen2.5:0.5b", "details": None}
    assert sum(e["type"] == "token" for e in body) == 4
    assert body[-1]["source"] == "general"
    assert body[-1]["reply"] == "Kerberoasting. It cracks service tickets offline."
    assert FakeOllama.calls[-1]["options"]["num_predict"] == 220


def test_case_question_streams_with_the_case_source(fastapi_test_client, model, case):
    model(["The reports show a spoofed sender in the phishing email."])
    body = events(fastapi_test_client.post("/assistant/chat/stream",
                                           json={"message": "who sent the email?", "workflow_id": 1}))
    assert body[0]["source"] == "case" and body[-1]["source"] == "case"
    assert "spoofed sender" in FakeOllama.calls[-1]["system"]
