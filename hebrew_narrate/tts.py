"""Text-to-speech with edge-tts, collecting word timings for subtitles."""

from __future__ import annotations

import asyncio
from pathlib import Path

from .subtitles import Word

# Short names for the voices that work well for Hebrew.
VOICES = {
    "giuseppe": "it-IT-GiuseppeMultilingualNeural",
    "hyunsu": "ko-KR-HyunsuMultilingualNeural",
    "avri": "he-IL-AvriNeural",
    "hila": "he-IL-HilaNeural",
}
DEFAULT_VOICE = "giuseppe"

_TICKS_PER_SECOND = 10_000_000  # edge-tts reports offsets in 100-nanosecond units


def resolve_voice(name: str) -> str:
    """Accept a short name (``giuseppe``) or a full edge-tts voice name."""
    return VOICES.get(name.lower(), name)


async def _synthesize(text: str, voice: str, rate: str, pitch: str, out_audio: Path) -> list[Word]:
    import edge_tts  # imported here so the rest of the package works without it

    try:
        communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    except TypeError:  # older edge-tts versions always send word boundaries
        communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)

    words: list[Word] = []
    with open(out_audio, "wb") as f:
        async for chunk in communicate.stream():
            kind = chunk.get("type")
            if kind == "audio":
                f.write(chunk["data"])
            elif kind == "WordBoundary":
                start = chunk["offset"] / _TICKS_PER_SECOND
                end = start + chunk["duration"] / _TICKS_PER_SECOND
                words.append(Word(chunk["text"], start, end))
    return words


def synthesize(
    text: str,
    out_audio: Path,
    voice: str = DEFAULT_VOICE,
    rate: str = "+0%",
    pitch: str = "+0Hz",
) -> list[Word]:
    """Write narration to ``out_audio`` (mp3) and return word timings.

    The list is empty if the voice sends no word boundaries; the caller then
    falls back to spreading the words over the audio length.
    """
    return asyncio.run(_synthesize(text, resolve_voice(voice), rate, pitch, Path(out_audio)))
