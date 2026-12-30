"""Offline tests of the real interpreter boundary using controlled API responses."""

import json
from copy import deepcopy
from datetime import datetime
from types import SimpleNamespace

import pytest
from receptionist.bootstrap import DEFAULT_CONFIG, PACKAGE_DIR, load_json


def output(**updates):
    result = {
        "intent": None,
        "fields": dict.fromkeys(
            [
                "name",
                "callback_phone",
                "service_id",
                "vehicle_category",
                "condition",
                "date",
                "time",
            ]
        ),
        "lookup": dict.fromkeys(["date", "service_id", "id"]),
        "affirmative": False,
        "negative": False,
        "handoff": None,
        "message": None,
        "faq_topics": [],
    }
    result.update(updates)
    return result


class ControlledAPI:
    def __init__(self, payload=None, *, refusal=None, finish="stop", error=None):
        self.payload = output() if payload is None else payload
        self.calls = []
        self.error = error
        self.refusal, self.finish = refusal, finish
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **request):
        self.calls.append(request)
        if self.error:
            raise self.error
        content = self.payload if isinstance(self.payload, str) else json.dumps(self.payload)
        return SimpleNamespace(
            id="synthetic-response",
            model="gpt-6-luna",
            choices=[
                SimpleNamespace(
                    finish_reason=self.finish,
                    message=SimpleNamespace(
                        content=content,
                        refusal=self.refusal,
                        tool_calls=None,
                    ),
                )
            ],
            usage=SimpleNamespace(
                prompt_tokens=1000,
                completion_tokens=100,
                prompt_tokens_details=SimpleNamespace(cached_tokens=200),
                completion_tokens_details=SimpleNamespace(reasoning_tokens=0),
            ),
        )

    def close(self):
        pass


def interpret(api, *, pending="welcome", task=None):
    from receptionist.model_interpreter import ModelInterpreter

    model = ModelInterpreter(load_json(DEFAULT_CONFIG), client=api)
    parsed = model.interpret(
        "Synthetic utterance",
        pending=pending,
        task=task,
        now=datetime.fromisoformat("2027-01-05T08:00:00-06:00"),
    )
    return model, parsed


def test_model_is_one_request_without_tools_reasoning_or_recursive_history():
    api = ControlledAPI()
    model, parsed = interpret(api)
    assert parsed.fields == {}
    assert len(api.calls) == 1
    request = api.calls[0]
    assert request["reasoning_effort"] == "none"
    assert request["n"] == 1
    assert request["max_completion_tokens"] == 512
    assert request["store"] is False
    assert "tools" not in request
    assert request["response_format"]["json_schema"]["strict"] is True
    assert len(request["messages"]) == 2
    assert "expected" not in request["messages"][1]["content"]
    assert model.metrics["model_calls"] == 1
    assert model.metrics["reasoning_tokens"] == 0


def test_nullable_fields_do_not_erase_previously_collected_state():
    api = ControlledAPI(output(affirmative=True))
    _, parsed = interpret(api, pending="confirm_booking", task="book")
    assert parsed.affirmative is True
    assert parsed.fields == {}
    assert parsed.lookup == {}


def test_model_business_faq_topics_reach_configuration_backed_answer():
    from receptionist.calendar import FakeCalendar
    from receptionist.engine import Receptionist
    from receptionist.messages import MemoryMessages
    from receptionist.model_interpreter import ModelInterpreter

    config = load_json(DEFAULT_CONFIG)
    fixtures = load_json(PACKAGE_DIR / "fixtures.json")
    api = ControlledAPI(output(intent="faq", faq_topics=["hours", "location"]))
    calendar = FakeCalendar(fixtures)
    call = Receptionist(
        config,
        calendar,
        MemoryMessages(),
        datetime.fromisoformat(fixtures["clock"]["now"]),
        interpreter=ModelInterpreter(config, client=api),
    )
    call.receive(
        "Are you open Saturdays, what are your normal hours, and where do I drop the car off?"
    )
    assert call.result is not None
    assert call.result["action"] == "faq"
    assert "Saturday" in call.reply.text
    assert config["business"]["address"] in call.reply.text
    assert calendar.effects == []


@pytest.mark.parametrize(
    "mutate",
    [
        lambda data: data.update(verified_id="C001"),
        lambda data: data["fields"].update(price_cents=1),
        lambda data: data["fields"].update(service_id="invented"),
        lambda data: data["fields"].update(vehicle_category="RV"),
        lambda data: data["fields"].update(date="2027-02-30"),
        lambda data: data["fields"].update(time="25:00"),
        lambda data: data["fields"].update(callback_phone="not-a-phone"),
        lambda data: data.update(affirmative=True, negative=True),
        lambda data: data.update(faq_topics=["invented"]),
    ],
)
def test_invalid_model_output_is_rejected_without_repair_or_rule_fallback(mutate):
    from receptionist.interpret import InterpretationError
    from receptionist.model_interpreter import ModelInterpreter

    data = output()
    mutate(data)
    api = ControlledAPI(data)
    model = ModelInterpreter(load_json(DEFAULT_CONFIG), client=api)
    with pytest.raises(InterpretationError):
        model.interpret("yes", task="book", pending="confirm_booking", now=datetime.now())
    assert len(api.calls) == 1
    assert model.metrics["failed_requests"] == 1


@pytest.mark.parametrize(
    "api",
    [
        ControlledAPI("not JSON"),
        ControlledAPI(refusal="refused"),
        ControlledAPI(finish="length"),
        ControlledAPI(error=OSError("private transport details")),
    ],
)
def test_api_refusal_truncation_and_outage_do_not_trigger_a_second_call(api):
    from receptionist.interpret import InterpretationError

    with pytest.raises(InterpretationError) as error:
        interpret(api)
    assert "private transport details" not in str(error.value)
    assert len(api.calls) == 1


def test_token_usage_and_cost_are_measured_instead_of_hardcoded_zero():
    model, _ = interpret(ControlledAPI())
    assert model.metrics["input_tokens"] == 1000
    assert model.metrics["cached_input_tokens"] == 200
    assert model.metrics["output_tokens"] == 100
    assert model.metrics["estimated_usd"] == pytest.approx(0.000132)


def test_invalid_interpretation_cannot_commit_a_pending_booking():
    from receptionist.calendar import FakeCalendar
    from receptionist.engine import Receptionist
    from receptionist.messages import MemoryMessages
    from receptionist.model_interpreter import ModelInterpreter

    fixtures = load_json(PACKAGE_DIR / "fixtures.json")
    config = load_json(DEFAULT_CONFIG)
    calendar = FakeCalendar(fixtures)
    call = Receptionist(
        config, calendar, MemoryMessages(), datetime.fromisoformat(fixtures["clock"]["now"])
    )
    call.receive(
        "I'm Casey Park, 202-555-0105. Exterior for my sedan, routine dirt, January 8 at 1 p.m."
    )
    assert call.reply.kind == "confirm_booking"
    bad = output(affirmative=True)
    bad["fields"]["date"] = "2027-02-30"
    call.interpreter = ModelInterpreter(config, client=ControlledAPI(bad))
    call.receive("Yes.")
    assert calendar.effects == []
    assert call.reply.kind == "callback"


def test_real_sdk_client_has_no_automatic_retries(monkeypatch):
    from receptionist.model_interpreter import ModelInterpreter

    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key")
    model = ModelInterpreter.from_environment(load_json(DEFAULT_CONFIG))
    assert model.client.max_retries == 0
    model.client.close()


def test_model_injection_uses_the_unchanged_scenario_driver_and_records_usage():
    from receptionist.model_interpreter import ModelInterpreter
    from receptionist.simulation import run_case

    case = deepcopy(load_json(PACKAGE_DIR / "calls.json")["cases"][2])
    data = output(intent="faq")
    data["fields"].update(service_id="interior", vehicle_category="large")
    model = ModelInterpreter(load_json(DEFAULT_CONFIG), client=ControlledAPI(data))
    execution = run_case(
        load_json(DEFAULT_CONFIG), load_json(PACKAGE_DIR / "fixtures.json"), case, interpreter=model
    )
    assert execution["model_calls"] == 1
    assert execution["result"]["status"] == "completed"
    assert execution["reply"]["facts"]["price_cents"] == 15000
    assert execution["model_metrics"]["input_tokens"] == 1000


def test_reports_and_comparison_use_measured_model_usage(tmp_path, monkeypatch):
    from receptionist.__main__ import main
    from receptionist.model_interpreter import ModelInterpreter

    data = output(intent="faq")
    data["fields"].update(service_id="interior", vehicle_category="large")
    api = ControlledAPI(data)
    monkeypatch.setattr(
        ModelInterpreter,
        "from_environment",
        classmethod(lambda cls, config, model=None: cls(config, client=api)),
    )
    calls = load_json(PACKAGE_DIR / "calls.json")
    calls["cases"] = [deepcopy(calls["cases"][2])]
    source = tmp_path / "calls.json"
    source.write_text(json.dumps(calls))
    assert (
        main(
            [
                "--suite",
                "--compare",
                "--calls",
                str(source),
                "--report",
                str(tmp_path / "comparison"),
            ]
        )
        == 0
    )
    report = json.loads((tmp_path / "comparison.json").read_text())
    assert report["rules"]["passed"] == 1
    assert report["model"]["passed"] == 1
    assert report["model"]["model_calls"] == 1
    assert report["model"]["input_tokens"] == 1000
    assert report["model"]["estimated_usd"] == pytest.approx(0.000132)
    assert len(report["provenance"]["calls_sha256"]) == 64
