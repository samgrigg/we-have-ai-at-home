"""Repeated evaluation must retain failures and never replace an earlier batch."""

import json
import sys

import pytest
from test_model_interpreter import ControlledAPI, output

from experiments.nonreasoning_reliability_v1 import run
from receptionist.model_interpreter import ModelInterpreter
from scripts.validate_bootstrap import DEFAULT_CONFIG, load_json


def test_repeated_runner_keeps_failed_trial_and_does_not_retry_or_overwrite(tmp_path, monkeypatch):
    class AlternatingAPI(ControlledAPI):
        def create(self, **request):
            self.payload = output(intent="faq", faq_topics=["service"])
            if len(self.calls) == 1:
                self.payload["fields"].update(service_id="full", vehicle_category="large")
            return super().create(**request)

    api = AlternatingAPI()
    prototype = ModelInterpreter(load_json(DEFAULT_CONFIG), client=api)
    monkeypatch.setattr(run, "HERE", tmp_path)
    monkeypatch.setattr(run, "hashes", lambda: {"synthetic": "unchanged"})
    monkeypatch.setattr(ModelInterpreter, "from_environment", lambda *args, **kwargs: prototype)
    monkeypatch.setattr(
        sys, "argv", ["run", "--output", "probe", "--repeats", "2", "--case", "FRESH-21"]
    )
    assert run.main() == 1
    result_path = tmp_path / "runs/probe/results.json"
    preserved = result_path.read_bytes()
    result = json.loads(preserved)
    assert [r["passed"] for r in result["cases"]] == [False, True]
    assert [r["trial"] for r in result["cases"]] == [1, 2]
    assert result["by_case"]["FRESH-21"]["passed"] == 1
    assert result["by_case"]["FRESH-21"]["total"] == 2
    assert len(api.calls) == 2
    assert all(request["reasoning_effort"] == "none" for request in api.calls)
    assert len((tmp_path / "runs/probe/progress.jsonl").read_text().splitlines()) == 2
    with pytest.raises(ValueError, match="new output"):
        run.main()
    assert len(api.calls) == 2
    assert result_path.read_bytes() == preserved
