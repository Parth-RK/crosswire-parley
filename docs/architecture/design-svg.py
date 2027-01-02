import os
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

if os.path.exists("crosswire-parley-architecture.svg"):
    os.remove("crosswire-parley-architecture.svg")

fig, ax = plt.subplots(figsize=(16, 9.6), dpi=180)
fig.patch.set_facecolor("#060a0c")
ax.set_facecolor("#060a0c")
ax.set_xlim(0, 1600)
ax.set_ylim(0, 960)
ax.invert_yaxis()
ax.axis("off")

for y in range(80, 960, 80):
    ax.axhline(y, color="#0f181d", lw=0.7, zorder=0)
for x in range(80, 1600, 80):
    ax.axvline(x, color="#0f181d", lw=0.7, zorder=0)

def box(x, y, w, h, fc="#0f191e", ec="#2a3d47", lw=1.4, r=8, z=2):
    p = FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}",
                       facecolor=fc, edgecolor=ec, linewidth=lw, zorder=z)
    ax.add_patch(p)

def txt(x, y, s, size=10, color="#c2d6ce", weight="normal", ha="left", va="center", family="DejaVu Sans", z=5):
    ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, ha=ha, va=va, fontfamily=family, zorder=z)

def arrow(x1, y1, x2, y2, color="#58ffa1", lw=1.8, style="-|>", ls="-", rad=0.0, z=4):
    a = FancyArrowPatch((x1, y1), (x2, y2),
                        connectionstyle=f"arc3,rad={rad}",
                        arrowstyle=style, mutation_scale=13,
                        color=color, linewidth=lw, linestyle=ls, zorder=z)
    ax.add_patch(a)

# Header
box(30, 18, 1540, 68, fc="#0b1216", ec="#24343c", lw=1.5)
txt(54, 42, "CROSSWIRE PARLEY: SYSTEM ARCHITECTURE", size=17, color="#58ffa1", weight="bold", family="DejaVu Sans Mono")
txt(54, 67, "Clean Architecture (Hexagonal) · Twilio ConversationRelay + Voice JS SDK · Bounded Perceive-then-Speak Dual-LLM · VOI Deal Desk · SQLite WAL", size=9.5, color="#9ab7ab")
box(1340, 34, 210, 34, fc="#10241a", ec="#58ffa1", lw=1.1, r=5)
txt(1445, 51, "SINGLE DOCKER CONTAINER", size=9, color="#58ffa1", weight="bold", ha="center", family="DejaVu Sans Mono")

# ZONE 1: CALLER / JUDGE EDGE
box(30, 108, 276, 438, fc="#0a1114", ec="#2a3d47", lw=1.5)
txt(52, 130, "1. CALLER / JUDGE EDGE", size=10, color="#c2d6ce", weight="bold", family="DejaVu Sans Mono")

box(54, 154, 234, 204, fc="#0f191e", ec="#58ffa1", lw=1.4)
txt(171, 175, "React 18 + Vite Companion UI", size=9.5, color="#ffffff", weight="bold", ha="center")
txt(171, 195, "@twilio/voice-sdk (WebRTC)", size=8.8, color="#58ffa1", weight="bold", ha="center", family="DejaVu Sans Mono")
for i, line in enumerate([
    "• Live PsychMeters & AuctionTimer",
    "• VOI Deal Desk & Escrow Staging",
    "• Story Selector & Custom Plots",
    "• Identity Memory & Rotation",
    "• CRT Decrypt Terminal & Dossier",
    "• DTMF 0–9 / * / # Keypad",
    "• Served statically by FastAPI (/)"
]):
    txt(66, 219 + i * 20, line, size=8.2, color="#c2d6ce")

box(54, 378, 234, 150, fc="#0f191e", ec="#60a5fa", lw=1.4)
txt(171, 400, "US Inbound PSTN Caller", size=9.8, color="#ffffff", weight="bold", ha="center")
txt(171, 420, "Direct +1 Phone Dial-In", size=8.8, color="#60a5fa", weight="bold", ha="center", family="DejaVu Sans Mono")
for i, line in enumerate([
    "• Inbound-only (zero toll fraud)",
    "• Defaults to MEDIUM tier",
    "• 240s PSTN duration cap",
    "• Caller ID = E.164 phone"
]):
    txt(66, 446 + i * 20, line, size=8.2, color="#c2d6ce")

# ZONE 2: TWILIO CLOUD EDGE
box(30, 574, 276, 358, fc="#0a1114", ec="#993b3b", lw=1.5)
txt(52, 596, "2. TWILIO CLOUD EDGE", size=10, color="#ff9a9a", weight="bold", family="DejaVu Sans Mono")

box(54, 620, 234, 182, fc="#171014", ec="#ff5d5d", lw=1.4)
txt(171, 641, "Twilio ConversationRelay", size=10, color="#ffffff", weight="bold", ha="center")
for i, line in enumerate([
    "• STT: Deepgram nova-3-general",
    "• TTS: ElevenLabs v4 (4 accents)",
    "• Auto Multilingual (lang='multi')",
    "• eotThreshold=0.8 · turnMin=300ms",
    "• ignoreBackchannel=true",
    "• Native Barge-In (interrupt frame)",
    "• TwiML App + DTMF detection"
]):
    txt(66, 665 + i * 19.5, line, size=8.1, color="#ffd2d2" if i < 3 else "#c2d6ce")

box(54, 818, 234, 98, fc="#171014", ec="#e8c46a", lw=1.4)
txt(171, 838, "Twilio Usage Triggers", size=9.8, color="#ffffff", weight="bold", ha="center")
txt(66, 861, "• $10 Soft Alert → WARNING log", size=8.2, color="#e8c46a")
txt(66, 881, "• $18 Hard Kill → SQLite Flag", size=8.2, color="#ff5d5d")
txt(66, 901, "• Signed X-Twilio-Signature POST", size=8.0, color="#9ab7ab")

# ZONE 3: FASTAPI BACKEND CONTAINER
box(360, 108, 864, 824, fc="#091014", ec="#2f7a53", lw=1.6)
txt(380, 130, "3. FASTAPI + UVICORN BACKEND (SINGLE CONTAINER · CLEAN ARCHITECTURE)", size=10, color="#58ffa1", weight="bold", family="DejaVu Sans Mono")

# Interfaces subzone
box(378, 152, 248, 558, fc="#0d161b", ec="#2c444f", lw=1.1)
txt(392, 172, "INTERFACES (HTTP / WS)", size=8.8, color="#9ab7ab", weight="bold", family="DejaVu Sans Mono")

box(392, 190, 220, 188, fc="#111d24", ec="#60a5fa", lw=1.2, r=6)
txt(502, 208, "HTTP Controllers", size=9.6, color="#ffffff", weight="bold", ha="center")
for i, line in enumerate([
    "• GET /token (VoiceGrant + ui_token)",
    "• POST /twiml, /voice (Signed TwiML)",
    "• POST /api/deal/stage-escrow",
    "• POST /api/verify-intel & status",
    "• GET /api/chapters & /health",
    "• POST /api/custom-story",
    "• GET /api/caller-memory & rotate",
    "• POST /twilio/usage-trigger & status"
]):
    txt(401, 230 + i * 18, line, size=7.6, color="#e8c46a" if i == 7 else "#c2d6ce")

box(392, 392, 220, 114, fc="#111d24", ec="#58ffa1", lw=1.2, r=6)
txt(502, 411, "WS /ws/ui/{caller_id}", size=9.6, color="#ffffff", weight="bold", ha="center")
for i, line in enumerate([
    "• HMAC ui_token auth (1008 fail)",
    "• Live STATE_UPDATE diffs",
    "• TRANSCRIPT & SESSION_ENDED",
    "• In-memory UIHub fan-out"
]):
    txt(401, 433 + i * 18, line, size=7.8, color="#58ffa1" if i == 0 else "#c2d6ce")

box(392, 520, 220, 126, fc="#111d24", ec="#ff5d5d", lw=1.2, r=6)
txt(502, 539, "WS /ws/relay", size=9.6, color="#ffffff", weight="bold", ha="center")
for i, line in enumerate([
    "• X-Twilio-Signature handshake",
    "• In: setup, prompt, interrupt, dtmf",
    "• Out: text tokens (lang='multi')",
    "• Non-interruptible terminal end",
    "• Strict Pydantic frame schemas"
]):
    txt(401, 561 + i * 17.5, line, size=7.8, color="#ff9a9a" if i == 0 else "#c2d6ce")

box(392, 658, 220, 38, fc="#111d24", ec="#475569", lw=1.0, r=6)
txt(502, 677, "CLI Simulator & Red-Team Harness", size=8.0, color="#9ab7ab", weight="bold", ha="center")

# Application subzone
box(644, 152, 268, 558, fc="#0d161b", ec="#2c444f", lw=1.1)
txt(658, 172, "APPLICATION (USE CASES)", size=8.8, color="#9ab7ab", weight="bold", family="DejaVu Sans Mono")

box(658, 190, 240, 188, fc="#111d24", ec="#58ffa1", lw=1.3, r=6)
txt(778, 208, "TurnOrchestrator", size=9.8, color="#ffffff", weight="bold", ha="center")
txt(669, 229, "Bounded Perceive-then-Speak:", size=8.1, color="#58ffa1", weight="bold")
for i, line in enumerate([
    "1. Launch Slow Evaluator (JSON)",
    "2. Wait <= 550ms (1200ms terminal)",
    "3. Apply domain state under Lock",
    "4. Stream Fast reply (<650 tok)",
    "• Stale-turn guard on late eval",
    "• SessionRegistry (max 3 calls)",
    "• LatencyTelemetry (TTFB stats)"
]):
    txt(669, 249 + i * 18, line, size=7.9, color="#c2d6ce" if i < 4 else "#9ab7ab")

box(658, 392, 240, 94, fc="#111d24", ec="#ff5d5d", lw=1.2, r=6)
txt(778, 411, "BargeInHandler (5-Step)", size=9.6, color="#ffffff", weight="bold", ha="center")
txt(669, 433, "• Cancel active_llm_task & abort", size=7.9, color="#c2d6ce")
txt(669, 452, "• Truncate history to heard speech:", size=7.9, color="#c2d6ce")
txt(669, 471, "  '[INTERRUPTED BY CALLER]'", size=7.9, color="#ff9a9a", family="DejaVu Sans Mono")

box(658, 500, 240, 94, fc="#111d24", ec="#e8c46a", lw=1.2, r=6)
txt(778, 519, "Timers & FinOpsGuard", size=9.6, color="#ffffff", weight="bold", ha="center")
txt(669, 541, "• AuctionTimer (180s–420s preempt)", size=7.9, color="#c2d6ce")
txt(669, 560, "• IdleSilenceWatcher (15s / 30s)", size=7.9, color="#c2d6ce")
txt(669, 579, "• Kill-switch & 600s/day UTC cap", size=7.9, color="#e8c46a")

box(658, 608, 240, 88, fc="#111d24", ec="#60a5fa", lw=1.2, r=6)
txt(778, 626, "Story & Verify Services", size=9.6, color="#ffffff", weight="bold", ha="center")
txt(669, 647, "• StoryResolver (Preset + 24h Custom)", size=7.8, color="#c2d6ce")
txt(669, 665, "• GenerateStoryService (anti-leak)", size=7.8, color="#c2d6ce")
txt(669, 683, "• VerifyArtifactService + Dossier", size=7.8, color="#c2d6ce")

# Pure Domain subzone
box(930, 152, 274, 558, fc="#0d161b", ec="#2f7a53", lw=1.1)
txt(944, 172, "PURE DOMAIN (ZERO VENDOR DEPS)", size=8.4, color="#58ffa1", weight="bold", family="DejaVu Sans Mono")

box(944, 190, 246, 152, fc="#111d24", ec="#58ffa1", lw=1.2, r=6)
txt(1067, 208, "Psych Engine (Deterministic)", size=9.6, color="#ffffff", weight="bold", ha="center")
for i, line in enumerate([
    "• Compliance, Suspicion, Patience,",
    "  Leverage (Voss/Cialdini/Kirschner)",
    "• 12 active + 3 terminal tactics",
    "• ASR clarity shield & typed memory",
    "• Injection guard -> FRAME_CONTROL",
    "• LLM never mutates StateVector"
]):
    txt(954, 230 + i * 18, line, size=7.9, color="#58ffa1" if i == 5 else "#c2d6ce")

box(944, 356, 246, 130, fc="#111d24", ec="#e8c46a", lw=1.2, r=6)
txt(1067, 374, "VOI Economics & Escrow", size=9.6, color="#ffffff", weight="bold", ha="center")
for i, line in enumerate([
    "• EVSI clearing price & ZOPA bounds",
    "• FX/unit parser (k/m/lakh/crore)",
    "• Cheap-talk payment bluff guard",
    "• Two-Pillar Win: Trust + Escrow PIN",
    "• Post-win S / A / B / C deal grade"
]):
    txt(954, 396 + i * 18, line, size=7.9, color="#e8c46a" if i == 3 else "#c2d6ce")

box(944, 500, 246, 94, fc="#111d24", ec="#60a5fa", lw=1.2, r=6)
txt(1067, 519, "Identity & Relationship", size=9.6, color="#ffffff", weight="bold", ha="center")
txt(954, 541, "• 6 trust stages (BURNED->INNER)", size=7.9, color="#c2d6ce")
txt(954, 560, "• Name sanitizer & swap detection", size=7.9, color="#c2d6ce")
txt(954, 579, "• Callback recency buckets", size=7.9, color="#c2d6ce")

box(944, 608, 246, 88, fc="#111d24", ec="#9ab7ab", lw=1.2, r=6)
txt(1067, 626, "Sanitizer & Fuzzy Verifier", size=9.6, color="#ffffff", weight="bold", ha="center")
txt(954, 647, "• StreamingSanitizer (28w hard cap)", size=7.9, color="#c2d6ce")
txt(954, 665, "• Contraction-aware banned phrases", size=7.9, color="#c2d6ce")
txt(954, 683, "• rapidfuzz >= 85% + digit-to-words", size=7.9, color="#c2d6ce")

# Infrastructure & Persistence
box(378, 726, 826, 190, fc="#0d161b", ec="#2c444f", lw=1.1)
txt(392, 746, "INFRASTRUCTURE ADAPTERS & PERSISTENT STORAGE", size=8.8, color="#9ab7ab", weight="bold", family="DejaVu Sans Mono")

box(394, 764, 442, 136, fc="#111d24", ec="#e8c46a", lw=1.3, r=6)
txt(615, 783, "SQLite WAL (/data/broker.db · aiosqlite)", size=9.8, color="#ffffff", weight="bold", ha="center")
for i, line in enumerate([
    "• caller_finops (cross-chapter 600s/day UTC cap)",
    "• caller_relationships (chapter-wide trust & known_name)",
    "• caller_chapter_memory (preset story history & weaknesses)",
    "• call_sessions · deal_settlements (idempotent escrow)",
    "• custom_stories (24h TTL) · system_flags (kill_switch_active)"
]):
    txt(406, 807 + i * 19, line, size=8.0, color="#e8c46a" if i == 4 else "#c2d6ce")

box(854, 764, 334, 136, fc="#111d24", ec="#58ffa1", lw=1.2, r=6)
txt(1021, 783, "Declarative Chapter Catalog", size=9.8, color="#ffffff", weight="bold", ha="center")
txt(866, 807, "chapters/*.json (the_broker.json)", size=8.2, color="#58ffa1", family="DejaVu Sans Mono")
for i, line in enumerate([
    "• ChapterProfile (WHO): persona, 4 tiers,",
    "  15 tactics, voice traits, banned phrases",
    "• StoryPack (WHAT): briefs, VOI pricing,",
    "  tier overlays, 20+ secret IntelLeads"
]):
    txt(866, 828 + i * 17.5, line, size=8.0, color="#c2d6ce")

# ZONE 4: LITELLM DUAL-PATH ROUTER
box(1280, 108, 290, 544, fc="#0a1114", ec="#3b6ea5", lw=1.5)
txt(1298, 130, "4. LITELLM ROUTER", size=10, color="#93c5fd", weight="bold", family="DejaVu Sans Mono")
txt(1298, 148, "Model-Agnostic Gateway", size=8.5, color="#9ab7ab")

box(1298, 174, 254, 138, fc="#0f1b24", ec="#58ffa1", lw=1.4)
txt(1425, 195, "Fast Path (Streaming)", size=9.8, color="#ffffff", weight="bold", ha="center")
txt(1425, 214, "FAST_MODEL (<800ms TTFB)", size=8.4, color="#58ffa1", weight="bold", ha="center", family="DejaVu Sans Mono")
for i, line in enumerate([
    "• Streaming spoken dialogue",
    "• <25w target (28w hard cap)",
    "• Matches caller language",
    "• Voice actor only (no state)"
]):
    txt(1310, 237 + i * 18, line, size=8.1, color="#c2d6ce")

box(1298, 330, 254, 144, fc="#0f1b24", ec="#e8c46a", lw=1.4)
txt(1425, 351, "Slow Path (Evaluator)", size=9.8, color="#ffffff", weight="bold", ha="center")
txt(1425, 370, "EVAL_MODEL (Strict JSON)", size=8.4, color="#e8c46a", weight="bold", ha="center", family="DejaVu Sans Mono")
for i, line in enumerate([
    "• Move, tone & situational signals",
    "• OfferExtraction & PIN detection",
    "• Conflict & typed memory updates",
    "• Private read + probe target"
]):
    txt(1310, 394 + i * 18, line, size=8.1, color="#c2d6ce")

box(1298, 492, 254, 140, fc="#0f1b24", ec="#60a5fa", lw=1.4)
txt(1425, 513, "Custom Story Architect", size=9.8, color="#ffffff", weight="bold", ha="center")
txt(1425, 532, "On-Demand StoryPack JSON", size=8.4, color="#60a5fa", weight="bold", ha="center", family="DejaVu Sans Mono")
for i, line in enumerate([
    "• Hot-swap providers via .env:",
    "  Gemini 2.5 Flash · OpenAI",
    "  Claude · Local Ollama / vLLM",
    "• Validated with anti-leak guards"
]):
    txt(1310, 556 + i * 18, line, size=8.1, color="#c2d6ce")

# LEGEND BOX
box(1280, 676, 290, 256, fc="#0a1114", ec="#2a3d47", lw=1.2)
txt(1298, 698, "DATA & SECURITY FLOWS", size=9.2, color="#c2d6ce", weight="bold", family="DejaVu Sans Mono")
legend_items = [
    ("#58ffa1", "Real-time State / Stream"),
    ("#ff5d5d", "Twilio Voice & Relay WS"),
    ("#60a5fa", "REST API / Token / Escrow"),
    ("#e8c46a", "Eval / FinOps / Persistence"),
]
for i, (col, label) in enumerate(legend_items):
    y = 730 + i * 30
    arrow(1298, y, 1344, y, color=col, lw=2.0)
    txt(1354, y, label, size=8.4, color="#c2d6ce")

txt(1298, 864, "Security Invariants:", size=8.5, color="#9ab7ab", weight="bold")
txt(1298, 884, "• X-Twilio-Signature (HTTP + WS)", size=8, color="#c2d6ce")
txt(1298, 902, "• HMAC ui_token + Idempotency-Key", size=8, color="#c2d6ce")
txt(1298, 920, "• AST check: domain/ & application/", size=8, color="#58ffa1")

# ARROWS (routed cleanly without crossing any text!)
arrow(288, 224, 390, 224, color="#60a5fa", lw=2.0)
txt(339, 212, "REST / Escrow", size=7.6, color="#93c5fd", ha="center")

# Browser <-> WS UI
ax.plot([288, 322, 322, 390], [326, 326, 448, 448], color="#58ffa1", lw=1.8, zorder=3)
arrow(380, 448, 392, 448, color="#58ffa1", lw=1.8)
arrow(298, 326, 286, 326, color="#58ffa1", lw=1.8)
box(301, 378, 42, 18, fc="#060a0c", ec="#060a0c", lw=0, r=2, z=4)
txt(322, 387, "WS UI", size=7.4, color="#58ffa1", ha="center", weight="bold")

# Browser -> ConversationRelay (WebRTC) routed cleanly in left gutter x=41
ax.plot([54, 41, 41, 41, 108, 108], [260, 260, 558, 558, 558, 616], color="#ff5d5d", lw=1.8, ls="--", zorder=3)
arrow(108, 608, 108, 620, color="#ff5d5d", lw=1.8)
box(56, 549, 104, 18, fc="#060a0c", ec="#060a0c", lw=0, r=2, z=4)
txt(108, 558, "WebRTC Audio", size=7.8, color="#ff9a9a", ha="center")

# PSTN -> ConversationRelay
arrow(218, 528, 218, 618, color="#ff5d5d", lw=1.8)
box(176, 549, 84, 18, fc="#060a0c", ec="#060a0c", lw=0, r=2, z=4)
txt(218, 558, "PSTN Voice", size=7.8, color="#ff9a9a", ha="center")

# ConversationRelay <-> WS /ws/relay
ax.plot([288, 334, 334, 390], [678, 678, 582, 582], color="#ff5d5d", lw=2.0, zorder=3)
arrow(380, 582, 392, 582, color="#ff5d5d", lw=2.0)
arrow(298, 678, 286, 678, color="#ff5d5d", lw=2.0)

# Usage Triggers -> HTTP
ax.plot([288, 348, 348, 390], [866, 866, 354, 354], color="#e8c46a", lw=1.6, ls="--", zorder=3)
arrow(380, 354, 392, 354, color="#e8c46a", lw=1.6)

# Internal Container Arrows
arrow(612, 282, 656, 282, color="#60a5fa", lw=1.8)
arrow(656, 448, 612, 448, color="#58ffa1", lw=1.8)
ax.plot([612, 634, 634, 656], [580, 580, 332, 332], color="#ff5d5d", lw=1.8, zorder=3)
arrow(648, 332, 658, 332, color="#ff5d5d", lw=1.8)
arrow(620, 580, 610, 580, color="#ff5d5d", lw=1.8)

arrow(898, 274, 942, 274, color="#58ffa1", lw=1.8)
arrow(898, 426, 942, 426, color="#e8c46a", lw=1.8)
arrow(898, 650, 942, 650, color="#9ab7ab", lw=1.8)

arrow(778, 696, 778, 762, color="#e8c46a", lw=1.8, style="<|-|>")
arrow(1067, 762, 1067, 696, color="#58ffa1", lw=1.8)

# Container <-> LiteLLM
arrow(1224, 242, 1296, 242, color="#58ffa1", lw=2.0, style="<|-|>")
txt(1260, 229, "Stream", size=7.8, color="#58ffa1", ha="center")

arrow(1224, 402, 1296, 402, color="#e8c46a", lw=2.0, style="<|-|>")
txt(1260, 389, "JSON", size=7.8, color="#e8c46a", ha="center")

arrow(1224, 562, 1296, 562, color="#60a5fa", lw=2.0, style="<|-|>")
txt(1260, 549, "Story", size=7.8, color="#93c5fd", ha="center")

plt.subplots_adjust(left=0, right=1, top=1, bottom=0)
plt.savefig("crosswire-parley-architecture.png", dpi=180, facecolor="#060a0c")
plt.close()
print("Polished crosswire-parley-architecture.png saved.")