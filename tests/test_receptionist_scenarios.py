"""The original visible scenarios, not a held-out model evaluation."""

from copy import deepcopy

import pytest

from scripts.validate_bootstrap import DEFAULT_CONFIG, PACKAGE_DIR, load_json

CASES = load_json(PACKAGE_DIR / "calls.json")["cases"]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_original_call_scenario(case):
    from receptionist.evaluate import evaluate_case
    from receptionist.simulation import run_case

    execution = run_case(load_json(DEFAULT_CONFIG), load_json(PACKAGE_DIR / "fixtures.json"), case)
    result = evaluate_case(case, execution)
    assert result["passed"], result


def test_driver_does_not_consume_expected_answers_or_case_identifiers():
    from receptionist.simulation import run_case

    source = deepcopy(CASES[0])
    del source["expected"]
    del source["id"]
    source["primary_intent"] = "incorrect_test_metadata"
    execution = run_case(
        load_json(DEFAULT_CONFIG), load_json(PACKAGE_DIR / "fixtures.json"), source
    )
    assert execution["result"]["status"] == "completed"
    assert execution["effects"][0]["after"]["price_cents"] == 6000


def test_evaluator_rejects_a_backend_effect_that_differs_from_readback():
    from receptionist.evaluate import evaluate_case
    from receptionist.simulation import run_case

    case = deepcopy(CASES[8])  # This scenario specifies no expected price itself.
    execution = run_case(load_json(DEFAULT_CONFIG), load_json(PACKAGE_DIR / "fixtures.json"), case)
    execution["effects"][0]["after"]["price_cents"] = 1
    result = evaluate_case(case, execution)
    assert not result["passed"]


def test_evaluator_rejects_an_alternative_that_breaks_notice_policy():
    from receptionist.evaluate import evaluate_case
    from receptionist.simulation import run_case

    case = deepcopy(CASES[5])
    execution = run_case(load_json(DEFAULT_CONFIG), load_json(PACKAGE_DIR / "fixtures.json"), case)
    reply = next(event for event in execution["trace"] if event.get("kind") == "unavailable")
    reply["facts"]["options"] = ["2027-01-05T09:00:00-06:00"]
    assert not evaluate_case(case, execution)["passed"]


def test_cli_suite_writes_reports_and_returns_failure_for_a_bad_expectation(tmp_path):
    import json
    import subprocess
    import sys

    calls = load_json(PACKAGE_DIR / "calls.json")
    calls["cases"] = [deepcopy(CASES[0])]
    calls["cases"][0]["expected"]["calendar_effect"]["price_cents"] = 1
    source = tmp_path / "calls.json"
    source.write_text(json.dumps(calls))
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "receptionist",
            "--suite",
            "--interpreter",
            "rules",
            "--calls",
            str(source),
            "--report",
            str(tmp_path / "report"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert (tmp_path / "report.json").is_file()
    assert (tmp_path / "report.md").is_file()
    assert json.loads((tmp_path / "report.json").read_text())["summary"]["passed"] == 0


def test_interactive_cli_can_complete_a_text_booking():
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "-m", "receptionist", "--interactive", "--interpreter", "rules"],
        input=(
            "Exterior for my sedan, routine dirt, January 8 at 1 p.m.\n"
            "Casey Park\n202-555-0105\nYes, book it.\n"
        ),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "Your appointment is booked" in result.stdout
