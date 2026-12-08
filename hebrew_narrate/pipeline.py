"""Glue: text in, narrated video (or audio + subtitles) out."""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import replace
from pathlib import Path

from . import subtitles, tts, video


def check_inputs(
    out: Path, fmt: str = "reels", background: str = "black", subtitle_niqqud: str = "keep"
) -> Path:
    """Check everything that can fail before any online step; return the resolved output path."""
    if fmt != "audio" and fmt not in video.FORMATS:
        raise ValueError(f"Unknown format: {fmt}")
    if subtitle_niqqud not in ("keep", "strip"):
        raise ValueError(f"Unknown subtitle niqqud mode: {subtitle_niqqud}")
    out = Path(out).resolve()
    video.require_ffmpeg()
    if fmt != "audio":
        if not out.suffix:
            raise ValueError(f"The output file needs an extension such as .mp4: {out}")
        video.background_input(background, 2, 2, 1.0)  # raises on a bad colour or missing file
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def narrate(
    text: str,
    out: Path,
    fmt: str = "reels",
    voice: str = tts.DEFAULT_VOICE,
    rate: str = "+0%",
    pitch: str = "+0Hz",
    background: str = "black",
    font: str = "Arial",
    font_size: int | None = None,
    subtitle_niqqud: str = "keep",
) -> list[Path]:
    """Create the output and return the list of files written."""
    text = " ".join(text.split())
    if not text:
        raise ValueError("The input text is empty.")
    out = check_inputs(out, fmt, background, subtitle_niqqud)

    with tempfile.TemporaryDirectory(prefix="hebrew-narrate-") as tmp:
        work = Path(tmp)
        audio = work / "narration.mp3"
        words = tts.synthesize(text, audio, voice=voice, rate=rate, pitch=pitch)
        duration = video.audio_duration(audio)
        # The voice reports words without punctuation; map them back onto the text.
        words = subtitles.align_words(text, words, duration)
        cues = subtitles.group_words(words)
        if subtitle_niqqud == "strip":
            # Cue grouping depends on text length, so strip only after timing is set.
            cues = [replace(cue, text=subtitles.strip_niqqud(cue.text)) for cue in cues]

        if fmt == "audio":
            audio_out = out if out.suffix.lower() in {".mp3", ".wav"} else out.with_suffix(".mp3")
            if audio_out.suffix.lower() == ".wav":
                video.render(["ffmpeg", "-y", "-loglevel", "error", "-i", str(audio), str(audio_out)], work)
            else:
                shutil.copyfile(audio, audio_out)
            srt_out = audio_out.with_suffix(".srt")
            srt_out.write_text(subtitles.to_srt(cues), encoding="utf-8")
            return [audio_out, srt_out]

        width, height = video.FORMATS[fmt]
        ass = work / "subs.ass"
        ass.write_text(
            subtitles.to_ass(cues, width, height, font=font, font_size=font_size),
            encoding="utf-8-sig",
        )
        bg = background
        if Path(background).is_file():
            bg = str(Path(background).resolve())
        cmd = video.build_command(str(audio), "subs.ass", str(out), bg, width, height, duration)
        video.render(cmd, work)
        srt_out = out.with_suffix(".srt")
        srt_out.write_text(subtitles.to_srt(cues), encoding="utf-8")
        return [out, srt_out]
