# TetraTrace assistant API — b1tw1z:3
"""POST /api/v1/assistant/chat (and /chat/stream): greetings, FAQ, case/workflow summaries, local-model answers."""

import asyncio
import json
import logging
import threading
from dataclasses import dataclass

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from openrelik_ai_common.providers import manager
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from auth.common import get_current_active_user
from config import get_active_llm
from datastores.sql.crud.authz import check_user_access
from datastores.sql.crud.folder import get_folder_from_db, get_subfolders_from_db
from datastores.sql.crud.workflow import get_folder_workflows_from_db, get_workflow_from_db
from datastores.sql.database import get_db_connection
from datastores.sql.models.role import Role
from lib import assistant

from . import schemas

logger = logging.getLogger(__name__)
router = APIRouter()
public_router = APIRouter()  # no sign-in needed: the public FAQ page uses it

LLM_TIMEOUT_SECONDS = 90
# Small local models loop without a repeat penalty and, given a transcript, go on to write the
# user's next turn themselves: stop them there.
OLLAMA_OPTIONS = {"temperature": 0.2, "repeat_penalty": 1.3, "stop": ["\nUser:", "\nAssistant:"]}
MAX_WORKFLOWS = 100


class ChatTurn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=2000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    folder_id: int | None = None
    workflow_id: int | None = None
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)


class ChatResponse(BaseModel):
    reply: str
    source: str  # greeting | thanks | faq | summary | llm (app help) | general | case | fallback
    model: str | None = None
    details: str | None = None  # the grounded digest behind an AI summary
    suggestions: list[str] = []


def _collect_workflows(db, folder, depth=0):
    workflows = list(get_folder_workflows_from_db(db, folder.id))
    if depth < 3:
        for sub in get_subfolders_from_db(db, folder.id):
            if sub.is_deleted:
                continue
            workflows += _collect_workflows(db, sub, depth + 1)
            if len(workflows) >= MAX_WORKFLOWS:
                break
    return workflows[:MAX_WORKFLOWS]


def _llm():
    active = get_active_llm()
    if not active:
        return None, None
    return active["name"], active["config"]["model"]


async def _generate(prompt, system, max_tokens=160):
    provider_name, model = _llm()
    if not provider_name:
        return None, None

    def call():
        provider = manager.LLMManager().get_provider(provider_name)
        llm = provider(model_name=model, system_instructions=system, temperature=0.2)
        if provider_name == "ollama":
            # Small local models loop without an output cap and a repeat penalty, which the
            # provider's generate() does not expose.
            response = llm.client.generate(
                model=model, prompt=prompt, system=system,
                options=OLLAMA_OPTIONS | {"num_predict": max_tokens},
            )
            return llm.response_to_text(response)
        return llm.generate(prompt=prompt)

    try:
        text = await asyncio.wait_for(run_in_threadpool(call), LLM_TIMEOUT_SECONDS)
    # The provider can raise anything (connection, model missing, timeout): fall back quietly.
    except Exception as exc:  # pylint: disable=broad-except
        logger.warning("assistant: model call failed: %s", exc)
        return None, model
    return (text or "").strip() or None, model


@public_router.get("/faq")
def get_faq() -> list[dict]:
    """The built-in FAQ (the same answers the assistant gives)."""
    return assistant.public_faq()


@dataclass
class _ModelJob:
    """A reply that needs the model: the prompt and how to judge its answer."""

    kind: str  # "summary" | "app" | "general" | "case"
    prompt: str
    system: str
    max_tokens: int | None = None
    digest: str | None = None
    top: int = 0


async def _plan(request: ChatRequest, db: Session, current_user) -> tuple[ChatResponse | None, _ModelJob | None]:
    """Checks access and answers what needs no model; otherwise returns the model job.

    Raises 403 before anything is generated or streamed.
    """
    workflows = []
    if request.workflow_id is not None:
        workflow = get_workflow_from_db(db, request.workflow_id)
        if not workflow or not check_user_access(
            db, current_user, allowed_roles=[Role.VIEWER, Role.EDITOR, Role.OWNER], folder=workflow.folder
        ):
            raise HTTPException(status_code=403, detail="No access to workflow")
        workflows = [workflow]
    elif request.folder_id is not None:
        folder = get_folder_from_db(db, request.folder_id)
        if not folder or not check_user_access(
            db, current_user, allowed_roles=[Role.VIEWER, Role.EDITOR, Role.OWNER], folder=folder
        ):
            raise HTTPException(status_code=403, detail="No access to folder")
        workflows = _collect_workflows(db, folder)

    has_context = request.workflow_id is not None or request.folder_id is not None
    kind = assistant.classify(request.message, has_context)

    if kind == "greeting":
        return ChatResponse(reply=assistant.greeting_reply(current_user.display_name or current_user.username),
                            source="greeting", suggestions=assistant.SUGGESTIONS), None
    if kind == "thanks":
        return ChatResponse(reply="Any time. Ask me to summarise a case whenever you need it.", source="thanks"), None
    if kind == "faq":
        entry = assistant.match_faq(request.message)
        return ChatResponse(reply=entry["a"], source="faq"), None

    if kind == "summary":
        if not workflows:
            return ChatResponse(reply="There are no workflows here yet. Run a template on some evidence "
                                      "and ask me again.", source="summary"), None
        prompt, digest, top = assistant.briefing_prompt(workflows)
        if top < 40:
            return ChatResponse(reply=assistant.quiet_headline(workflows, top), source="summary",
                                details=digest), None
        return None, _ModelJob("summary", prompt, assistant.SUMMARY_INSTRUCTIONS, digest=digest, top=top)

    if kind == "app":
        # About TetraTrace but not in the FAQ: the model may answer only from the closest
        # help entries, or refuse.
        entries = assistant.related_faq(request.message)
        if not entries:
            return _fallback("app"), None
        return None, _ModelJob("app", f"Question: {request.message}",
                               assistant.SYSTEM_PROMPT + assistant.faq_facts(entries), max_tokens=120)

    # Anything else: the model answers from its own knowledge, with the open case's findings.
    facts = assistant.case_facts(workflows) if workflows else None
    history = [turn.model_dump() for turn in request.history]
    system, prompt = assistant.general_prompt(request.message, history, facts)
    return None, _ModelJob("case" if facts else "general", prompt, system, max_tokens=GENERAL_MAX_TOKENS,
                           digest=facts)


GENERAL_MAX_TOKENS = 220

FALLBACKS = {
    "app": "I could not find that in the TetraTrace help. The FAQ page covers the main tasks and an "
           "admin can help with your setup. Or try one of these:",
    "general": "The local model did not answer, so I can only use the FAQ and summarise cases right "
               "now. Try one of these:",
}


def _fallback(kind: str = "general") -> ChatResponse:
    return ChatResponse(reply=FALLBACKS["app" if kind == "app" else "general"], source="fallback",
                        suggestions=assistant.SUGGESTIONS)


def _finish(job: _ModelJob, text: str | None, model: str | None) -> ChatResponse:
    """The guards decide the final reply, whether the model's text was streamed or not."""
    if job.kind == "summary":
        briefing = assistant.clean_briefing(text, job.top, job.digest)
        if briefing:
            return ChatResponse(reply=briefing, source="summary", model=model, details=job.digest)
        return ChatResponse(reply=job.digest, source="summary")
    if job.kind == "app":
        text = assistant.sentences(text, 2) if text else None
        if text and "don't know" not in text.lower():
            return ChatResponse(reply=text, source="llm", model=model)
        return _fallback("app")
    answer = assistant.clean_general(text) if text else None
    if answer and job.kind == "case" and assistant.invents_case_details(answer, job.digest):
        answer = assistant.NOT_IN_FINDINGS  # named hosts or addresses the findings do not contain
    if answer:
        return ChatResponse(reply=answer, source=job.kind, model=model)
    return _fallback("general")


async def _run_job(job: _ModelJob):
    if job.max_tokens is None:
        return await _generate(job.prompt, job.system)
    return await _generate(job.prompt, job.system, max_tokens=job.max_tokens)


@router.post("/chat")
async def chat(
    request: ChatRequest,
    db: Session = Depends(get_db_connection),
    current_user: schemas.User = Depends(get_current_active_user),
) -> ChatResponse:
    response, job = await _plan(request, db, current_user)
    if response:
        return response
    text, model = await _run_job(job)
    return _finish(job, text, model)


# --- Streaming ----------------------------------------------------------------------
# POST /chat/stream answers with newline-delimited JSON (application/x-ndjson):
#   {"type": "details", "source": summary|llm|general|case, "model": ..., "details": <digest or null>}
#   {"type": "token", "text": "..."}          (repeated, as the model writes)
#   {"type": "final", "reply": ..., "source": ..., "model": ..., "details": ..., "suggestions": [...]}
# Replies that need no model (greetings, FAQ, quiet summaries, fallbacks) are one "final"
# event. The final event always carries the reply that passed the guards: if the guards
# reject the streamed text it is the digest or the fallback instead, and clients must
# replace what they showed with it.
STREAM_MAX_TOKENS = 160


def _ndjson(event: dict) -> bytes:
    return (json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8")


class _StreamResult:
    """How a streamed generation ended (ok is False after an error or a timeout)."""

    def __init__(self):
        self.ok = True


async def _generate_stream(prompt, system, max_tokens, result: _StreamResult, provider_name, model):
    """Yields text pieces as the model writes them.

    Ollama streams token by token; other providers give the whole answer as one piece.
    Sets result.ok to False if the model fails or runs past LLM_TIMEOUT_SECONDS (the
    caller then ignores the text, like the non-streaming path does).
    """
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()
    stop = threading.Event()
    done = object()

    def put(item):
        loop.call_soon_threadsafe(queue.put_nowait, item)

    def produce():
        try:
            provider = manager.LLMManager().get_provider(provider_name)
            llm = provider(model_name=model, system_instructions=system, temperature=0.2)
            if provider_name == "ollama":
                chunks = llm.client.generate(
                    model=model, prompt=prompt, system=system, stream=True,
                    options=OLLAMA_OPTIONS | {"num_predict": max_tokens},
                )
                for chunk in chunks:
                    if stop.is_set():
                        break
                    piece = chunk["response"] if chunk else ""
                    if piece:
                        put(piece)
            else:
                text = llm.generate(prompt=prompt)
                if text:
                    put(str(text))
        # The provider can raise anything (connection, model missing): fall back quietly.
        except Exception as exc:  # pylint: disable=broad-except
            put(exc)
        finally:
            put(done)

    loop.run_in_executor(None, produce)
    deadline = loop.time() + LLM_TIMEOUT_SECONDS
    try:
        while True:
            remaining = deadline - loop.time()
            if remaining <= 0:
                raise asyncio.TimeoutError
            item = await asyncio.wait_for(queue.get(), remaining)
            if item is done:
                return
            if isinstance(item, Exception):
                logger.warning("assistant: model stream failed: %s", item)
                result.ok = False
                return
            yield item
    except asyncio.TimeoutError:
        logger.warning("assistant: model stream timed out")
        result.ok = False
    finally:
        stop.set()  # finished, failed or the client went away: let the worker thread stop


@router.post("/chat/stream")
async def chat_stream(
    request: ChatRequest,
    db: Session = Depends(get_db_connection),
    current_user: schemas.User = Depends(get_current_active_user),
) -> StreamingResponse:
    """Like /chat, but streams the model's words as it writes them (NDJSON events)."""
    response, job = await _plan(request, db, current_user)  # access errors stay plain 403s

    async def events():
        if response:
            yield _ndjson({"type": "final", **response.model_dump()})
            return
        provider_name, model = _llm()
        yield _ndjson({"type": "details", "source": "llm" if job.kind == "app" else job.kind,
                       "model": model if provider_name else None,
                       "details": job.digest if job.kind == "summary" else None})
        text = None
        if provider_name:
            result, pieces = _StreamResult(), []
            async for piece in _generate_stream(job.prompt, job.system, job.max_tokens or STREAM_MAX_TOKENS,
                                                result, provider_name, model):
                pieces.append(piece)
                yield _ndjson({"type": "token", "text": piece})
            text = "".join(pieces).strip() if result.ok else None
        final = _finish(job, text or None, model)
        yield _ndjson({"type": "final", **final.model_dump()})

    return StreamingResponse(
        events(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
