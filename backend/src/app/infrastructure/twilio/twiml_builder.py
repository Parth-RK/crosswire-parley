"""Chapter-driven <ConversationRelay> TwiML XML generator."""

from __future__ import annotations

from xml.sax.saxutils import escape, quoteattr

from app.domain.models.chapter import ChapterProfile
from app.domain.models.state import ClientType, Difficulty


def build_blocked_twiml(chapter: ChapterProfile | None = None) -> str:
    line = (
        chapter.persona.blocked_twiml_line
        if chapter is not None
        else "Line burned. Try again tomorrow."
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f"<Response><Say>{escape(line)}</Say><Hangup/></Response>"
    )


def build_conversation_relay_twiml(
    *,
    chapter: ChapterProfile,
    base_url: str,
    relay_ws_url: str,
    voice: str | None = None,
    greeting: str,
    difficulty: Difficulty,
    caller_id: str,
    client_type: ClientType,
    story_id: str | None = None,
) -> str:
    """Render the locked ConversationRelay TwiML template for a chapter."""
    action = quoteattr(f"{base_url}/twilio/call-status")
    hints = chapter.stt_hints or chapter.title
    cleaned_voice = (voice or "").strip()
    parts = [
        f"url={quoteattr(relay_ws_url)}",
        'ttsProvider="ElevenLabs"',
    ]
    # Omit placeholder or blank voice IDs so Twilio uses its default ElevenLabs voice (required for language="multi").
    if cleaned_voice and not cleaned_voice.lower().startswith("xxxxxxxx-"):
        parts.append(f"voice={quoteattr(cleaned_voice)}")
    parts.extend(
        (
            'transcriptionProvider="Deepgram"',
            'speechModel="nova-3-general"',
            'language="multi"',
            'turnDetection="true"',
            'eotThreshold="0.8"',
            'turnMinSilence="300"',
            'partialPrompts="true"',
            'includeInPrompt="turn-state"',
            'interruptible="speech"',
            f"welcomeGreeting={quoteattr(greeting)}",
            'welcomeGreetingInterruptible="speech"',
            'ignoreBackchannel="true"',
            'interruptSensitivity="medium"',
            'dtmfDetection="true"',
            f"hints={quoteattr(hints)}",
        )
    )
    attributes = " ".join(parts)
    story_param = (
        f'      <Parameter name="story_id" value={quoteattr(story_id)} />\n'
        if story_id
        else ""
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<Response>\n"
        f"  <Connect action={action}>\n"
        f"    <ConversationRelay {attributes}>\n"
        f'      <Parameter name="chapter_id" value={quoteattr(chapter.chapter_id)} />\n'
        f"{story_param}"
        f'      <Parameter name="difficulty" value={quoteattr(difficulty.value)} />\n'
        f'      <Parameter name="caller_id" value={quoteattr(caller_id)} />\n'
        f'      <Parameter name="client_type" value={quoteattr(client_type.value)} />\n'
        "    </ConversationRelay>\n"
        "  </Connect>\n"
        "</Response>"
    )
