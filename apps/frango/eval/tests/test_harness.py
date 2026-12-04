"""Enough tests that a refactor cannot quietly change a number."""

from __future__ import annotations

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from frangoeval import cases as cs
from frangoeval import metrics, schemas, shots
from frangoeval.backends import build, load_config

ROOT = pathlib.Path(__file__).resolve().parent.parent
SYNTHETIC = ROOT / "cases" / "synthetic"


# ------------------------------------------------------------------- corpus


def test_synthetic_corpus_loads_and_covers_every_intent():
    loaded = cs.load(SYNTHETIC)
    assert loaded
    seen = {c.intent for c in loaded}
    assert seen == set(schemas.INTENTS), f"intents with no case: {set(schemas.INTENTS) - seen}"


def test_duplicate_ids_are_rejected(tmp_path):
    (tmp_path / "a.yaml").write_text(
        "cases:\n  - {id: x, text: oi, intent: out_of_scope}\n", encoding="utf-8")
    (tmp_path / "b.yaml").write_text(
        "cases:\n  - {id: x, text: ola, intent: out_of_scope}\n", encoding="utf-8")
    with pytest.raises(cs.CaseError, match="duplicate"):
        cs.load(tmp_path)


def test_an_intent_outside_the_set_is_rejected(tmp_path):
    (tmp_path / "a.yaml").write_text(
        "cases:\n  - {id: x, text: oi, intent: banana}\n", encoding="utf-8")
    with pytest.raises(cs.CaseError, match="intent"):
        cs.load(tmp_path)


def test_a_role_outside_the_glossary_is_rejected(tmp_path):
    (tmp_path / "a.yaml").write_text(
        "cases:\n  - id: x\n    text: oi\n    intent: set_log\n"
        "    extract: {sets: [{role: main}]}\n", encoding="utf-8")
    with pytest.raises(cs.CaseError, match="glossary role"):
        cs.load(tmp_path)


def test_drop_set_flattens_to_two_sets():
    by_id = {c.id: c for c in cs.load(SYNTHETIC)}
    flat = cs.flatten_extract(by_id["syn-drop-01"].extract)
    assert flat["set_count"] == 2
    assert flat["load_value"] == 30.0
    assert flat["role"] == "working"


def test_a_pin_load_is_not_kilos():
    by_id = {c.id: c for c in cs.load(SYNTHETIC)}
    flat = cs.flatten_extract(by_id["syn-pin-01"].extract)
    assert flat["load_kind"] == "pin" and flat["load_value"] == 5.0


# ------------------------------------------------------------------ metrics


def test_cold_calls_stay_out_of_the_warm_percentiles():
    recs = [
        {"latency_ms": 100, "cold": False},
        {"latency_ms": 120, "cold": False},
        {"latency_ms": 9000, "cold": True},
    ]
    lat = metrics.latency(recs)
    assert lat.n_warm == 2 and lat.n_cold == 1
    assert lat.p50_ms == 110
    assert lat.cold_p50_ms == 9000
    assert lat.cold_penalty_ms == 8890


def test_percentile_interpolates():
    assert metrics.percentile([1, 2, 3, 4], 50) == 2.5
    assert metrics.percentile([], 50) is None


def test_validity_is_independent_of_accuracy():
    recs = [
        {"valid": True, "expected_intent": "set_log", "parsed": {"intent": "question"}},
        {"valid": False, "expected_intent": "set_log", "error": "no tool_calls"},
    ]
    v = metrics.validity(recs)
    r = metrics.routing(recs, schemas.INTENTS)
    assert v["rate"] == 0.5
    assert r["accuracy"] == 0.0  # well-formed and wrong is still wrong
    assert v["failures"] == {"no tool_calls": 1}


def test_an_invalid_answer_shows_up_in_the_confusion_matrix():
    recs = [{"valid": False, "expected_intent": "set_log", "error": "invalid JSON"}]
    r = metrics.routing(recs, schemas.INTENTS)
    assert r["confusion"]["set_log"]["«invalid»"] == 1


def test_fields_both_sides_leave_empty_count_as_correct():
    recs = [{
        "valid": True,
        "expected_fields": {f: None for f in cs.EXTRACT_FIELDS},
        "actual_fields": {f: None for f in cs.EXTRACT_FIELDS},
    }]
    e = metrics.extraction(recs)
    assert e["exact_row_accuracy"] == 1.0


def test_one_wrong_field_breaks_the_row_but_not_the_others():
    exp = {f: None for f in cs.EXTRACT_FIELDS} | {"reps": 12.0, "load_value": 60.0}
    got = dict(exp) | {"rir": 3.0}
    e = metrics.extraction([{"valid": True, "expected_fields": exp, "actual_fields": got}])
    assert e["exact_row_accuracy"] == 0.0
    assert e["per_field"]["reps"]["accuracy"] == 1.0
    assert e["per_field"]["rir"]["accuracy"] == 0.0


def test_a_perfectly_confident_and_perfectly_right_backend_has_zero_error():
    recs = [
        {"expected_intent": "set_log", "probabilities": {"set_log": 1.0, "question": 0.0}},
        {"expected_intent": "question", "probabilities": {"set_log": 0.0, "question": 1.0}},
    ]
    c = metrics.calibration(recs)
    assert c["brier_top_label"] == pytest.approx(0.0)
    assert c["ece"] == pytest.approx(0.0)


def test_overconfidence_shows_up_as_calibration_error():
    recs = [
        {"expected_intent": "set_log", "probabilities": {"set_log": 0.95, "question": 0.05}},
        {"expected_intent": "question", "probabilities": {"set_log": 0.95, "question": 0.05}},
    ]
    c = metrics.calibration(recs)
    assert c["ece"] == pytest.approx(0.45)  # 95% sure, right half the time


def test_calibration_is_none_without_probabilities():
    assert metrics.calibration([{"expected_intent": "set_log"}]) is None


def test_cost_per_thousand_calls():
    c = metrics.cost([{"cost_usd": 0.001}, {"cost_usd": 0.003}])
    assert c["usd_per_1k_calls"] == pytest.approx(2.0)


# -------------------------------------------------------------------- shots


def test_a_case_never_retrieves_itself():
    loaded = cs.load(SYNTHETIC)
    picked = shots.select(loaded[0], loaded, 3, strategy="random")
    assert loaded[0].id not in {c.id for c in picked}
    assert len(picked) == 3


def test_zero_shots_is_empty():
    loaded = cs.load(SYNTHETIC)
    assert shots.select(loaded[0], loaded, 0, strategy="random") == []


def test_examples_become_alternating_turns():
    loaded = cs.load(SYNTHETIC)
    msgs = shots.as_messages(loaded[:2], "route")
    assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"]
    assert loaded[0].intent in msgs[1]["content"]


# ----------------------------------------------------------------- backends


def test_every_configured_backend_builds():
    config = load_config(ROOT / "backends.yaml")
    assert config
    for name in config:
        b = build(name, config)
        p = b.provenance()
        assert p["backend"] == name and "kind" in p
        b.close()


def test_a_text_backend_declines_an_audio_call():
    from frangoeval.backends import Call

    config = load_config(ROOT / "backends.yaml")
    text = build("qwen38-27b-schema", config)
    audio = build("gemma4-e4b-audio", config)
    call = Call(task="extract", text=None, audio=pathlib.Path("x.ogg"))
    assert not text.supports(call)
    assert audio.supports(call)
    text.close()
    audio.close()


def test_a_decision_model_declines_extraction():
    from frangoeval.backends import Call

    config = load_config(ROOT / "backends.yaml")
    b = build("laya-pt-es", config)
    assert b.supports(Call(task="route", text="oi"))
    assert not b.supports(Call(task="extract", text="oi"))
    b.close()


# ---------------------------------------------------------------- systemone


def test_a_decision_model_answers_routing_only():
    from frangoeval.backends import Call, build, load_config

    b = build("laya-gguf", load_config(ROOT / "backends.yaml"))
    assert b.supports(Call(task="route", text="oi"))
    assert not b.supports(Call(task="extract", text="oi"))
    b.close()


def test_the_systemone_body_asks_one_choice_question_over_the_six_intents():
    from frangoeval.backends import Call, build, load_config

    b = build("laya-gguf", load_config(ROOT / "backends.yaml"))
    body = b._body(Call(task="route", text="fiz 12 com 60"))
    assert body["state"] == "fiz 12 com 60"
    q = body["questions"]["intent"]
    assert q["type"] == "choice"
    assert set(q["criteria"]) == set(schemas.INTENTS)
    b.close()


def test_an_audio_decision_backend_sends_a_data_url_and_no_state(tmp_path):
    from frangoeval.backends import Call, build, load_config

    wav = tmp_path / "x.wav"
    wav.write_bytes(b"RIFF\x00\x00\x00\x00WAVEfmt ")  # native format: no ffmpeg
    b = build("d1-omni-2b-audio", load_config(ROOT / "backends.yaml"))
    body = b._body(Call(task="route", text=None, audio=wav))
    assert body["state"] is None
    assert body["audio"][0].startswith("data:audio/wav;base64,")
    b.close()


def test_the_systemone_prompt_version_is_recorded_not_the_chat_one():
    from frangoeval import prompts

    assert prompts.SYSTEMONE_PROMPT_VERSION != prompts.ROUTE_PROMPT_VERSION


# ------------------------------------------------------------------ collect


def test_the_quotas_match_the_collection_sheet():
    from frangoeval import prompts_collect as pc

    assert pc.TOTAL == 50
    by_intent: dict[str, int] = {}
    for s in pc.SLOTS:
        by_intent[s.intent] = by_intent.get(s.intent, 0) + s.n
    assert by_intent == {
        "set_log": 20, "deviation": 7, "question": 7,
        "correction": 6, "session_control": 6, "out_of_scope": 4,
    }


def test_every_slot_asks_for_a_real_intent_and_names_a_situation():
    from frangoeval import prompts_collect as pc

    for s in pc.SLOTS:
        assert s.intent in schemas.INTENTS, s.key
        assert s.situation.strip() and s.why.strip(), s.key
        assert s.audio <= s.n, s.key


def test_a_collected_case_is_one_the_harness_loader_accepts(tmp_path):
    from frangoeval.collect import Store

    store = Store(tmp_path, None)
    out = store.save({
        "slot": "set_clean", "intent": "set_log",
        "text": "fiz 12 com 60, sobrou umas duas",
        "extract": {"exercise": "supino inclinado", "sets": [
            {"load_kind": "kg", "load_value": "60", "reps": "12", "rir": "2", "role": "working"}]},
    })
    assert out["id"] == "set_clean-01"
    loaded = cs.load(tmp_path)          # the harness's own loader, not a copy
    assert len(loaded) == 1
    flat = cs.flatten_extract(loaded[0].extract)
    assert flat["load_value"] == 60.0 and flat["reps"] == 12.0 and flat["rir"] == 2.0


def test_ids_keep_counting_within_a_slot(tmp_path):
    from frangoeval.collect import Store

    store = Store(tmp_path, None)
    for _ in range(3):
        store.save({"slot": "oos", "intent": "out_of_scope", "text": "bom dia"})
    assert [c["id"] for c in store.read()] == ["oos-01", "oos-02", "oos-03"]


def test_an_empty_utterance_is_refused(tmp_path):
    from frangoeval.collect import Store

    with pytest.raises(ValueError, match="empty"):
        Store(tmp_path, None).save({"slot": "oos", "intent": "out_of_scope", "text": "   "})


def test_blank_set_rows_are_dropped_rather_than_saved_as_nulls(tmp_path):
    from frangoeval.collect import Store

    store = Store(tmp_path, None)
    store.save({
        "slot": "set_clean", "intent": "set_log", "text": "fiz 10 com 50",
        "extract": {"exercise": "", "sets": [
            {"load_kind": "kg", "load_value": "50", "reps": "10", "rir": "", "role": "working"},
            {"load_kind": "unknown", "load_value": "", "reps": "", "rir": "", "role": "working"}]},
    })
    case = store.read()[0]
    assert len(case["extract"]["sets"]) == 1
    assert case["extract"]["exercise"] is None


def test_deleting_a_case_takes_its_audio_with_it(tmp_path):
    import base64

    from frangoeval.collect import Store

    store = Store(tmp_path, None)
    store.save({"slot": "oos", "intent": "out_of_scope", "text": "oi",
                "audio_b64": base64.b64encode(b"RIFFxxxxWAVE").decode(), "audio_ext": "wav"})
    audio = tmp_path / "audio" / "oos-01.wav"
    assert audio.exists()
    store.delete("oos-01")
    assert not audio.exists() and store.read() == []
