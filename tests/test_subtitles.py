from hebrew_narrate.subtitles import (
    RLM, Cue, Word, align_words, group_words, spread_words, strip_niqqud, to_ass, to_srt,
)


def test_strip_niqqud_removes_the_full_range_except_hebrew_punctuation():
    hebrew_range = "".join(chr(codepoint) for codepoint in range(0x0591, 0x05C8))
    assert strip_niqqud(f"A\u0590א{hebrew_range}ב\u05c8 e\u0301!") == "A\u0590א־׀׃ב\u05c8 e\u0301!"


def test_align_restores_punctuation_and_keeps_timing():
    spoken = [Word("שלום", 0.0, 0.4), Word("לכולם", 0.4, 0.9), Word("מה", 1.2, 1.4), Word("נשמע", 1.4, 1.8)]
    out = align_words("שלום לכולם! מה נשמע?", spoken, 2.0)
    assert [w.text for w in out] == ["שלום", "לכולם!", "מה", "נשמע?"]
    assert [(w.start, w.end) for w in out] == [(0.0, 0.4), (0.4, 0.9), (1.2, 1.4), (1.4, 1.8)]


def test_align_merges_split_token_and_repeated_words():
    spoken = [Word("הכלי", 0.0, 0.3), Word("hebrew", 0.3, 0.6), Word("narrate", 0.6, 1.0),
              Word("הכלי", 1.5, 1.8), Word("לוקח", 1.8, 2.1)]
    out = align_words("הכלי hebrew-narrate. הכלי לוקח", spoken, 2.5)
    assert [w.text for w in out] == ["הכלי", "hebrew-narrate.", "הכלי", "לוקח"]
    assert (out[1].start, out[1].end) == (0.3, 1.0)
    assert out[2].start == 1.5


def test_align_fills_untimed_token():
    spoken = [Word("אחת", 0.0, 0.5), Word("שתיים", 1.0, 1.5)]
    out = align_words("אחת – שתיים", spoken, 2.0)
    assert [w.text for w in out] == ["אחת", "–", "שתיים"]
    assert out[1].start == 0.5 and out[1].end == 1.0


def test_align_falls_back_when_nothing_matches():
    out = align_words("שלום עולם", [Word("xyz", 0, 1)], 2.0)
    assert out == spread_words("שלום עולם", 2.0)
    assert align_words("שלום עולם", [], 2.0) == spread_words("שלום עולם", 2.0)


def words(*items):
    return [Word(t, s, e) for t, s, e in items]


def test_sentence_end_closes_cue():
    cues = group_words(words(("שלום", 0.0, 0.4), ("עולם.", 0.4, 0.9), ("מה", 1.0, 1.2), ("נשמע?", 1.2, 1.7)))
    assert [c.text for c in cues] == ["שלום עולם.", "מה נשמע?"]


def test_max_words_splits():
    ws = [Word(f"מילה{i}", i * 0.3, i * 0.3 + 0.25) for i in range(10)]
    cues = group_words(ws, max_words=4, max_chars=100)
    assert [len(c.text.split()) for c in cues] == [4, 4, 2]


def test_max_chars_splits():
    ws = [Word("אאאאאאאאאא", i * 0.5, i * 0.5 + 0.4) for i in range(5)]
    cues = group_words(ws, max_chars=21, max_words=10)
    assert all(len(c.text) <= 21 for c in cues)


def test_last_word_of_sentence_not_orphaned():
    ws = spread_words("שלום לכולם, זה מבחן של כתוביות בעברית. האם הנקודה בצד הנכון?", 6.0)
    cues = group_words(ws)
    assert all(len(c.text.split()) > 1 for c in cues)


def test_long_pause_splits():
    cues = group_words(words(("אחת", 0.0, 0.3), ("שתיים", 2.0, 2.4)))
    assert len(cues) == 2


def test_cues_never_overlap_and_close_small_gaps():
    cues = group_words(words(("א.", 0.0, 0.5), ("ב.", 0.7, 1.0), ("ג.", 3.0, 3.5)))
    for a, b in zip(cues, cues[1:]):
        assert a.end <= b.start
    assert cues[0].end == 0.7  # small gap closed
    assert cues[1].end == 1.0  # long gap kept


def test_spread_words_covers_duration_in_order():
    ws = spread_words("שלום לכולם, זה מבחן.", 4.0)
    assert [w.text for w in ws] == ["שלום", "לכולם,", "זה", "מבחן."]
    assert ws[0].start == 0.0
    assert abs(ws[-1].end - 4.0) < 1e-9
    assert all(a.end == b.start for a, b in zip(ws, ws[1:]))


def test_spread_words_empty():
    assert spread_words("   ", 3.0) == []
    assert spread_words("שלום", 0) == []


def test_srt_format_and_rtl_marks():
    srt = to_srt([Cue("שלום עולם.", 1.5, 3.25)])
    assert "00:00:01,500 --> 00:00:03,250" in srt
    assert f"{RLM}שלום עולם.{RLM}" in srt


def test_ass_header_and_dialogue():
    ass = to_ass([Cue("שלום {x}", 0.0, 61.5)], 1080, 1920)
    assert "PlayResX: 1080" in ass and "PlayResY: 1920" in ass
    assert "Dialogue: 0,0:00:00.00,0:01:01.50,Default" in ass
    assert "{x}" not in ass.split("[Events]")[1]  # braces would become override tags
    assert f"{RLM}שלום (x){RLM}" in ass
    assert ",-1\n" in ass  # auto direction: a fixed charset scrambles mixed Hebrew/English lines


def test_ass_backslash_is_not_an_escape():
    body = to_ass([Cue(r"c:\new x\N", 0.0, 1.0)], 100, 100).split("[Events]")[1]
    assert "\\n" not in body and "\\N" not in body  # would become a line break
    assert "c:\\\u2060new x\\\u2060N" in body


def test_very_short_words_never_overlap():
    cues = group_words(words(("א.", 0.0, 0.5), ("ב.", 0.5, 0.5), ("ג", 0.52, 1.0)))
    for a, b in zip(cues, cues[1:]):
        assert a.start <= a.end <= b.start
