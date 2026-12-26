# TetraTrace assistant API — b1tw1z:3
"""POST /api/v1/assistant/chat: greetings, FAQ, case/workflow summaries, local-model answers."""

import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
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
    source: str  # greeting | thanks | faq | summary | llm | fallback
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
                options={"temperature": 0.2, "num_predict": max_tokens, "repeat_penalty": 1.3},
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


@router.post("/chat")
async def chat(
    request: ChatRequest,
    db: Session = Depends(get_db_connection),
    current_user: schemas.User = Depends(get_current_active_user),
) -> ChatResponse:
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
                            source="greeting", suggestions=assistant.SUGGESTIONS)
    if kind == "thanks":
        return ChatResponse(reply="Any time. Ask me to summarise a case whenever you need it.", source="thanks")
    if kind == "faq":
        entry = assistant.match_faq(request.message)
        return ChatResponse(reply=entry["a"], source="faq")

    if kind == "summary":
        if not workflows:
            return ChatResponse(reply="There are no workflows here yet. Run a template on some evidence "
                                      "and ask me again.", source="summary")
        prompt, digest, top = assistant.briefing_prompt(workflows)
        if top < 40:
            return ChatResponse(reply=assistant.quiet_headline(workflows, top), source="summary", details=digest)
        text, model = await _generate(prompt, assistant.SUMMARY_INSTRUCTIONS)
        briefing = assistant.clean_briefing(text, top, digest)
        if briefing:
            return ChatResponse(reply=briefing, source="summary", model=model, details=digest)
        return ChatResponse(reply=digest, source="summary")

    # Open question: the model may answer only from the closest help entries, or refuse.
    entries = assistant.related_faq(request.message)
    text = None
    if entries:
        text, model = await _generate(f"Question: {request.message}",
                                      assistant.SYSTEM_PROMPT + assistant.faq_facts(entries), max_tokens=120)
        text = assistant.sentences(text, 2) if text else None
    if text and "don't know" not in text.lower():
        return ChatResponse(reply=text, source="llm", model=model)
    return ChatResponse(
        reply="I can answer questions about using TetraTrace and summarise the case you have open. "
              "Try one of these:",
        source="fallback", suggestions=assistant.SUGGESTIONS,
    )
