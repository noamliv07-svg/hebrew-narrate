"""Turn timed words into subtitle cues and write them as SRT or ASS.

Everything here is pure Python, so it can be tested without audio or ffmpeg.
"""

from __future__ import annotations

from dataclasses import dataclass

# Right-to-left mark. Wrapping a Hebrew line in RLMs keeps trailing
# punctuation (".", "?", "!") on the left side, where Hebrew readers expect it.
RLM = "\u200f"

SENTENCE_END = (".", "?", "!", "…", ":", ";")
SOFT_BREAK = (",", "–", "—")

# Keep maqaf (U+05BE), paseq (U+05C0), and sof pasuq (U+05C3).
_NIQQUD_TRANSLATION = {
    codepoint: None
    for codepoint in range(0x0591, 0x05C8)
    if codepoint not in (0x05BE, 0x05C0, 0x05C3)
}


@dataclass(frozen=True)
class Word:
    text: str
    start: float  # seconds
    end: float  # seconds


@dataclass(frozen=True)
class Cue:
    text: str
    start: float
    end: float


def strip_niqqud(text: str) -> str:
    """Remove Hebrew niqqud and cantillation while preserving punctuation."""
    return text.translate(_NIQQUD_TRANSLATION)


def group_words(
    words: list[Word],
    max_chars: int = 32,
    max_words: int = 6,
    max_gap: float = 0.6,
) -> list[Cue]:
    """Group timed words into short subtitle cues.

    A cue ends after a sentence-ending mark, before it would pass ``max_chars``
    or ``max_words``, after a comma once it holds a few words, or when there is
    a pause longer than ``max_gap`` seconds.
    """
    cues: list[Cue] = []
    current: list[Word] = []

    def flush() -> None:
        if current:
            text = " ".join(w.text for w in current)
            cues.append(Cue(text=text, start=current[0].start, end=current[-1].end))
            current.clear()

    for word in words:
        if not word.text.strip():
            continue
        if current:
            joined_len = len(" ".join(w.text for w in current)) + 1 + len(word.text)
            gap = word.start - current[-1].end
            # A sentence's last word may run a little long, so it is not left alone on screen.
            ends_sentence = word.text.rstrip("\"'”״)").endswith(SENTENCE_END)
            limit = max_chars + (10 if ends_sentence else 0)
            word_limit = max_words + (1 if ends_sentence else 0)
            if joined_len > limit or len(current) >= word_limit or gap > max_gap:
                flush()
        current.append(word)
        stripped = word.text.rstrip("\"'”״)")
        if stripped.endswith(SENTENCE_END):
            flush()
        elif stripped.endswith(SOFT_BREAK) and len(current) >= 3:
            flush()
    flush()

    # Keep each cue on screen until the next one starts (no flicker in between),
    # but never let cues overlap.
    smoothed: list[Cue] = []
    for i, cue in enumerate(cues):
        end = max(cue.end, cue.start + 0.05)
        if i + 1 < len(cues):
            nxt = cues[i + 1].start
            if 0 <= nxt - end <= max_gap:
                end = nxt
            end = max(cue.start, min(end, nxt))
        smoothed.append(Cue(cue.text, cue.start, end))
    return smoothed


def spread_words(text: str, duration: float) -> list[Word]:
    """Fallback timing: spread the words of ``text`` over ``duration`` seconds,
    in proportion to their length (plus a little weight for punctuation pauses)."""
    tokens = text.split()
    if not tokens or duration <= 0:
        return []
    weights = []
    for tok in tokens:
        w = len(tok) + 1.0
        if tok.endswith(SENTENCE_END):
            w += 4.0
        elif tok.endswith(SOFT_BREAK):
            w += 2.0
        weights.append(w)
    total = sum(weights)
    words, t = [], 0.0
    for tok, w in zip(tokens, weights):
        span = duration * w / total
        words.append(Word(tok, t, t + span))
        t += span
    return words


def _norm(text: str) -> str:
    """Letters and digits only, lower case: how a token is compared with a spoken word."""
    return "".join(ch for ch in text.lower() if ch.isalnum())


def align_words(text: str, spoken: list[Word], duration: float, lookahead: int = 6) -> list[Word]:
    """Put the voice's word timings back onto the words of the original text.

    Speech engines report words without their punctuation ("שלום" instead of
    "שלום,"), and may split one written token ("hebrew-narrate") into several
    spoken words. Subtitles need the original tokens, with their punctuation,
    so each spoken word is matched, in order, to the token that contains it.
    Tokens that got no timing (a lone dash, for example) are placed between
    their neighbours. If too few words match, the words are spread over
    ``duration`` instead.
    """
    tokens = text.split()
    if not tokens:
        return []
    normed = [_norm(t) for t in tokens]
    starts: list[float | None] = [None] * len(tokens)
    ends: list[float | None] = [None] * len(tokens)

    j, offset = 0, 0  # current token and how much of it is already matched
    for w in spoken:
        nw = _norm(w.text)
        if not nw:
            continue
        hit = None
        for k in range(j, min(j + lookahead, len(tokens))):
            pos = normed[k].find(nw, offset if k == j else 0)
            if pos >= 0:
                hit = (k, pos)
                break
        if hit is None:
            continue
        k, pos = hit
        if starts[k] is None:
            starts[k] = w.start
        ends[k] = w.end
        j, offset = k, pos + len(nw)
        if offset >= len(normed[k]):
            j, offset = k + 1, 0

    matched = sum(s is not None for s, n in zip(starts, normed) if n)
    wanted = sum(1 for n in normed if n)
    if wanted == 0 or matched < wanted / 2:
        return spread_words(text, duration)

    # Fill tokens without timing from their neighbours.
    words: list[Word] = []
    for i, tok in enumerate(tokens):
        s, e = starts[i], ends[i]
        if s is None:
            prev_end = words[-1].end if words else 0.0
            nxt = next((starts[m] for m in range(i + 1, len(tokens)) if starts[m] is not None), None)
            s = prev_end
            e = nxt if nxt is not None else max(prev_end, duration)
        words.append(Word(tok, s, max(e, s)))
    return words


def _ts_srt(seconds: float) -> str:
    ms = max(0, round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _ts_ass(seconds: float) -> str:
    cs = max(0, round(seconds * 100))
    h, cs = divmod(cs, 360_000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def rtl(text: str) -> str:
    """Mark a line as right-to-left so players keep punctuation on the left."""
    return f"{RLM}{text}{RLM}"


def to_srt(cues: list[Cue]) -> str:
    blocks = []
    for i, cue in enumerate(cues, 1):
        blocks.append(f"{i}\n{_ts_srt(cue.start)} --> {_ts_srt(cue.end)}\n{rtl(cue.text)}\n")
    return "\n".join(blocks)


def _ass_escape(text: str) -> str:
    # Braces start override tags in ASS, and a backslash starts an escape (\N, \n, \h).
    # libass has no escape for a literal backslash, so a word joiner (U+2060, invisible)
    # goes after each one to break the escape while the backslash still shows.
    return text.replace("\\", "\\\u2060").replace("{", "(").replace("}", ")").replace("\n", "\\N")


def to_ass(
    cues: list[Cue],
    width: int,
    height: int,
    font: str = "Arial",
    font_size: int | None = None,
    margin_v: int | None = None,
) -> str:
    """Build an ASS subtitle file: white bold text, black outline, bottom-centre."""
    if font_size is None:
        font_size = round(min(width, height) * 0.075)
    if margin_v is None:
        margin_v = round(height * (0.22 if height > width else 0.08))
    outline = max(2, round(font_size / 14))
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\n"
        f"PlayResY: {height}\n"
        "WrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{font},{font_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,"
        # Encoding -1 lets libass find each line's direction from its first strong letter
        # (the leading RLM), so Hebrew lines that contain English words keep their order.
        # A fixed charset such as 177 forces a left-to-right base and scrambles them.
        f"-1,0,0,0,100,100,0,0,1,{outline},1,2,60,60,{margin_v},-1\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = [
        f"Dialogue: 0,{_ts_ass(c.start)},{_ts_ass(c.end)},Default,,0,0,0,,{rtl(_ass_escape(c.text))}"
        for c in cues
    ]
    return header + "\n".join(lines) + "\n"
