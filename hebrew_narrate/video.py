"""Build and run the ffmpeg commands that turn audio + subtitles into a video."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

FORMATS = {
    "reels": (1080, 1920),  # 9:16, Reels / TikTok / Shorts
    "wide": (1920, 1080),  # 16:9, YouTube
    "square": (1080, 1080),
}

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
_COLOR_RE = re.compile(r"^(#?[0-9a-fA-F]{6}|[a-zA-Z]+)$")


def require_ffmpeg() -> str:
    """Make sure ffmpeg and ffprobe are installed; return the ffmpeg path."""
    path = shutil.which("ffmpeg")
    if not path or not shutil.which("ffprobe"):
        raise RuntimeError("ffmpeg (with ffprobe) was not found. Install it and make sure it is on PATH.")
    return path


def audio_duration(audio: Path) -> float:
    """Length of an audio file in seconds, read with ffprobe."""
    require_ffmpeg()
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(audio)],
        capture_output=True, text=True,
    )
    try:
        return float(out.stdout.strip())
    except ValueError:
        raise RuntimeError(f"ffprobe could not read the audio length:\n{out.stderr.strip()}") from None


def background_input(background: str, width: int, height: int, duration: float) -> list[str]:
    """ffmpeg input arguments for the background: a colour, an image or a video."""
    path = Path(background)
    if path.is_file():
        if path.suffix.lower() in IMAGE_EXT:
            return ["-loop", "1", "-t", f"{duration:.3f}", "-i", str(path)]
        return ["-stream_loop", "-1", "-t", f"{duration:.3f}", "-i", str(path)]
    if not _COLOR_RE.match(background):
        raise ValueError(f"Background must be a colour (e.g. black, #1a1a2e) or an existing file: {background}")
    color = "0x" + background.lstrip("#") if re.fullmatch(r"#?[0-9a-fA-F]{6}", background) else background
    return ["-f", "lavfi", "-t", f"{duration:.3f}", "-i", f"color=c={color}:s={width}x{height}:r=30"]


def build_command(
    audio: str,
    ass_name: str,
    out: str,
    background: str,
    width: int,
    height: int,
    duration: float,
) -> list[str]:
    """The full ffmpeg command. ``ass_name`` must be a plain file name in the
    working directory: the subtitles filter cannot take Windows paths with ``:``."""
    scale = (
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},setsar=1,ass={ass_name}[v]"
    )
    return [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        *background_input(background, width, height, duration),
        "-i", audio,
        "-filter_complex", scale,
        "-map", "[v]", "-map", "1:a",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-t", f"{duration:.3f}",
        "-movflags", "+faststart",
        out,
    ]


def render(cmd: list[str], workdir: Path) -> None:
    require_ffmpeg()
    result = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError("ffmpeg failed:\n" + result.stderr.strip())
