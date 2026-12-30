"""Offline request and capture controls for the signed-in Ollama cloud route."""

import json
from datetime import datetime

from test_model_interpreter import output

from scripts.validate_bootstrap import DEFAULT_CONFIG, load_json


def test_cloud_request_preserves_prompt_schema_and_separates_generated_trace():
    from experiments.ollama_cloud_traces_v1.run import CloudTraceInterpreter

    calls = []

    def transport(route, payload):
        calls.append((route, payload))
        data = output(intent="faq", faq_topics=["service"])
        data["fields"].update(service_id="full", vehicle_category="large")
        return {
            "model": "gpt-oss:120b-cloud",
            "created_at": "synthetic-time",
            "done": True,
            "done_reason": "stop",
            "message": {
                "role": "assistant",
                "thinking": "Synthetic generated reasoning.",
                "content": json.dumps(data),
            },
            "prompt_eval_count": 1000,
            "eval_count": 200,
        }

    model = CloudTraceInterpreter(load_json(DEFAULT_CONFIG), transport=transport)
    parsed = model.interpret(
        "Full detail on a minivan, please.",
        task=None,
        pending="welcome",
        now=datetime.fromisoformat("2027-01-05T08:00:00-06:00"),
    )
    route, request = calls[0]
    assert route == "/api/chat"
    assert request["model"] == "gpt-oss:120b-cloud"
    assert request["think"] == "low"
    assert request["messages"][0]["content"] == model.prompt
    assert request["format"] == model.schema
    assert request["options"]["num_predict"] == 4096
    assert parsed.fields == {"service_id": "full", "vehicle_category": "large"}
    captured = model.metrics["requests"][0]["ollama_cloud"]
    assert captured["response"]["message"]["thinking"] == "Synthetic generated reasoning."
    assert model.metrics["reasoning_tokens"] is None
    assert model.metrics["estimated_usd"] is None
