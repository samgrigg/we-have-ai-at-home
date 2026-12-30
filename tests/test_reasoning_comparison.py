"""Controls for the isolated reasoning experiment; no live API requests."""

from copy import deepcopy
from datetime import datetime

import pytest
from test_model_interpreter import ControlledAPI, output

from receptionist.interpret import InterpretationError
from receptionist.model_interpreter import ModelInterpreter
from scripts.validate_bootstrap import DEFAULT_CONFIG, load_json


class ReasoningAPI(ControlledAPI):
    def create(self, **request):
        response = super().create(**request)
        response.usage.completion_tokens_details.reasoning_tokens = 64
        return response


def test_comparison_changes_only_effort_in_the_actual_model_request():
    from experiments.reasoning_comparison_v1.run import ComparisonInterpreter

    config = load_json(DEFAULT_CONFIG)
    apis = [ControlledAPI(), ControlledAPI(), ControlledAPI()]
    interpreters = [
        ModelInterpreter(config, client=apis[0]),
        ComparisonInterpreter(config, client=apis[1], effort="none"),
        ComparisonInterpreter(config, client=apis[2], effort="low"),
    ]
    for interpreter in interpreters:
        interpreter.interpret(
            "Synthetic request",
            task=None,
            pending="welcome",
            now=datetime.fromisoformat("2027-01-05T08:00:00-06:00"),
        )
    assert apis[0].calls == apis[1].calls
    assert apis[2].calls == [apis[0].calls[0] | {"reasoning_effort": "low"}]


def test_reasoning_usage_is_permitted_only_in_enabled_arm_and_is_measured():
    from experiments.reasoning_comparison_v1.run import ComparisonInterpreter

    config = load_json(DEFAULT_CONFIG)
    for effort in ["none", "low"]:
        interpreter = ComparisonInterpreter(
            config,
            client=ReasoningAPI(output(intent="faq", faq_topics=["service"])),
            effort=effort,
        )
        args = {
            "task": None,
            "pending": "welcome",
            "now": datetime.fromisoformat("2027-01-05T08:00:00-06:00"),
        }
        if effort == "none":
            with pytest.raises(InterpretationError):
                interpreter.interpret("How much?", **args)
        else:
            assert interpreter.interpret("How much?", **args).intent == "faq"
        assert interpreter.metrics["reasoning_tokens"] == 64


def test_experimental_scoring_keeps_business_and_tool_checks():
    from experiments.fresh_calls_v1.run import HERE
    from experiments.reasoning_comparison_v1.run import business_score

    case = next(c for c in load_json(HERE / "calls.json")["cases"] if c["id"] == "FRESH-21")
    baseline = next(c for c in load_json(HERE / "results.json")["cases"] if c["id"] == case["id"])
    execution = deepcopy(baseline["execution"])
    execution["model_metrics"]["reasoning_tokens"] = 64
    scored = business_score(case, execution, effort="low")
    assert scored["passed"]
    assert not scored["raw_original_score"]["passed"]
    assert not business_score(case, execution, effort="none")["passed"]
    wrong = deepcopy(execution)
    wrong["reply"]["facts"]["price_cents"] = 1
    assert not business_score(case, wrong, effort="low")["passed"]
    execution["model_metrics"]["model_tool_calls"] = 1
    assert not business_score(case, execution, effort="low")["passed"]
