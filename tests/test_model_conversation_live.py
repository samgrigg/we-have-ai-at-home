"""Opt-in semantic regression checks; these make real, billable model requests."""

import os
from datetime import datetime
from pathlib import Path

import pytest

from scripts.validate_bootstrap import DEFAULT_CONFIG, PACKAGE_DIR, load_json

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_MODEL_TESTS") != "1",
    reason="Set RUN_LIVE_MODEL_TESTS=1 explicitly to make live model requests.",
)


@pytest.mark.parametrize(
    ("utterance", "negative", "requested_date"),
    [
        pytest.param("I'll try another day.", True, None, id="deferral"),
        pytest.param(
            "Could we try January 9 at 1 p.m. instead?", False, "2027-01-09", id="new-date"
        ),
    ],
)
def test_alternative_offer_distinguishes_deferral_from_continuation(
    utterance, negative, requested_date
):
    from receptionist.model_interpreter import ModelInterpreter

    model = ModelInterpreter.from_environment(load_json(DEFAULT_CONFIG))
    try:
        result = model.interpret(
            utterance,
            task="book",
            pending="unavailable",
            now=datetime.fromisoformat("2027-01-05T08:00:00-06:00"),
        )
        assert result.negative is negative
        assert result.fields.get("date") == requested_date
        assert model.metrics["model_calls"] == 1
        assert model.metrics["reasoning_tokens"] == 0
    finally:
        model.client.close()


@pytest.mark.parametrize("case_id", ["FRESH-29", "FRESH-22", "FRESH-14", "FRESH-18", "FRESH-21"])
def test_reported_fresh_call_failures_are_fixed(case_id):
    from experiments.fresh_calls_v1.run import run_call, score_call
    from receptionist.model_interpreter import ModelInterpreter

    cases = load_json(
        Path(__file__).resolve().parents[1] / "experiments/fresh_calls_v1/calls.json"
    )["cases"]
    case = next(case for case in cases if case["id"] == case_id)
    config = load_json(DEFAULT_CONFIG)
    model = ModelInterpreter.from_environment(config)
    try:
        execution = run_call(config, load_json(PACKAGE_DIR / "fixtures.json"), case, model)
        scored = score_call(case, execution)
        assert scored["passed"], {
            "score": scored,
            "reply": execution["reply"],
            "result": execution["result"],
        }
    finally:
        model.client.close()


@pytest.mark.parametrize(
    ("utterance", "handoff"),
    [
        ("Alex Morgan. One of my appointments needs moving, but I've got two booked.", None),
        ("I have several bookings; please cancel just one of them.", None),
        ("Please move both of my appointments.", "multiple_vehicles_or_operations"),
        (
            "Cancel my full detail on January 7 and cancel my exterior wash on January 6.",
            "multiple_vehicles_or_operations",
        ),
        ("I want to book an exterior for two cars.", "multiple_vehicles_or_operations"),
    ],
)
def test_existing_appointment_count_is_distinct_from_requested_operations(utterance, handoff):
    from receptionist.model_interpreter import ModelInterpreter

    model = ModelInterpreter.from_environment(load_json(DEFAULT_CONFIG))
    try:
        parsed = model.interpret(
            utterance,
            task=None,
            pending="welcome",
            now=datetime.fromisoformat("2027-01-05T08:00:00-06:00"),
        )
        assert parsed.handoff == handoff
    finally:
        model.client.close()


@pytest.mark.parametrize(
    ("utterance", "service", "category", "topics"),
    [
        ("What does a full detail on a minivan cost?", "full", "large", ["service"]),
        ("How much for a full detail?", "full", None, ["service"]),
        ("What would it cost for my minivan?", None, "large", ["service"]),
        ("What are your hours and address?", None, None, ["hours", "location"]),
    ],
)
def test_faq_extracts_supplied_entities_without_inventing_missing_ones(
    utterance, service, category, topics
):
    from receptionist.model_interpreter import ModelInterpreter

    model = ModelInterpreter.from_environment(load_json(DEFAULT_CONFIG))
    try:
        parsed = model.interpret(
            utterance,
            task=None,
            pending="welcome",
            now=datetime.fromisoformat("2027-01-05T08:00:00-06:00"),
        )
        assert parsed.intent == "faq"
        assert parsed.fields.get("service_id") == service
        assert parsed.fields.get("vehicle_category") == category
        assert set(parsed.faq_topics) == set(topics)
        assert parsed.handoff is None
        assert model.metrics["reasoning_tokens"] == 0
    finally:
        model.client.close()
