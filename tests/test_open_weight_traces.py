"""Offline controls for the local open-weight trace experiment."""

import json
from datetime import datetime

import pytest
from test_model_interpreter import output

from receptionist.interpret import InterpretationError
from scripts.validate_bootstrap import DEFAULT_CONFIG, load_json


class NativeTransport:
    def __init__(self, *, done_reason="stop"):
        self.requests = []
        self.done_reason = done_reason

    def __call__(self, route, payload):
        self.requests.append((route, payload))
        data = output(intent="faq", faq_topics=["service"])
        data["fields"].update(service_id="full", vehicle_category="large")
        return {
            "model": "qwen3:4b",
            "created_at": "synthetic-time",
            "message": {
                "role": "assistant",
                "thinking": "Synthetic generated trace.",
                "content": json.dumps(data),
            },
            "done": True,
            "done_reason": self.done_reason,
            "prompt_eval_count": 1000,
            "eval_count": 200,
            "total_duration": 1000000000,
        }


def interpret(model):
    return model.interpret(
        "Full detail on a minivan, please.",
        task=None,
        pending="welcome",
        now=datetime.fromisoformat("2027-01-05T08:00:00-06:00"),
    )


def test_native_trace_is_preserved_separately_from_validated_answer():
    from experiments.open_weight_traces_v1.run import LocalTraceInterpreter

    transport = NativeTransport()
    model = LocalTraceInterpreter(load_json(DEFAULT_CONFIG), transport=transport)
    parsed = interpret(model)
    route, request = transport.requests[0]
    assert route == "/api/chat"
    assert request["model"] == "qwen3:4b"
    assert request["messages"][0]["content"] == model.prompt
    assert (
        json.loads(request["messages"][1]["content"])["latest_utterance"]
        == "Full detail on a minivan, please."
    )
    assert request["format"] == model.schema
    assert request["think"] is True
    assert request["options"]["num_predict"] == 2048
    assert parsed.fields == {"service_id": "full", "vehicle_category": "large"}
    record = model.metrics["requests"][0]["ollama"]
    assert record["response"]["message"]["thinking"] == "Synthetic generated trace."
    assert "Synthetic generated trace" not in record["response"]["message"]["content"]
    assert model.metrics["reasoning_tokens"] is None
    assert model.metrics["estimated_usd"] is None


def test_truncated_generation_cannot_authorize_a_valid_looking_final_answer():
    from experiments.open_weight_traces_v1.run import LocalTraceInterpreter

    model = LocalTraceInterpreter(
        load_json(DEFAULT_CONFIG),
        transport=NativeTransport(done_reason="length"),
    )
    with pytest.raises(InterpretationError):
        interpret(model)
    assert model.metrics["failed_requests"] == 1
