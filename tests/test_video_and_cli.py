import io
from pathlib import Path

import pytest

from hebrew_narrate import __version__, pipeline, tts, video
from hebrew_narrate.cli import build_parser, main
from hebrew_narrate.subtitles import RLM, Word
from hebrew_narrate.video import background_input, build_command


def test_color_background():
    args = background_input("#1a1a2e", 1080, 1920, 5.0)
    assert args[-1] == "color=c=0x1a1a2e:s=1080x1920:r=30"
    assert background_input("black", 100, 100, 1.0)[-1].startswith("color=c=black")


def test_bad_background_rejected():
    with pytest.raises(ValueError):
        background_input("not a colour; rm -rf", 100, 100, 1.0)


def test_image_background(tmp_path):
    img = tmp_path / "bg.png"
    img.write_bytes(b"x")
    args = background_input(str(img), 1080, 1920, 3.0)
    assert args[:2] == ["-loop", "1"] and args[-1] == str(img)


def test_build_command_uses_plain_ass_name():
    cmd = build_command("a.mp3", "subs.ass", "out.mp4", "black", 1080, 1920, 4.2)
    fc = cmd[cmd.index("-filter_complex") + 1]
    assert fc.endswith("ass=subs.ass[v]")
    assert "crop=1080:1920" in fc
    assert cmd[-1] == "out.mp4"


def test_voice_aliases():
    assert tts.resolve_voice("Giuseppe") == "it-IT-GiuseppeMultilingualNeural"
    assert tts.resolve_voice("he-IL-HilaNeural") == "he-IL-HilaNeural"


def test_parser_defaults():
    args = build_parser().parse_args(["s.txt"])
    assert args.format == "reels" and args.voice == "giuseppe" and args.output == "out.mp4"
    assert args.subtitle_niqqud == "keep"


def test_parser_rejects_invalid_subtitle_niqqud(capsys):
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(["s.txt", "--subtitle-niqqud", "remove"])
    assert exc.value.code == 2
    assert "invalid choice" in capsys.readouterr().err


@pytest.mark.parametrize("fmt, extension", [("reels", ".mp4"), ("audio", ".mp3")])
@pytest.mark.parametrize("with_boundaries", [True, False], ids=["word-timing", "fallback-timing"])
def test_subtitle_niqqud_changes_only_rendered_text(monkeypatch, tmp_path, fmt, extension, with_boundaries):
    # The marks make these words split into cues that would fit on one line without them.
    words = [
        ("הַמִּשְׁתַּמְּשִׁים", "המשתמשים"),
        ("בַּכְּתוּבִיּוֹת־הָאֵלֶּה׀", "בכתוביות־האלה׀"),
        ("עִבְרִ֖ית׃", "עברית׃"),
    ]
    text = " ".join(marked for marked, _ in words)
    script = tmp_path / "script.txt"
    script.write_text(text, encoding="utf-8")
    speech_inputs = []
    burned_subtitles = []

    def fake_synthesize(text, out_audio, **kwargs):
        speech_inputs.append(text)
        out_audio.write_bytes(b"ID3")
        if not with_boundaries:
            return []
        return [
            Word("המשתמשים", 0.10, 0.50),
            Word("בכתוביות", 0.55, 0.95),
            Word("האלה", 0.98, 1.16),
            Word("עברית", 1.21, 1.55),
        ]

    def fake_render(command, workdir):
        filters = command[command.index("-filter_complex") + 1]
        ass_name = filters.split("ass=", 1)[1].split("[v]", 1)[0]
        burned_subtitles.append((workdir / ass_name).read_text(encoding="utf-8-sig"))
        Path(command[-1]).write_bytes(b"video")

    monkeypatch.setattr(tts, "synthesize", fake_synthesize)
    monkeypatch.setattr(video, "require_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(video, "audio_duration", lambda audio: 1.60)
    monkeypatch.setattr(video, "render", fake_render)

    srt = []
    for mode in ("keep", "strip"):
        out = tmp_path / f"{mode}{extension}"
        assert main([str(script), "-o", str(out), "--format", fmt, "--subtitle-niqqud", mode]) == 0
        assert out.is_file()
        srt.append(out.with_suffix(".srt").read_text(encoding="utf-8"))

    assert speech_inputs == [text, text]
    assert len(burned_subtitles) == (2 if fmt == "reels" else 0)
    outputs = [srt]
    if burned_subtitles:
        outputs.append(burned_subtitles)
    for keep, strip in outputs:
        for marked, plain in words:
            assert f"{RLM}{marked}{RLM}" in keep
            keep = keep.replace(f"{RLM}{marked}{RLM}", f"{RLM}{plain}{RLM}")
        assert strip == keep


def test_missing_file_returns_2(capsys):
    assert main(["does-not-exist.txt"]) == 2
    assert "not found" in capsys.readouterr().err


def test_version():
    assert __version__ == "0.1.0"


class _FakeStdin:
    def __init__(self, data: bytes):
        self.buffer = io.BytesIO(data)


def test_stdin_is_read_as_utf8(monkeypatch, tmp_path):
    seen = {}

    def fake_narrate(text, out, **kw):
        seen["text"] = text
        return []

    monkeypatch.setattr(pipeline, "narrate", fake_narrate)
    monkeypatch.setattr("sys.stdin", _FakeStdin("﻿שלום עולם".encode("utf-8")))
    assert main(["-", "-o", str(tmp_path / "o.mp4")]) == 0
    assert seen["text"] == "שלום עולם"


def test_unexpected_error_is_a_clean_message(monkeypatch, tmp_path, capsys):
    script = tmp_path / "s.txt"
    script.write_text("שלום", encoding="utf-8")

    class NoAudio(Exception):
        pass

    def boom(*a, **kw):
        raise NoAudio("no audio was received")

    monkeypatch.setattr(pipeline, "narrate", boom)
    assert main([str(script)]) == 1
    assert "error: NoAudio: no audio was received" in capsys.readouterr().err


def test_missing_ffmpeg_fails_before_speech(monkeypatch, tmp_path):
    monkeypatch.setattr(video.shutil, "which", lambda name: None)

    def must_not_run(*a, **kw):
        raise AssertionError("speech ran before the ffmpeg check")

    monkeypatch.setattr(tts, "synthesize", must_not_run)
    with pytest.raises(RuntimeError, match="ffmpeg"):
        pipeline.narrate("שלום", tmp_path / "o.mp4")


def test_bad_background_fails_before_speech(monkeypatch, tmp_path):
    monkeypatch.setattr(video.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(tts, "synthesize", lambda *a, **kw: pytest.fail("speech ran"))
    with pytest.raises(ValueError):
        pipeline.narrate("שלום", tmp_path / "o.mp4", background="nosuchfile.jpg")
    with pytest.raises(ValueError, match="extension"):
        pipeline.narrate("שלום", tmp_path / "noext")


def test_synthesize_asks_for_word_boundaries(monkeypatch, tmp_path):
    """edge-tts >= 7.2.0 sends sentence boundaries unless asked for words."""
    import sys
    import types

    seen = {}

    class FakeCommunicate:
        def __init__(self, text, voice, **kwargs):
            seen.update(kwargs, text=text, voice=voice)

        async def stream(self):
            yield {"type": "audio", "data": b"ID3"}
            yield {"type": "WordBoundary", "offset": 5_000_000, "duration": 2_500_000, "text": "שלום"}
            yield {"type": "SentenceBoundary", "offset": 0, "duration": 9_000_000, "text": "שלום עולם"}

    monkeypatch.setitem(sys.modules, "edge_tts", types.SimpleNamespace(Communicate=FakeCommunicate))
    out = tmp_path / "a.mp3"
    words = tts.synthesize("שלום עולם", out, voice="hila", rate="+10%", pitch="+2Hz")

    assert seen["boundary"] == "WordBoundary"
    assert (seen["voice"], seen["rate"], seen["pitch"]) == ("he-IL-HilaNeural", "+10%", "+2Hz")
    assert out.read_bytes() == b"ID3"
    assert [(w.text, w.start, w.end) for w in words] == [("שלום", 0.5, 0.75)]
