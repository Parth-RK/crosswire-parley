"""Single Composition Root wiring adapters, repositories, and use cases."""

from __future__ import annotations

import secrets
from dataclasses import dataclass

from app.application.ports.chapters import ChapterCatalog
from app.application.ports.llm import LLMGateway
from app.application.services.barge_in import BargeInHandler
from app.application.services.call_session import SessionRegistry
from app.application.services.finops_guard import FinOpsGuard
from app.application.services.story_resolver import GenerateStoryService, StoryResolver
from app.application.services.turn_orchestrator import TurnOrchestrator
from app.application.services.verify_artifact import VerifyArtifactService
from app.bootstrap.config import Settings
from app.infrastructure.chapters.json_catalog import JsonChapterCatalog
from app.infrastructure.llm.litellm_gateway import LiteLLMGateway
from app.infrastructure.persistence.sqlite.database import Database
from app.infrastructure.persistence.sqlite.repositories import (
    SQLiteCustomStoryRepo,
    SQLiteDealSettlementRepo,
    SQLiteFinOpsRepo,
    SQLiteFlagRepo,
    SQLiteMemoryRepo,
    SQLiteRelationshipRepo,
    SQLiteSessionRepo,
)
from app.infrastructure.telemetry.latency import LatencyTelemetry
from app.infrastructure.telemetry.rate_limiter import SlidingWindowRateLimiter
from app.infrastructure.telemetry.ui_token import UITokenSigner
from app.infrastructure.twilio.token_issuer import TwilioTokenIssuer
from app.interfaces.ws.ui_bus import UIHub


@dataclass(slots=True)
class AppContainer:
    """Owns all concrete adapters and application services for one runtime."""

    settings: Settings
    db: Database
    chapters: ChapterCatalog
    llm: LLMGateway
    finops_repo: SQLiteFinOpsRepo
    memory_repo: SQLiteMemoryRepo
    relationship_repo: SQLiteRelationshipRepo
    session_repo: SQLiteSessionRepo
    flag_repo: SQLiteFlagRepo
    custom_story_repo: SQLiteCustomStoryRepo
    deal_repo: SQLiteDealSettlementRepo
    registry: SessionRegistry
    ui_hub: UIHub
    token_limiter: SlidingWindowRateLimiter
    story_limiter: SlidingWindowRateLimiter
    rotate_limiter: SlidingWindowRateLimiter
    token_issuer: TwilioTokenIssuer
    ui_token_signer: UITokenSigner
    latency: LatencyTelemetry
    finops_guard: FinOpsGuard
    story_resolver: StoryResolver
    generate_story: GenerateStoryService
    verify_artifact: VerifyArtifactService
    orchestrator: TurnOrchestrator

    @classmethod
    async def create(
        cls,
        settings: Settings,
        *,
        llm: LLMGateway | None = None,
        chapters: ChapterCatalog | None = None,
        ui_hub: UIHub | None = None,
    ) -> AppContainer:
        db = Database(settings.sqlite_path)
        await db.connect()

        try:
            catalog = chapters or JsonChapterCatalog(
                settings.chapters_dir,
                default_chapter_id=settings.default_chapter_id,
            )
            finops_repo = SQLiteFinOpsRepo(db)
            memory_repo = SQLiteMemoryRepo(db)
            relationship_repo = SQLiteRelationshipRepo(db)
            session_repo = SQLiteSessionRepo(
                db,
                finops_repo=finops_repo,
                memory_repo=memory_repo,
                relationship_repo=relationship_repo,
            )
            flag_repo = SQLiteFlagRepo(db)
            custom_story_repo = SQLiteCustomStoryRepo(db)
            deal_repo = SQLiteDealSettlementRepo(db)

            gateway = llm or LiteLLMGateway(
                fast_model=settings.fast_model,
                eval_model=settings.eval_model,
                fast_max_tokens=settings.fast_max_tokens,
                eval_max_tokens=settings.eval_max_tokens,
                disable_thinking=settings.disable_thinking,
            )
            registry = SessionRegistry(settings.max_concurrent_calls)
            hub = ui_hub or UIHub()
            limiter = SlidingWindowRateLimiter(
                settings.token_rate_limit_per_hour, window_sec=3600.0
            )
            story_limiter = SlidingWindowRateLimiter(
                settings.story_rate_limit_per_hour, window_sec=3600.0
            )
            rotate_limiter = SlidingWindowRateLimiter(10, window_sec=3600.0)
            token_issuer = TwilioTokenIssuer(
                account_sid=settings.twilio_account_sid,
                api_key_sid=settings.twilio_api_key_sid,
                api_key_secret=settings.twilio_api_key_secret,
                twiml_app_sid=settings.twilio_twiml_app_sid,
            )
            ui_secret = (
                settings.ui_token_secret
                or settings.twilio_auth_token
                or secrets.token_urlsafe(32)
            )
            ui_token_signer = UITokenSigner(ui_secret)
            latency = LatencyTelemetry(
                enabled=settings.telemetry_log_latency,
                target_ttfb_ms=settings.latency_target_ttfb_ms,
                warn_ttfb_ms=settings.latency_warn_ttfb_ms,
            )
            finops_guard = FinOpsGuard(
                finops_repo=finops_repo,
                flag_repo=flag_repo,
                registry=registry,
                max_daily_seconds_per_caller=settings.max_daily_seconds_per_caller,
                max_concurrent_calls=settings.max_concurrent_calls,
            )
            story_resolver = StoryResolver(custom_story_repo=custom_story_repo)
            generate_story_service = GenerateStoryService(
                chapters=catalog,
                generator=gateway,  # type: ignore[arg-type]
                custom_story_repo=custom_story_repo,
            )
            verify_service = VerifyArtifactService(
                session_repo=session_repo,
                chapters=catalog,
                story_resolver=story_resolver,
            )
            orchestrator = TurnOrchestrator(
                llm=gateway,
                chapters=catalog,
                session_repo=session_repo,
                memory_repo=memory_repo,
                relationship_repo=relationship_repo,
                registry=registry,
                ui_bus=hub,
                barge_in=BargeInHandler(),
                story_resolver=story_resolver,
                idle_warn_sec=settings.idle_silence_warn_sec,
                idle_hangup_sec=settings.idle_silence_hangup_sec,
                pstn_max_duration_sec=settings.pstn_max_duration_sec,
                eval_wait_ms=settings.eval_wait_ms,
                on_turn_metrics=latency.record,
            )
            return cls(
                settings=settings,
                db=db,
                chapters=catalog,
                llm=gateway,
                finops_repo=finops_repo,
                memory_repo=memory_repo,
                relationship_repo=relationship_repo,
                session_repo=session_repo,
                flag_repo=flag_repo,
                custom_story_repo=custom_story_repo,
                deal_repo=deal_repo,
                registry=registry,
                ui_hub=hub,
                token_limiter=limiter,
                story_limiter=story_limiter,
                rotate_limiter=rotate_limiter,
                token_issuer=token_issuer,
                ui_token_signer=ui_token_signer,
                latency=latency,
                finops_guard=finops_guard,
                story_resolver=story_resolver,
                generate_story=generate_story_service,
                verify_artifact=verify_service,
                orchestrator=orchestrator,
            )
        except Exception:
            await db.close()
            raise

    async def close(self) -> None:
        await self.db.close()
