"""Command line: hebrew-narrate script.txt -o out.mp4 --voice giuseppe --format reels"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__, tts
from .video import FORMATS


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="hebrew-narrate",
        description="Turn Hebrew text into a narrated video with synced Hebrew subtitles.",
    )
    p.add_argument("script", help="Text file with the script (UTF-8), or - to read from stdin.")
    p.add_argument("-o", "--output", default="out.mp4", help="Output file (default: out.mp4).")
    p.add_argument(
        "-f", "--format", default="reels", choices=[*FORMATS, "audio"],
        help="reels = 9:16, wide = 16:9, square = 1:1, audio = mp3/wav + .srt only.",
    )
    p.add_argument(
        "-v", "--voice", default=tts.DEFAULT_VOICE,
        help=f"Voice: {', '.join(tts.VOICES)} or any edge-tts voice name (default: {tts.DEFAULT_VOICE}).",
    )
    p.add_argument("--rate", default="+0%", help="Speaking rate, e.g. +20%% or -10%%.")
    p.add_argument("--pitch", default="+0Hz", help="Pitch, e.g. +6Hz.")
    p.add_argument("--bg", default="black", help="Background colour (black, #1a1a2e) or an image/video file.")
    p.add_argument("--font", default="Arial", help="Subtitle font with Hebrew letters (default: Arial).")
    p.add_argument("--font-size", type=int, default=None, help="Subtitle font size in pixels.")
    p.add_argument(
        "--subtitle-niqqud", choices=("keep", "strip"), default="keep",
        help="Keep (default) or strip Hebrew niqqud and cantillation in subtitles.",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    # File names may hold Hebrew letters; never crash on a console that cannot show them.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    if args.script == "-":
        # Read bytes and decode as UTF-8: the console code page would garble Hebrew.
        text = sys.stdin.buffer.read().decode("utf-8-sig")
    else:
        path = Path(args.script)
        if not path.is_file():
            print(f"error: file not found: {path}", file=sys.stderr)
            return 2
        text = path.read_text(encoding="utf-8-sig")

    from .pipeline import narrate  # heavy imports only when actually running

    try:
        files = narrate(
            text, Path(args.output), fmt=args.format, voice=args.voice, rate=args.rate,
            pitch=args.pitch, background=args.bg, font=args.font, font_size=args.font_size,
            subtitle_niqqud=args.subtitle_niqqud,
        )
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # e.g. edge-tts: unknown voice or no network
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    for f in files:
        print(f)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
