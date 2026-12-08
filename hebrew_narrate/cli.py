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
    p.add_argument(
        "script", nargs="?",
        help="Text file with the script (UTF-8), or - to read from stdin. Not used with --from-topic.",
    )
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
    grok_opts = p.add_argument_group(
        "draft the script with Grok (optional, needs XAI_API_KEY, paid xAI API)"
    )
    grok_opts.add_argument(
        "--from-topic", metavar="TOPIC",
        help="Ask Grok for a Hebrew script about TOPIC, save it next to the output, then narrate it.",
    )
    grok_opts.add_argument("--tone", default="friendly", help="Tone of the draft, e.g. friendly, formal, funny.")
    grok_opts.add_argument("--seconds", type=int, default=30, help="Target length of the draft in seconds, 1 to 180 (default: 30).")
    grok_opts.add_argument("--grok-model", default=None, help="xAI model id (default: grok-4.7).")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def script_path_for(output: str) -> Path:
    """Where a Grok draft is saved: reel.mp4 -> reel.script.txt, or reel.script-2.txt and
    so on if that file exists, so an edited draft is never overwritten."""
    out = Path(output)
    path = out.with_name(out.stem + ".script.txt")
    n = 2
    while path.exists():
        path = out.with_name(f"{out.stem}.script-{n}.txt")
        n += 1
    return path


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.from_topic is not None and args.script is not None:
        parser.error("give either a script file or --from-topic, not both")
    if args.from_topic is None and args.script is None:
        parser.error("a script file (or - for stdin) or --from-topic is required")
    if args.from_topic is not None and not 0 < args.seconds <= 180:
        parser.error("--seconds must be between 1 and 180")
    # File names may hold Hebrew letters; never crash on a console that cannot show them.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    drafted: list[Path] = []
    if args.from_topic is not None:
        text, code = _draft_from_grok(args, drafted)
        if text is None:
            return code
    elif args.script == "-":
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
    for f in [*drafted, *files]:
        print(f)
    return 0


def _draft_from_grok(args: argparse.Namespace, drafted: list[Path]) -> tuple[str | None, int]:
    """Ask Grok for the script and save it before narrating.

    Returns (text, 0), or (None, exit code) after printing the error.
    """
    from . import grok
    from .pipeline import check_inputs

    try:
        key = grok.api_key()  # no key: stop before anything else runs
    except grok.GrokError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return None, 2
    try:
        # Fail on a missing ffmpeg, a bad output path or background before paying for a draft.
        check_inputs(Path(args.output), args.format, args.bg, args.subtitle_niqqud)
        text = grok.draft_script(
            args.from_topic, tone=args.tone, seconds=args.seconds,
            model=args.grok_model or grok.DEFAULT_MODEL, key=key,
        )
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return None, 1
    path = script_path_for(args.output)
    try:
        path.write_text(text + "\n", encoding="utf-8")
    except OSError as exc:
        # The draft is already paid for: show it rather than lose it.
        print(f"error: could not save the draft to {path}: {exc}\n\n{text}", file=sys.stderr)
        return None, 1
    drafted.append(path)
    print(f"draft saved: {path}", file=sys.stderr)
    return text, 0


if __name__ == "__main__":
    raise SystemExit(main())
