"""Offline checks of the Responses adapter and public summary capture."""

import json
from datetime import datetime
from types import SimpleNamespace

import pytest
from test_model_interpreter import ControlledAPI, output

from experiments.reasoning_comparison_v1.run import ComparisonInterpreter
from receptionist.interpret import InterpretationError
from scripts.validate_bootstrap import DEFAULT_CONFIG, load_json


class ResponsesClient:
    def __init__(self, *, summaries=None, status="completed", output_type="message"):
        self.requests = []
        self.responses = SimpleNamespace(create=self.create)
        self.summaries = ["Synthetic provider summary."] if summaries is None else summaries
        self.status = status
        self.output_type = output_type

    def create(self, **request):
        self.requests.append(request)
        payload = output(intent="faq", faq_topics=["service"])
        payload["fields"].update(service_id="full", vehicle_category="large")
        return SimpleNamespace(
            id="synthetic-responses-id",
            model="gpt-6-luna",
            status=self.status,
            incomplete_details=SimpleNamespace(reason="max_output_tokens")
            if self.status == "incomplete"
            else None,
            output=[
                SimpleNamespace(
                    type="reasoning",
                    summary=[SimpleNamespace(type="summary_text", text=s) for s in self.summaries],
                ),
                SimpleNamespace(
                    type=self.output_type,
                    content=[SimpleNamespace(type="output_text", text=json.dumps(payload))],
                ),
            ],
            usage=SimpleNamespace(
                input_tokens=1000,
                output_tokens=200,
                input_tokens_details=SimpleNamespace(cached_tokens=100),
                output_tokens_details=SimpleNamespace(reasoning_tokens=64),
            ),
        )


def interpret(interpreter):
    return interpreter.interpret(
        "How much for a full detail on a minivan?",
        task=None,
        pending="welcome",
        now=datetime.fromisoformat("2027-01-05T08:00:00-06:00"),
    )


def test_responses_request_preserves_prompt_input_schema_and_collects_summary():
    from experiments.responses_summaries_v1.run import ResponsesSummaryInterpreter

    config = load_json(DEFAULT_CONFIG)
    client = ResponsesClient()
    model = ResponsesSummaryInterpreter(config, client=client)
    parsed = interpret(model)
    chat_client = ControlledAPI()
    interpret(ComparisonInterpreter(config, client=chat_client, effort="low"))
    chat_request = chat_client.calls[0]
    request = client.requests[0]
    assert request["input"] == chat_request["messages"]
    assert request["model"] == chat_request["model"]
    assert request["reasoning"] == {"effort": "low", "summary": "auto"}
    assert request["max_output_tokens"] == chat_request["max_completion_tokens"] == 512
    assert request["text"]["format"] == {
        "type": "json_schema",
        **chat_request["response_format"]["json_schema"],
    }
    assert request["store"] is False
    assert "tools" not in request and "previous_response_id" not in request
    assert parsed.fields == {"service_id": "full", "vehicle_category": "large"}
    metrics = model.metrics
    assert metrics["reasoning_tokens"] == 64
    assert metrics["requests"][0]["responses_api"]["summaries"] == ["Synthetic provider summary."]
    assert metrics["requests"][0]["responses_api"]["status"] == "completed"


def test_empty_summary_does_not_hide_a_valid_structured_answer():
    from experiments.responses_summaries_v1.run import ResponsesSummaryInterpreter

    model = ResponsesSummaryInterpreter(
        load_json(DEFAULT_CONFIG), client=ResponsesClient(summaries=[])
    )
    assert interpret(model).fields["service_id"] == "full"
    assert model.metrics["requests"][0]["responses_api"]["summaries"] == []
    assert model.metrics["failed_requests"] == 0


@pytest.mark.parametrize(
    "options",
    [{"status": "incomplete"}, {"output_type": "function_call"}],
)
def test_incomplete_or_tool_output_cannot_be_accepted_as_interpretation(options):
    from experiments.responses_summaries_v1.run import ResponsesSummaryInterpreter

    model = ResponsesSummaryInterpreter(
        load_json(DEFAULT_CONFIG), client=ResponsesClient(**options)
    )
    with pytest.raises(InterpretationError):
        interpret(model)
    assert model.metrics["failed_requests"] == 1
