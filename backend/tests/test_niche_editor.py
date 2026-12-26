from app.modules.captions.public import reading_speed
from app.modules.clipping import strategy
from app.modules.clipping.quality import finish
from app.modules.editor.schemas import Edit
from app.modules.rendering.public import picture_filter
from app.modules.transcription.verification import (
    disagreements,
    pace,
    repair_loops,
    retained_warnings,
)


def cue(start, end, text):
    return dict(
        start=start,
        end=end,
        text=text,
        words=[start + i * (end - start) / len(text.split()) for i in range(len(text.split()))],
    )


def test_review_both_recognizers_and_omissions():
    primary = [cue(0, 2, "I paid $2.00"), cue(7, 8, "uses memory")]
    other = [cue(0, 2, "I paid $200"), cue(7, 8, "uses 64GB")]
    spans = disagreements(primary, other)
    assert spans == [(0, 2), (7, 8)]
    assert list(retained_warnings({"verifyAt": spans}, dict(start=1, end=5)))
    assert not list(
        retained_warnings({"verifyAt": spans}, dict(start=2, end=9, cuts=[dict(start=6, end=9)]))
    )


def test_no_lost_speech_after_decoder_loop():
    bad = [cue(i, i + 1, "go now") for i in range(6)]
    assert repair_loops(bad, [])[0] == bad
    backup = [cue(0, 6, "She's past the finish line!")]
    fixed, spans = repair_loops(bad, backup)
    assert fixed == backup
    assert list(retained_warnings({"loopAt": spans}, dict(start=4, end=6)))


def test_pacing_keeps_measured_starts_and_uses_only_free_time():
    original = [cue(0, 0.55, "Three left now."), cue(1, 2, "He won!")]
    result = pace(original, 2)
    assert [r["words"] for r in result] == [r["words"] for r in original]
    assert 0.55 < result[0]["end"] <= 1
    assert reading_speed(dict(start=0, end=2, cues=result, captions="word"))[1] == 0


def test_gameplay_copy_requires_source_rule_and_real_play():
    assert strategy.game_post("Two left in the final circle!", None) is None
    assert strategy.game_post("No opponents here.", "$2 per kill") is None
    post = strategy.game_post("Two left in the final circle!", "$2 per kill")
    assert "$2-per-kill" in post["title"]
    assert "Two left in the final circle!" in post["socialCaption"]


def test_distinct_objectives_and_gaming_outro():
    def score(s, profile):
        c = dict(passage=s, score=80, reason="", checks=[])
        strategy.weigh(c, profile)
        return c["score"]

    assert score("Only two enemies left behind us. We escaped!", "Gaming") > score(
        "Thank you so much. Subscribe now and see you next time!", "Gaming"
    )
    technical = "Can you upgrade this laptop? It is cheaper to replace the battery."
    assert score(technical, "Technology") > score(technical, "Gaming")


def test_detail_layout_and_manual_override():
    for genre, category in [("Gaming", "Gaming"), ("Demonstration", "Technology")]:
        frames = [dict(faces=[], bands=[], motion=5, cut=False) for _ in range(8)]
        opts = dict(
            quality="studio",
            brief={"category": category},
            framing="auto",
            wide=True,
            ratio="9:16",
            captions=True,
        )
        info = dict(audio=True)
        m = dict(genre=genre, layout="fit", start=0, end=7, focus=[], x=50)
        finish(m, frames, info, opts)
        assert m["layout"] == "detail" and m["position"] == "middle"
        edit = Edit(**m).model_dump()
        assert "vstack" in picture_filter(edit, 1080, 1920)
        m.update(layout="fill")
        finish(m, frames, info, opts | {"framing": "fill"})
        assert m["layout"] == "fill"


def test_technology_headlines_do_not_turn_comparisons_into_tutorials():
    from app.modules.clipping.publishing import tech_headline

    source = "My laptop runs Linux. The audio works."
    assert not tech_headline("How to fix laptop audio", source)
    assert not tech_headline("Older laptops outlast newer laptops", source)
    assert tech_headline("Can this laptop run Linux?", source)


def test_recurring_terms_are_scoped_and_conservative():
    from app.modules.transcription.verification import vocabulary

    rows = [cue(0, 2, "I got elims. More elims."), cue(2, 4, "18 e-lips.")]
    assert vocabulary(rows, "Gaming")[-1]["text"] == "18 elims."
    assert vocabulary(rows, "Technology")[-1]["text"] == "18 e-lips."
    assert vocabulary(rows[1:], "Gaming")[-1] == rows[-1]


def test_decoder_boundary_requires_corresponding_next_sentence():
    from app.modules.transcription.verification import bridge_sentences

    source = [cue(118, 120, "This is"), cue(120, 122, "We checked that twice.")]
    backup = [cue(120, 122, "ready. We checked that twice.")]
    fixed = bridge_sentences(source, backup)
    assert fixed[-1]["text"] == backup[-1]["text"]
    assert not fixed[-1]["words"]
    assert bridge_sentences(source, [cue(120, 122, "ready. We checked")]) == source
    assert bridge_sentences(source, [cue(120, 122, "ready. We checked this")]) == source
    assert bridge_sentences(source, [cue(120, 122, "ready. We checked th")]) == source
    complete = [cue(118, 120, "This is ready"), source[-1]]
    assert bridge_sentences(complete, backup) == complete
    closed = [cue(118, 120, "Done."), source[-1]]
    assert bridge_sentences(closed, backup) == closed


def test_demo_topic_prefers_a_repeated_feature_to_a_passing_reference():
    speech = "Unlike Windows, the NoteBook runs Linux. This NoteBook has Linux support. The NoteBook has a dock."
    label, title = strategy.demo_topic(speech)
    assert label == "NoteBook + Linux"
    assert "Linux" in title and "dock" not in title
    assert not strategy.demo_topic("The NoteBook runs Linux.")
    assert not strategy.demo_topic("We saw an old device. It has changed.")
    comparison = (
        "The NoteBook has changed. Modern NoteBook RAM is fixed. Can you upgrade a NoteBook?"
    )
    assert strategy.demo_topic(comparison)[0] == "NoteBook upgrades?"
