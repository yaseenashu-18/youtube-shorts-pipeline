import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shorts_pipeline.captions import group_words, words_from_whisperx, write_ass
from shorts_pipeline.highlight import find_highlights
from shorts_pipeline.utils import parse_time


def test_parse_time():
    assert parse_time("90") == 90
    assert parse_time("01:30") == 90
    assert parse_time("1:02:03") == 3723


def test_whisperx_words_interpolate_numbers():
    payload = {"segments": [{"speaker": "SPEAKER_00", "words": [
        {"word": "We", "start": 0.0, "end": 0.2},
        {"word": "grew"},
        {"word": "300%", "start": 0.8, "end": 1.1},
    ]}]}
    words = words_from_whisperx(payload)
    assert [w.text for w in words] == ["We", "grew", "300%"]
    assert 0.2 <= words[1].start < words[1].end <= 0.8
    assert words[0].speaker == "SPEAKER_00"


def test_caption_groups_and_ass(tmp_path):
    payload = {"segments": [{"words": [
        {"word": w, "start": i * 0.4, "end": i * 0.4 + 0.35}
        for i, w in enumerate("This is the secret nobody tells you".split())
    ]}]}
    words = words_from_whisperx(payload)
    assert all(len(g) <= 3 for g in group_words(words))
    ass = write_ass(words, tmp_path / "captions.ass", hook="Watch this")
    text = ass.read_text()
    assert "WATCH THIS" in text
    assert "secret" in text  # lit-word preset is lowercase


def test_highlight_finder_prefers_hook():
    sentence = ("Welcome back to the channel today we talk about many normal "
                "things and some regular updates for everyone here. ")
    hook = ("Stop making this mistake because we grew 300% in 30 days "
            "and nobody tells you this secret truth about money. ")
    words, t = [], 0.0
    for block in [sentence * 3, hook * 2, sentence * 3]:
        for token in block.split():
            words.append(type("W", (), {"text": token, "start": t, "end": t + 0.32,
                                        "speaker": None, "score": None})())
            t += 0.36
    clips = find_highlights(words, count=3, min_seconds=12, max_seconds=40)
    assert clips
    assert max(c.score for c in clips) > 3


def test_youtube_json3_and_remap():
    from shorts_pipeline.captions import remap_words, words_from_youtube_json3
    payload = {"events": [
        {"tStartMs": 1000, "segs": [{"utf8": "देखो"}, {"utf8": " भाई", "tOffsetMs": 400}]},
        {"tStartMs": 3000, "segs": [{"utf8": "धमाका"}]},
    ]}
    words = words_from_youtube_json3(payload)
    assert [w.text for w in words] == ["देखो", "भाई", "धमाका"]
    assert words[1].start == 1.4
    remapped = remap_words(words, [(0.9, 2.0), (2.9, 3.6)])
    assert abs(remapped[2].start - 1.2) < 0.01


def test_hinglish_transliteration_latin_only():
    from shorts_pipeline.captions import Word, to_latin_words, transliterate_word
    assert transliterate_word("हम") == "hum"
    assert transliterate_word("हैं") == "hain"
    words = to_latin_words([Word("हम", 0, 0.3), Word("जा", 0.3, 0.6),
                            Word("रहे", 0.6, 0.9), Word("Beast", 0.9, 1.2)])
    assert [w.text for w in words] == ["hum", "jaa", "rahe", "Beast"]
    assert words[2].start == 0.6  # timestamps preserved


def test_llm_none_provider_fails_soft():
    from shorts_pipeline import llm
    assert llm.score_clips([{"index": 0, "start": 0, "end": 30,
                             "transcript": "test"}], provider="none") is None
    assert llm.transliterate_words(["हम"], provider="none") is None


def test_caption_presets(tmp_path):
    from shorts_pipeline.captions import Word, write_ass
    from shorts_pipeline.presets import preset_names
    assert {"lit-word", "marquee", "scribble", "night-card", "hype",
            "billboard", "neon"} <= set(preset_names())
    words = [Word("remember", 0, 0.4), Word("the", 0.4, 0.6), Word("first", 0.6, 1.0)]
    ass = write_ass(words, tmp_path / "x.ass", style="lit-word")
    text = ass.read_text()
    assert "Poppins" in text and "remember" in text  # lowercase preset
    ass = write_ass(words, tmp_path / "y.ass", style="marquee",
                    highlight_override="#FF0000")
    assert "Playfair Display" in ass.read_text()
