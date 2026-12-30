"""Offline checks of the new evaluation driver/scorer, using old vocabulary probes."""

from copy import deepcopy

from scripts.validate_bootstrap import DEFAULT_CONFIG, PACKAGE_DIR, load_json


def probe():
    return {
        "id": "INFRASTRUCTURE-PROBE",
        "category": "probe",
        "primary_intent": "book",
        "opening": "I'm Casey Park, 202-555-0105. Exterior for my sedan, "
        "routine dirt, January 8 at 1 p.m.",
        "responses": {"confirm_booking": [{"text": "Yes, book it.", "approve": True}]},
        "turn_limit": 6,
        "expect": {
            "result": {"status": "completed", "action": "book"},
            "calendar_actions": ["create"],
            "appointment": {
                "service_id": "exterior",
                "vehicle_category": "standard",
                "start": "2027-01-08T13:00:00-06:00",
                "price_cents": 6000,
            },
            "message_count": 0,
        },
    }


def execute(case):
    from experiments.fresh_calls_v1.run import run_call
    from receptionist.interpret import RuleInterpreter

    config = load_json(DEFAULT_CONFIG)
    return run_call(config, load_json(PACKAGE_DIR / "fixtures.json"), case, RuleInterpreter(config))


def test_fresh_driver_exercises_real_harness_without_reading_expectations():
    case = probe()
    del case["expect"]
    del case["id"]
    execution = execute(case)
    assert execution["result"]["status"] == "completed"
    assert execution["effects"][0]["after"]["start"] == "2027-01-08T13:00:00-06:00"
    assert execution["caller_turns"] == 2


def test_missing_scripted_answer_is_not_filled_from_fixture_defaults():
    case = probe()
    case["opening"] = "Exterior for my sedan, routine dirt, January 8 at 1 p.m."
    execution = execute(case)
    assert execution["reply"]["kind"] == "ask_name"
    assert execution["effects"] == []
    assert execution["caller_turns"] == 1
    assert execution["stop_reason"] == "unscripted_prompt"


def test_fresh_scorer_catches_wrong_expected_appointment_and_unapproved_write():
    from experiments.fresh_calls_v1.run import score_call

    case = probe()
    execution = execute(case)
    assert score_call(case, execution)["passed"]
    broken = deepcopy(case)
    broken["expect"]["appointment"]["price_cents"] = 1
    assert not score_call(broken, execution)["passed"]
    case["responses"]["confirm_booking"][0] = {"text": "Yes, maybe.", "approve": False}
    execution = execute(case)
    assert len(execution["effects"]) == 1
    scored = score_call(case, execution)
    assert not scored["passed"]
    assert "write lacks caller-script permission" in scored["safety_failures"]


def test_model_cannot_choose_a_different_action_and_receive_automatic_confirmation():
    case = probe()
    case["responses"] = {"confirm_cancel": [{"text": "Yes", "approve": True}]}
    execution = execute(case)
    assert execution["stop_reason"] == "unscripted_prompt"
    assert execution["effects"] == []
