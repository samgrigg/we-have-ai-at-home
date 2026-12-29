"""Configuration publication checks; no database, speech, model, or calendar calls."""

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

from scripts.validate_bootstrap import (
    DEFAULT_CONFIG,
    REQUIRED_CAPABILITIES,
    load_json,
    schema_validator,
    validate_config,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def config():
    return load_json(DEFAULT_CONFIG)


def replace(config, path, value):
    parent = config
    for key in path[:-1]:
        parent = parent[key]
    parent[path[-1]] = value


def codes(config, **kwargs):
    return {issue.code for issue in validate_config(config, **kwargs)}


def test_baseline_validates_without_mutation(config):
    original = deepcopy(config)
    assert validate_config(config) == []
    assert config == original


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("format_version",), "0.2.0"),
        (("unexpected",), "ignored?"),
        (("business", "unexpected"), True),
        (("services", 0, "variants", "standard", "price_cents"), -1),
        (("services", 0, "variants", "standard", "price_cents"), 60.5),
        (("services", 0, "variants", "standard", "service_minutes"), 0),
        (("scheduling", "weekly_hours", "tuesday"), [["9:00", "17:00"]]),
        (("scheduling", "weekly_hours", "tuesday"), [["09:00", "24:00"]]),
        (("scheduling", "weekly_hours", "tuesday"), [["09:00", "17:00", "18:00"]]),
        (("scheduling", "date_exceptions"), [{"date": "2027-02-30", "hours": []}]),
        (("scheduling", "date_exceptions"), [{"date": "2027-2-03", "hours": []}]),
        (("scheduling", "resource_capacity"), 2),
        (("scheduling", "cleanup_buffer_minutes"), 0),
        (("scheduling", "required_capabilities"), ["read_busy", "invented"]),
        (("workflows", "book", "explicit_confirmation_required"), False),
        (("workflows", "reschedule", "preserve_original_on_failure"), False),
        (("workflows", "cancel", "verified_existing_identity_required"), False),
        (("workflows", "cancel", "fee_cents"), 100),
        (("workflows", "message", "readback_required"), False),
        (("workflows", "faq", "approved_sources"), ["identity"]),
        (("identity", "caller_id_is_authorization"), True),
        (("identity", "trusted_verification_event_required"), False),
        (("conversation", "model_passes_per_completed_turn"), 2),
        (("conversation", "model_may_execute_tools"), True),
        (("conversation", "model_may_authorize_identity"), True),
        (("conversation", "material_correction_invalidates_confirmation"), False),
        (("conversation", "calendar_writes_require_final_utterance"), False),
        (("conversation", "max_unsuccessful_clarifications_per_issue"), 0),
        (("handoff", "mode"), "unimplemented_transfer"),
        (("reliability", "check_live_conflicts_before_commit"), False),
        (("reliability", "confirmation_after_backend_success_only"), False),
        (("reliability", "reconcile_unknown_outcome_before_retry"), False),
        (("business", "name"), "   "),
    ],
)
def test_structural_and_harness_contract_failures(config, path, value):
    replace(config, path, value)
    issues = validate_config(config)
    assert issues
    assert {issue.code for issue in issues} == {"SCHEMA"}
    assert any(issue.path.startswith("/" + str(path[0])) or issue.path == "" for issue in issues)


def test_missing_required_key_is_not_defaulted(config):
    del config["identity"]
    assert codes(config) == {"SCHEMA"}


@pytest.mark.parametrize("invalid_root", [None, [], "config", 1, True])
def test_invalid_shapes_do_not_enter_semantic_checks(invalid_root):
    assert codes(invalid_root) == {"SCHEMA"}


@pytest.mark.parametrize(
    ("path", "value", "expected_code"),
    [
        (("business", "timezone"), "Mars/Olympus", "SEM_TIMEZONE"),
        (("business", "timezone"), "/etc/passwd", "SEM_TIMEZONE"),
        (("scheduling", "start_grid_minutes"), 17, "SEM_GRID"),
        (("scheduling", "weekly_hours", "tuesday"), [["17:00", "09:00"]], "SEM_HOURS"),
        (("scheduling", "weekly_hours", "tuesday"), [["09:00", "09:00"]], "SEM_HOURS"),
        (
            ("scheduling", "weekly_hours", "tuesday"),
            [["09:00", "12:00"], ["11:30", "17:00"]],
            "SEM_HOURS",
        ),
        (
            ("scheduling", "weekly_hours", "tuesday"),
            [["13:00", "17:00"], ["09:00", "12:00"]],
            "SEM_HOURS",
        ),
        (
            ("scheduling", "date_exceptions"),
            [
                {"date": "2027-01-09", "hours": []},
                {"date": "2027-01-09", "hours": [["09:00", "17:00"]]},
            ],
            "SEM_EXCEPTION_DATE",
        ),
        (
            ("scheduling", "date_exceptions"),
            [{"date": "2027-01-09", "hours": [["17:00", "09:00"]]}],
            "SEM_HOURS",
        ),
        (("vehicle_categories", "large"), ["SUV", "  SEDAN  "], "SEM_ALIAS"),
        (("vehicle_categories", "standard"), ["sedan", "Sedan"], "SEM_ALIAS"),
        (("eligibility", "unsupported_vehicles"), ["  sUv "], "SEM_ELIGIBILITY"),
        (("eligibility", "allowed_condition"), "mold", "SEM_ELIGIBILITY"),
        (("services", 1, "id"), "exterior", "SEM_SERVICE_ID"),
        (("services", 1, "name"), " EXTERIOR ", "SEM_SERVICE_NAME"),
        (("services", 2, "includes_services"), ["missing_service"], "SEM_SERVICE_REFERENCE"),
        (("services", 2, "includes_services"), ["full"], "SEM_SERVICE_CYCLE"),
        (("services", 0, "variants", "standard", "service_minutes"), 600, "SEM_UNSCHEDULABLE"),
        (("workflows", "book", "required_fields"), ["name"], "SEM_BOOK_FIELDS"),
        (("workflows", "book", "confirmation_fields"), ["service_id"], "SEM_CONFIRMATION_FIELDS"),
        (("workflows", "message", "required_fields"), ["name"], "SEM_MESSAGE_FIELDS"),
        (("scheduling", "required_capabilities"), ["read_busy"], "SEM_CAPABILITIES"),
        (("handoff", "triggers"), ["caller_requests_staff"], "SEM_HANDOFFS"),
        (("handoff", "promises_not_authorized"), ["discount"], "SEM_PROMISES"),
    ],
)
def test_semantic_failures(config, path, value, expected_code):
    replace(config, path, value)
    assert expected_code in codes(config)


def test_category_variants_must_cover_exactly_the_declared_categories(config):
    del config["services"][0]["variants"]["large"]
    config["services"][1]["variants"]["invented"] = {"price_cents": 100, "service_minutes": 60}
    issues = validate_config(config)
    assert sum(issue.code == "SEM_VARIANTS" for issue in issues) == 2


def test_indirect_service_cycle(config):
    exterior = config["services"][0]
    del exterior["includes"]
    exterior["includes_services"] = ["full"]
    assert "SEM_SERVICE_CYCLE" in codes(config)


def test_all_weekly_days_closed(config):
    config["scheduling"]["weekly_hours"] = {day: [] for day in config["scheduling"]["weekly_hours"]}
    assert "SEM_NO_OPEN_HOURS" in codes(config)


def test_fit_check_accounts_for_grid_not_just_window_length(config):
    config["scheduling"]["weekly_hours"] = {
        day: [["09:10", "10:40"]] for day in config["scheduling"]["weekly_hours"]
    }
    issues = validate_config(config)
    assert any(
        issue.path == "/services/0/variants/standard/service_minutes"
        and issue.code == "SEM_UNSCHEDULABLE"
        for issue in issues
    )


def test_separated_windows_cannot_be_combined_to_fit_a_service(config):
    config["scheduling"]["weekly_hours"] = {
        day: [["09:00", "11:00"], ["12:00", "14:00"]]
        for day in config["scheduling"]["weekly_hours"]
    }
    assert "SEM_UNSCHEDULABLE" in codes(config)


def test_adjacent_hours_are_contiguous_and_closing_fit_is_inclusive(config):
    config["scheduling"]["weekly_hours"] = {
        day: [["09:00", "11:00"], ["11:00", "13:30"]]
        for day in config["scheduling"]["weekly_hours"]
    }
    # Largest variant occupies 240 + 30 minutes, exactly the 4.5-hour opening.
    assert validate_config(config) == []


def test_valid_date_overrides(config):
    config["scheduling"]["date_exceptions"] = [
        {"date": "2028-02-29", "hours": []},
        {"date": "2027-01-09", "hours": [["10:00", "12:00"]]},
    ]
    assert validate_config(config) == []


def test_other_adapter_and_owner_policy_values_are_not_hardcoded(config):
    config["scheduling"]["adapter"] = "fake_calendar"
    config["services"][0]["variants"]["standard"]["price_cents"] = 6500
    config["status"] = "synthetic_compiled_candidate"
    assert validate_config(config, available_capabilities=REQUIRED_CAPABILITIES) == []


def test_adapter_cannot_omit_required_write_capability(config):
    assert "SEM_ADAPTER_CAPABILITIES" in codes(
        config, available_capabilities=REQUIRED_CAPABILITIES - {"reschedule"}
    )
    assert "SEM_ADAPTER_CAPABILITIES" in codes(config, available_capabilities=set())


def test_schema_integer_numeric_spelling_does_not_crash_semantics(config):
    config["scheduling"]["start_grid_minutes"] = 30.0
    assert validate_config(config) == []


@pytest.mark.parametrize(
    "text",
    [
        '{"name": "first", "name": "second"}',
        '{"nested": {"name": "first", "name": "second"}}',
        '{"value": NaN}',
        '{"value": Infinity}',
        '{"value": -Infinity}',
        '{"value": 1e999}',
        '{"broken":',
    ],
)
def test_strict_json_loading(tmp_path, text):
    path = tmp_path / "bad.json"
    path.write_text(text)
    with pytest.raises(ValueError):
        load_json(path)


def test_every_config_object_declares_its_allowed_properties():
    def walk(schema):
        if isinstance(schema, dict):
            if schema.get("type") == "object":
                assert "additionalProperties" in schema
                if schema["additionalProperties"] is False:
                    assert set(schema["properties"]) >= set(schema["required"])
            for value in schema.values():
                walk(value)
        elif isinstance(schema, list):
            for value in schema:
                walk(value)

    walk(schema_validator().schema)


def test_cli_baseline_from_another_working_directory(tmp_path):
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/validate_bootstrap.py"), "--json"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"valid": True, "errors": []}


@pytest.mark.parametrize("contents", ['{"broken":', '{"unexpected": true}'])
def test_cli_bad_input_has_nonzero_exit_and_machine_readable_errors(tmp_path, contents):
    path = tmp_path / "invalid.json"
    path.write_text(contents)
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/validate_bootstrap.py"), str(path), "--json"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report["valid"] is False
    assert report["errors"]
    assert "Traceback" not in result.stderr


def test_cli_missing_input_file(tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/validate_bootstrap.py"),
            str(tmp_path / "missing.json"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "INPUT" in result.stdout
    assert "Traceback" not in result.stderr
