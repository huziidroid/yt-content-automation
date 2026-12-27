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


def test_single_scene_and_manual_override():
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
        assert m["layout"] == ("action" if genre == "Gaming" else "blur")
        assert m["position"] == "lower"
        edit = Edit(**m).model_dump()
        assert "vstack" not in picture_filter(edit, 1080, 1920)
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


def test_titles_use_the_result_and_not_an_analogy():
    from app.modules.clipping.publishing import align_post

    post = dict(title="Can laptops replace mechanics?", captionsByPlatform={"youtube": "Old"})
    speech = "You can install two AI agents. It feels like having a mechanic on hand."
    align_post(post, speech, "Technology", [])
    assert "AI agents" in post["title"] and "install" in post["socialCaption"]
    assert "captionsByPlatform" not in post
    post = dict(title="A surprise")
    align_post(post, "Why am I floating? Now I am stuck.", "Gaming", [])
    assert post["title"] == post["coverText"] == "Why am I floating?"
    assert "stuck" in post["socialCaption"]


def test_check_on_screen_dates_without_rewriting_transcript(monkeypatch):
    from unittest.mock import Mock

    import cv2

    from app.modules.media.inspection import date_warning

    capture = Mock()
    capture.read.return_value = (True, object())
    monkeypatch.setattr(cv2, "VideoCapture", lambda path: capture)
    monkeypatch.setattr("app.modules.clipping.vision.screen_text", lambda *a, **kw: ["May 2011"])
    assert "2011" in date_warning("mock", [(15, "2012.")])
    capture.release.assert_called_once()
    assert date_warning("mock", [(15, "2011")]) is None


def test_shortlist_rejects_even_small_repeats():
    from app.modules.clipping.services import shortlist

    clips = [dict(start=t, end=t + 30, score=99 - t, passage="Short cut.") for t in (0, 29, 30)]
    assert shortlist(clips, 3) == [clips[0], clips[2]]
    assert strategy.mechanic_score("How do you unlock this? The battle pass requires level 35.")
    assert not strategy.mechanic_score("Hold on. Hold on.")


def test_stream_noise_and_unfinished_actions_are_not_a_payoff():
    for text in ("Enemy in sight. Here we go!", "There is a car. More smoke!"):
        assert strategy.unresolved_call(text)
    assert not strategy.unresolved_call("Watch out! We escaped.")
    for text, genre in (
        ("I'm out! *gunshot* *gunshot* *gunshot* Oh no.", "Gaming"),
        ("The laptop is fine. I pushed it even harder.", "Technology"),
        ("We fixed those stream alerts. Look at that!", "Gaming"),
    ):
        item = dict(passage=text, score=80, checks=[], reason="")
        strategy.weigh(item, genre)
        assert item["checks"]


def test_subject_labels_need_evidence_and_hud_room():
    from app.modules.captions.public import overlays

    assert strategy.topic_label("It is a thing of beauty.") is None
    assert strategy.topic_label("The screen worked in sunlight.") == "Screen in sunlight"
    edit = Edit(
        start=0,
        end=8,
        layout="action",
        position="lower",
        captions="word",
        cues=[cue(1, 3, "An important warning!")],
    ).model_dump()

    def margin(layout):
        content = overlays(edit | {"layout": layout}, 360, 640)
        style = next(line for line in content.splitlines() if line.startswith("Style: Words"))
        return int(style.split(",")[-2])

    assert 0 < margin("action") < margin("blur") < margin("fill")


def test_negative_or_unrelated_results_cannot_supply_headlines():
    from app.modules.clipping.publishing import demonstrated_result

    assert not demonstrated_result(["A new 3D design.", "I never saved the STL file."])
    assert not demonstrated_result(
        ["I had to install a keyboard driver.", "This laptop cannot run AI agents."]
    )
    assert not demonstrated_result(["I tried to print a 3D model.", "I saved our old STL."])
    result = demonstrated_result(["I exported the new model to OBJ."])
    assert result[0] == "3D model to OBJ" and "OBJ" in result[1]


def test_challenge_without_tally_can_use_a_real_warning():
    post = strategy.game_post("I can't tell. Your shield is broken! Get out!", "$3 per kill")
    assert post["coverText"] == "Your shield is broken!"
    assert post["coverText"] in post["socialCaption"]
    assert strategy.game_post("That weapon costs $3.", "$3 per kill") is None


def test_keep_hardware_terms_in_cover_and_response_in_copy():
    from app.modules.clipping.public import headline_terms
    from app.modules.clipping.publishing import align_post

    post = dict(title="An upgrade")
    align_post(post, "The shop replaced the CPU and RAM. We tried again.", "Technology", [])
    assert headline_terms(post["coverText"]) == {"cpu", "ram"}
    assert "replaced" in post["socialCaption"]
    post = dict(title="An adventure")
    align_post(post, "Why am I floating? I'm stuck. That was close.", "Gaming", [])
    assert "stuck" in post["socialCaption"]


def test_verdict_before_another_test_is_a_natural_stop():
    from app.modules.clipping.story import demonstration_end

    group = [
        cue(0, 6, "Can I use this screen in the sun?"),
        cue(6, 10, "The colors were still bright."),
        cue(10, 14, "That was a huge win for me."),
        cue(14, 18, "Next I opened the camera app."),
    ]
    assert demonstration_end(group) == group[:3]
    group[-1]["text"] = "Even the small text stayed clear."
    assert demonstration_end(group) == group
    group[2]["text"] = "Was that a huge win?"
    group[-1]["text"] = "Next I tried it outside and got the answer."
    assert demonstration_end(group) == group


def test_black_outro_is_not_a_continuing_scene():
    from app.modules.clipping.services import picture_end

    visible = [dict(black=False)] * 20
    black = [dict(black=True, level=0.3)] * 12
    assert picture_end(visible + black, 31.7) == 20
    assert picture_end(visible + black[:2], 22) == 22
    assert picture_end(visible + black + visible, 52) == 52
    assert picture_end(black, 12) == 12


def test_gaming_verdict_preserves_rate_as_a_target():
    from app.modules.clipping.publishing import align_post

    item = dict(title="Benchmark")
    speech = "This is a gaming test. The target was 60 frames per second. It felt smooth."
    align_post(item, speech, "Technology", [])
    assert "target was 60" in item["socialCaption"]
    assert "felt smooth" in item["socialCaption"]
