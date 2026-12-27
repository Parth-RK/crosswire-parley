"""POST /twiml, POST /voice, and POST /twilio/call-status."""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response

from app.application.ports.chapters import ChapterCatalog, ChapterNotFoundError
from app.application.services.call_session import SessionRegistry
from app.application.services.finops_guard import FinOpsGuard
from app.application.services.story_resolver import StoryResolver
from app.bootstrap.config import Settings
from app.domain.models.chapter import ChapterProfile
from app.domain.models.state import ClientType, Difficulty
from app.domain.services.identity import recency_bucket
from app.infrastructure.persistence.sqlite.repositories import (
    SQLiteMemoryRepo,
    SQLiteRelationshipRepo,
    SQLiteSessionRepo,
)
from app.infrastructure.twilio.twiml_builder import (
    build_blocked_twiml,
    build_conversation_relay_twiml,
)
from app.interfaces.http.dependencies import (
    get_chapters,
    get_finops_guard,
    get_memory_repo,
    get_registry,
    get_relationship_repo,
    get_session_repo,
    get_settings,
    get_story_resolver,
    require_twilio_signature,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["twiml"])


def _first(form: Any, *keys: str) -> str:
    for key in keys:
        value = form.get(key)
        if value not in (None, ""):
            return str(value).strip()
    return ""


def _parse_difficulty(raw: str, default: Difficulty) -> Difficulty:
    try:
        return Difficulty(raw.strip().upper())
    except (AttributeError, ValueError):
        return default


def _parse_client_type(raw: str, from_number: str) -> ClientType:
    if raw in {client.value for client in ClientType}:
        return ClientType(raw)
    if from_number.lower().startswith("client:"):
        return ClientType.BROWSER_SDK
    return ClientType.US_PSTN


def _resolve_chapter(chapters: ChapterCatalog, chapter_id: str) -> ChapterProfile:
    if chapter_id:
        try:
            return chapters.get(chapter_id)
        except ChapterNotFoundError:
            pass
    return chapters.default_chapter()


def _blocked(reason: str, chapter: ChapterProfile | None = None) -> Response:
    logger.info("Blocking inbound call: %s", reason)
    return Response(
        content=build_blocked_twiml(chapter),
        media_type="application/xml",
    )


@router.post("/twiml", dependencies=[Depends(require_twilio_signature)])
async def twiml(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    chapters: Annotated[ChapterCatalog, Depends(get_chapters)],
    guard: Annotated[FinOpsGuard, Depends(get_finops_guard)],
    memory_repo: Annotated[SQLiteMemoryRepo, Depends(get_memory_repo)],
    relationship_repo: Annotated[
        SQLiteRelationshipRepo, Depends(get_relationship_repo)
    ],
    story_resolver: Annotated[StoryResolver, Depends(get_story_resolver)],
) -> Response:
    """Return ConversationRelay TwiML or an in-character blocked hangup."""
    form = await request.form()
    chapter_id = _first(form, "chapter_id") or request.query_params.get("chapter_id", "")
    chapter = _resolve_chapter(chapters, chapter_id)

    from_number = _first(form, "From", "from")
    caller_id = _first(form, "caller_id") or from_number or "unknown"
    call_sid = _first(form, "CallSid", "callSid")
    story_id = _first(form, "story_id") or request.query_params.get("story_id", "") or None

    admission = await guard.can_accept_call(caller_id, call_sid=call_sid)
    if not admission.allowed:
        return _blocked(admission.reason, chapter)

    client_type = _parse_client_type(_first(form, "client_type"), from_number)
    difficulty = _parse_difficulty(
        _first(form, "difficulty") or request.query_params.get("difficulty", ""),
        chapter.default_difficulty,
    )

    story = await story_resolver.resolve(
        chapter, story_id=story_id, caller_id=caller_id
    )
    is_custom = story is not None and story.source == "custom"
    memory_key = chapter.memory_scope_key(story)
    rel = await relationship_repo.get_relationship(caller_id, chapter.chapter_id)
    memory = (
        await memory_repo.get_caller_memory(caller_id, memory_key)
        if not is_custom
        else None
    )
    recency, _ = recency_bucket(
        (memory.last_call_ended_at if memory is not None else None)
        or rel.last_call_ended_at
    )
    diff_cfg = chapter.difficulty_config(difficulty)
    greeting = chapter.resolve_opening_line(
        difficulty,
        memory.last_outcome if memory is not None else None,
        memory.exposed_weaknesses if memory is not None else None,
        story=story,
        known_name=rel.known_name,
        recency=recency,
        intel_verified=memory.last_intel_verified if memory is not None else False,
        last_verdict_code=(
            memory.last_verdict_code
            if memory is not None and memory.last_intel_verified
            else None
        ),
    )
    voice = diff_cfg.voice_id or settings.voice_ids[difficulty.value]

    xml = build_conversation_relay_twiml(
        chapter=chapter,
        base_url=settings.base_url,
        relay_ws_url=settings.relay_ws_url,
        voice=voice,
        greeting=greeting,
        difficulty=difficulty,
        caller_id=caller_id,
        client_type=client_type,
        story_id=story.story_id if story is not None else None,
    )
    return Response(content=xml, media_type="application/xml")


@router.post("/voice", dependencies=[Depends(require_twilio_signature)])
async def voice(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    chapters: Annotated[ChapterCatalog, Depends(get_chapters)],
    guard: Annotated[FinOpsGuard, Depends(get_finops_guard)],
    memory_repo: Annotated[SQLiteMemoryRepo, Depends(get_memory_repo)],
    relationship_repo: Annotated[
        SQLiteRelationshipRepo, Depends(get_relationship_repo)
    ],
    story_resolver: Annotated[StoryResolver, Depends(get_story_resolver)],
) -> Response:
    """Compatibility alias for Twilio Voice URL configurations using /voice."""
    return await twiml(
        request,
        settings=settings,
        chapters=chapters,
        guard=guard,
        memory_repo=memory_repo,
        relationship_repo=relationship_repo,
        story_resolver=story_resolver,
    )


_HANGUP_TWIML = '<?xml version="1.0" encoding="UTF-8"?>\n<Response><Hangup/></Response>'


@router.post(
    "/twilio/call-status",
    dependencies=[Depends(require_twilio_signature)],
)
async def call_status(
    request: Request,
    session_repo: Annotated[SQLiteSessionRepo, Depends(get_session_repo)],
    registry: Annotated[SessionRegistry, Depends(get_registry)],
) -> Response:
    """Persist Twilio's call duration, release the session, and return hangup TwiML."""
    form = await request.form()
    call_sid = _first(form, "CallSid", "callSid")
    if not call_sid:
        return Response(content=_HANGUP_TWIML, media_type="application/xml")

    try:
        duration = int(float(_first(form, "CallDuration", "callDuration") or "0"))
    except ValueError:
        duration = 0

    await session_repo.record_call_duration(call_sid, max(0, duration))
    await registry.remove(call_sid)
    return Response(content=_HANGUP_TWIML, media_type="application/xml")
