"""--from-topic: every test uses a fake server answer; nothing reaches the network."""

import io
import json
import urllib.error

import pytest

from hebrew_narrate import grok, pipeline
from hebrew_narrate.cli import main, script_path_for

ANSWER = {
    "object": "response",
    "status": "completed",
    "output": [
        {"type": "reasoning", "summary": []},
        {
            "type": "message",
            "role": "assistant",
            "content": [{"type": "output_text", "text": "שלום לכולם. היום נדבר על קפה."}],
        },
    ],
}


class FakeReply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def fake_opener(seen, answer=ANSWER):
    def opener(request, timeout):
        seen["url"] = request.full_url
        seen["method"] = request.get_method()
        seen["headers"] = dict(request.header_items())
        seen["body"] = json.loads(request.data.decode("utf-8"))
        seen["timeout"] = timeout
        return FakeReply(json.dumps(answer).encode("utf-8"))

    return opener


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*a, **kw):
        raise AssertionError("a test tried to reach the network")

    monkeypatch.setattr(grok.urllib.request, "urlopen", refuse)


def test_request_body_and_headers():
    seen = {}
    text = grok.draft_script("קפה", tone="funny", seconds=20, model="grok-x", key="k-123",
                             opener=fake_opener(seen))
    assert text == "שלום לכולם. היום נדבר על קפה."
    assert seen["url"] == "https://api.x.ai/v1/responses"
    assert seen["method"] == "POST"
    assert seen["headers"]["Authorization"] == "Bearer k-123"
    assert seen["headers"]["Content-type"] == "application/json"
    body = seen["body"]
    assert body["model"] == "grok-x"
    assert body["input"] == "Topic: קפה"
    assert "Tone: funny" in body["instructions"]
    assert "about 46 words" in body["instructions"] and "Hebrew" in body["instructions"]
    assert body["store"] is False and body["max_output_tokens"] == 8000
    assert seen["timeout"] == 300  # long reasoning answers are not streamed
    assert "messages" not in body  # Responses API, not chat completions


def test_default_model():
    assert grok.build_request("x")["model"] == grok.DEFAULT_MODEL == "grok-4.7"


def test_extract_text_joins_message_parts_and_skips_other_items():
    answer = {"output": [
        {"type": "reasoning", "content": [{"type": "output_text", "text": "hidden"}]},
        {"type": "message", "content": [
            {"type": "output_text", "text": "שורה אחת."},
            {"type": "refusal", "refusal": "no"},
            {"type": "output_text", "text": "שורה שתיים."},
        ]},
    ]}
    assert grok.extract_text(answer) == "שורה אחת.\nשורה שתיים."


def test_empty_answer_is_an_error():
    with pytest.raises(grok.GrokError, match="no script text.*completed"):
        grok.extract_text({"status": "completed", "output": []})


def test_cut_off_draft_is_refused_even_with_text():
    answer = dict(ANSWER, status="incomplete", incomplete_details={"reason": "max_output_tokens"})
    with pytest.raises(grok.GrokError, match="cut off.*max_output_tokens"):
        grok.extract_text(answer)


@pytest.mark.parametrize("answer", [
    [], "text", {"output": "x"}, {"output": ["x", 3]},
    {"output": [{"type": "message", "content": [{"type": "output_text", "text": 5}]}]},
])
def test_odd_answer_shapes_are_clean_errors(answer):
    with pytest.raises(grok.GrokError):
        grok.extract_text(answer)


@pytest.mark.parametrize("topic, seconds", [("   ", 30), ("קפה", 0), ("קפה", -5), ("קפה", 181), ("א" * 501, 30)])
def test_bad_topic_or_length(topic, seconds):
    with pytest.raises(grok.GrokError):
        grok.build_request(topic, seconds=seconds)


def test_missing_key(monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    with pytest.raises(grok.GrokError, match="XAI_API_KEY"):
        grok.api_key()


def test_http_error_keeps_status_and_redacts_an_echoed_key():
    def opener(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {},
                                     io.BytesIO(b'{"error":"Incorrect API key provided: xai-secret"}'))

    with pytest.raises(grok.GrokError) as exc:
        grok.draft_script("קפה", key="xai-secret", opener=opener)
    assert "401" in str(exc.value) and "Incorrect API key" in str(exc.value)
    assert "xai-secret" not in str(exc.value) and "[XAI_API_KEY]" in str(exc.value)


@pytest.mark.parametrize("bad_key", ["xai-secret\nxai-other", "xai-sec ret", "xai-sec\rret"])
def test_key_with_spaces_or_line_breaks_is_refused_without_showing_it(monkeypatch, bad_key):
    monkeypatch.setenv("XAI_API_KEY", bad_key)
    with pytest.raises(grok.GrokError) as exc:
        grok.api_key()
    assert "xai-sec" not in str(exc.value) and "line breaks" in str(exc.value)


def test_bad_key_passed_directly_is_refused_before_any_request():
    def opener(request, timeout):
        raise AssertionError("request sent with a bad key")

    with pytest.raises(grok.GrokError) as exc:
        grok.draft_script("x", key="xai-SECRETA\nxai-SECRETB", opener=opener)
    assert "SECRET" not in str(exc.value)


def test_key_split_by_the_300_character_cut_is_still_redacted():
    key = "xai-" + "Z" * 40
    body = ("x" * 280 + key).encode()

    def opener(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 400, "Bad Request", {}, io.BytesIO(body))

    with pytest.raises(grok.GrokError) as exc:
        grok.draft_script("x", key=key, opener=opener)
    assert "ZZZZZZZZ" not in str(exc.value)


def test_error_body_that_cannot_be_read_is_a_clean_error():
    import http.client

    class BrokenBody(io.BytesIO):
        def read(self, *a):
            raise http.client.IncompleteRead(b"")

    def opener(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 500, "Server Error", {}, BrokenBody())

    with pytest.raises(grok.GrokError, match="500: Server Error"):
        grok.draft_script("x", key="k", opener=opener)


def test_seconds_range_only_applies_to_from_topic(monkeypatch, tmp_path):
    script = tmp_path / "s.txt"
    script.write_text("שלום", encoding="utf-8")
    monkeypatch.setattr(pipeline, "narrate", lambda text, out, **kw: [])
    assert main([str(script), "--seconds", "500", "-o", str(tmp_path / "o.mp4")]) == 0


def test_cut_connection_is_a_clean_error():
    import http.client

    def opener(request, timeout):
        raise http.client.IncompleteRead(b"partial")

    with pytest.raises(grok.GrokError, match="IncompleteRead"):
        grok.draft_script("קפה", key="k", opener=opener)


def test_network_error():
    def opener(request, timeout):
        raise urllib.error.URLError("no route")

    with pytest.raises(grok.GrokError, match="Could not reach"):
        grok.draft_script("קפה", key="k", opener=opener)


def test_script_path_for(tmp_path):
    assert script_path_for("reel.mp4").name == "reel.script.txt"
    assert script_path_for("out/talk.mp3").as_posix() == "out/talk.script.txt"
    # An existing (maybe edited) draft is never overwritten.
    (tmp_path / "reel.script.txt").write_text("edited", encoding="utf-8")
    (tmp_path / "reel.script-2.txt").write_text("older", encoding="utf-8")
    assert script_path_for(str(tmp_path / "reel.mp4")).name == "reel.script-3.txt"


# ---- command line ----

def _ready(monkeypatch, tmp_path):
    """ffmpeg present, a key set, narration recorded instead of run."""
    monkeypatch.setenv("XAI_API_KEY", "k-test")
    monkeypatch.setattr(pipeline.video.shutil, "which", lambda name: "/usr/bin/" + name)
    seen = {}

    def fake_narrate(text, out, **kw):
        seen["text"], seen["out"] = text, out
        return [out]

    monkeypatch.setattr(pipeline, "narrate", fake_narrate)
    return seen


def test_cli_from_topic_saves_draft_then_narrates(monkeypatch, tmp_path, capsys):
    seen = _ready(monkeypatch, tmp_path)
    calls = {}
    monkeypatch.setattr(grok.urllib.request, "urlopen", fake_opener(calls))
    out = tmp_path / "reel.mp4"

    assert main(["--from-topic", "קפה", "--tone", "formal", "--seconds", "15", "-o", str(out)]) == 0

    draft = tmp_path / "reel.script.txt"
    assert draft.read_text(encoding="utf-8") == "שלום לכולם. היום נדבר על קפה.\n"
    assert seen["text"] == "שלום לכולם. היום נדבר על קפה."
    assert "Tone: formal" in calls["body"]["instructions"]
    assert calls["headers"]["Authorization"] == "Bearer k-test"
    printed = capsys.readouterr().out.splitlines()
    assert str(draft) in printed and str(out) in printed


def test_cli_without_key_stops_before_any_work(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.setattr(pipeline, "narrate", lambda *a, **kw: pytest.fail("narration ran"))
    assert main(["--from-topic", "קפה", "-o", str(tmp_path / "o.mp4")]) == 2
    assert "XAI_API_KEY" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


def test_cli_bad_key_never_reaches_the_output(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("XAI_API_KEY", "xai-REALSECRET\nxai-OTHER")
    assert main(["--from-topic", "קפה", "-o", str(tmp_path / "o.mp4")]) == 2
    captured = capsys.readouterr()
    assert "REALSECRET" not in captured.err + captured.out


def test_cli_shows_the_draft_if_it_cannot_be_saved(monkeypatch, tmp_path, capsys):
    _ready(monkeypatch, tmp_path)
    monkeypatch.setattr(grok.urllib.request, "urlopen", fake_opener({}))
    monkeypatch.setattr("hebrew_narrate.cli.script_path_for", lambda out: tmp_path / "missing" / "x.txt")
    assert main(["--from-topic", "קפה", "-o", str(tmp_path / "o.mp4")]) == 1
    err = capsys.readouterr().err
    assert "could not save the draft" in err and "היום נדבר על קפה" in err


def test_cli_checks_ffmpeg_before_paying_for_a_draft(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("XAI_API_KEY", "k-test")
    monkeypatch.setattr(pipeline.video.shutil, "which", lambda name: None)
    # The autouse fixture fails the test if the API is called.
    assert main(["--from-topic", "קפה", "-o", str(tmp_path / "o.mp4")]) == 1
    assert "ffmpeg" in capsys.readouterr().err


def test_cli_api_error_is_a_clean_message(monkeypatch, tmp_path, capsys):
    _ready(monkeypatch, tmp_path)

    def opener(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 429, "Too Many Requests", {}, io.BytesIO(b"slow down"))

    monkeypatch.setattr(grok.urllib.request, "urlopen", opener)
    assert main(["--from-topic", "קפה", "-o", str(tmp_path / "o.mp4")]) == 1
    assert "xAI API error 429: slow down" in capsys.readouterr().err
    assert not (tmp_path / "o.script.txt").exists()


@pytest.mark.parametrize("argv, message", [
    (["s.txt", "--from-topic", "קפה"], "not both"),
    ([], "required"),
    (["--from-topic", "קפה", "--seconds", "0"], "between 1 and 180"),
    (["--from-topic", "קפה", "--seconds", "181"], "between 1 and 180"),
])
def test_cli_argument_errors(argv, message, capsys):
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 2
    assert message in capsys.readouterr().err
