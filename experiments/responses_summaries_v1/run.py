"""Separate Luna Responses API experiment with provider reasoning summaries."""

import argparse
import json
from copy import deepcopy
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from openai import APIError
from receptionist.model_interpreter import ModelInterpreter

from experiments.fresh_calls_v1.rerun import check_inputs
from experiments.fresh_calls_v1.run import HERE as ORIGINAL
from experiments.fresh_calls_v1.run import ROOT, run_call
from experiments.reasoning_comparison_v1.run import (
    ComparisonInterpreter,
    business_score,
    source_hashes,
)
from scripts.validate_bootstrap import load_json

HERE = Path(__file__).resolve().parent
PREVIOUS = ROOT / "experiments/reasoning_comparison_v1/results-v1"
CASE_IDS = ["FRESH-18", "FRESH-21"]


class ResponsesAdapter:
    """Translate the existing public request/response contract without changing prompt text."""

    def __init__(self, client):
        self.client = client
        self.last_record = None
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **chat_request):
        request = {
            "model": chat_request["model"],
            "input": deepcopy(chat_request["messages"]),
            "reasoning": {"effort": chat_request["reasoning_effort"], "summary": "auto"},
            "max_output_tokens": chat_request["max_completion_tokens"],
            "store": chat_request["store"],
            "text": {
                "format": {
                    "type": "json_schema",
                    **chat_request["response_format"]["json_schema"],
                }
            },
        }
        record = {"request": deepcopy(request), "summaries": []}
        self.last_record = record
        try:
            response = self.client.responses.create(**request)
        except APIError as error:
            # Keep diagnostic codes, never credentials, headers, or arbitrary error bodies.
            record.update(
                api_error=type(error).__name__,
                status_code=getattr(error, "status_code", None),
                error_code=getattr(error, "code", None),
                error_param=getattr(error, "param", None),
            )
            raise
        record.update(
            response_id=response.id, resolved_model=response.model, status=response.status
        )
        details = getattr(response, "incomplete_details", None)
        record["incomplete_reason"] = getattr(details, "reason", None)
        public_text, refusals, unsupported = [], [], []
        for item in response.output:
            if item.type == "reasoning":
                record["summaries"].extend(
                    part.text
                    for part in (getattr(item, "summary", None) or [])
                    if part.type == "summary_text"
                )
            elif item.type == "message":
                for part in item.content:
                    if part.type == "output_text":
                        public_text.append(part.text)
                    elif part.type == "refusal":
                        refusals.append(part.refusal)
                    else:
                        unsupported.append(part.type)
            else:
                unsupported.append(item.type)
        record["unsupported_output_types"] = unsupported
        # No raw reasoning fields or encrypted reasoning payloads are read or saved.
        usage = response.usage
        mapped_usage = None
        if usage:
            mapped_usage = SimpleNamespace(
                prompt_tokens=usage.input_tokens,
                completion_tokens=usage.output_tokens,
                prompt_tokens_details=SimpleNamespace(
                    cached_tokens=getattr(usage.input_tokens_details, "cached_tokens", 0) or 0,
                ),
                completion_tokens_details=SimpleNamespace(
                    reasoning_tokens=getattr(usage.output_tokens_details, "reasoning_tokens", 0)
                    or 0,
                ),
            )
        return SimpleNamespace(
            id=response.id,
            model=response.model,
            usage=mapped_usage,
            choices=[
                SimpleNamespace(
                    finish_reason="stop" if response.status == "completed" else "length",
                    message=SimpleNamespace(
                        content="".join(public_text),
                        refusal="; ".join(refusals) or None,
                        tool_calls=unsupported or None,
                    ),
                )
            ],
        )


class ResponsesSummaryInterpreter(ComparisonInterpreter):
    def __init__(self, config, *, client, model="gpt-6-luna"):
        self.adapter = ResponsesAdapter(client)
        super().__init__(config, client=self.adapter, model=model, effort="low")

    def interpret(self, *args, **kwargs):
        try:
            return super().interpret(*args, **kwargs)
        finally:
            if self.requests:
                self.requests[-1]["responses_api"] = deepcopy(self.adapter.last_record)


def fingerprints():
    hashes = source_hashes()
    paths = [Path(__file__), ROOT / "apps/b2b-agent/tests/test_responses_summaries.py"]
    paths += [
        path
        for path in (ROOT / "experiments/reasoning_comparison_v1").rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    ]
    hashes.update(
        {str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest() for path in paths}
    )
    return hashes


def write_reports(output, manifest, results):
    previous = load_json(PREVIOUS / "results.json")
    summaries, metrics_rows, equality = [], [], {}
    for result in results:
        metrics = result["execution"]["model_metrics"]
        for turn, request in enumerate(metrics["requests"], start=1):
            api = request["responses_api"]
            summaries.append(
                {
                    "case_id": result["id"],
                    "model_turn": turn,
                    "response_id": api.get("response_id"),
                    "status": api.get("status"),
                    "reasoning_tokens": request.get("reasoning_tokens"),
                    "summaries": api["summaries"],
                    "api_error": api.get("api_error"),
                    "error_code": api.get("error_code"),
                }
            )
        original = next(
            case
            for case in previous["cases"]
            if case["id"] == result["id"] and case["effort"] == "low"
        )
        prior = original["execution"]["model_metrics"]["requests"]
        current = metrics["requests"]
        equality[result["id"]] = {
            "same_number_of_turns": len(prior) == len(current),
            "matched_turns": [
                a["request"] == b["request"] for a, b in zip(prior, current, strict=False)
            ],
        }
        metrics_rows.append(
            {
                "id": result["id"],
                "passed": result["passed"],
                "failures": result["failures"],
                "safety_failures": result["safety_failures"],
                "summary_text_count": sum(len(r["responses_api"]["summaries"]) for r in current),
                "model_calls": metrics["model_calls"],
                "failed_requests": metrics["failed_requests"],
                "reasoning_tokens": metrics["reasoning_tokens"],
                "estimated_usd": metrics["estimated_usd"],
                "total_inference_ms": round(sum(metrics["latency_ms"]), 3),
            }
        )
    payload = {
        "manifest": manifest,
        "summary": metrics_rows,
        "logical_requests_equal_to_previous_chat_low": equality,
        "cases": results,
    }
    for filename, value in [("results.json", payload), ("summaries.json", summaries)]:
        with (output / filename).open("x") as stream:
            stream.write(json.dumps(value, indent=2) + "\n")
    lines = [
        "# Luna Responses API summary experiment",
        "",
        "Unchanged v3 prompt, caller scripts, policy, fixtures, and JSON schema.",
        "Responses API with reasoning effort low and summary auto; max output tokens 512.",
        "Endpoint/summary setting changed from the earlier Chat Completions comparison.",
        "Production is unchanged. Empty summaries and unsuccessful calls are retained.",
        "",
        "| Case | Business checks | Model requests | Summary texts | Reasoning tokens "
        "| Cost estimate |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for row in metrics_rows:
        lines.append(
            f"| {row['id']} | {'PASS' if row['passed'] else 'FAIL'} | {row['model_calls']} | "
            f"{row['summary_text_count']} | {row['reasoning_tokens']} | "
            f"${row['estimated_usd']:.8f} |"
        )
    lines += [
        "",
        "Logical request equality to previous Chat low arm: `" + json.dumps(equality) + "`.",
        "Business checks use the prior experiment's reasoning-permitted scorer; raw original",
        "zero-reasoning scores are retained. Identity, consent, and write checks stay unchanged.",
        "Costs are usage estimates, not invoices. Single trials do not establish reliability.",
    ]
    for result in results:
        lines += ["", f"## {result['id']}", ""]
        for event in result["execution"]["trace"]:
            if event["event"] == "caller":
                lines.append("- **Caller:** " + event["text"])
            elif event["event"] == "reply":
                lines.append(f"- **Receptionist [{event['kind']}]:** {event['text']}")
            elif event["event"] == "interpretation":
                lines.append("- **Structured interpretation:** `" + json.dumps(event) + "`")
        lines += ["", "Failures: " + ("; ".join(result["failures"]) or "None"), ""]
    with (output / "results.md").open("x") as stream:
        stream.write("\n".join(lines) + "\n")
    summary_lines = [
        "# API-provided reasoning summaries",
        "",
        "These are provider-returned summaries, not raw internal reasoning or application facts.",
        "They are diagnostic output and never used to authorize actions.",
    ]
    for entry in summaries:
        summary_lines += ["", f"## {entry['case_id']} / model turn {entry['model_turn']}", ""]
        summary_lines += entry["summaries"] or ["No summary text returned for this request."]
    with (output / "summaries.md").open("x") as stream:
        stream.write("\n\n".join(summary_lines) + "\n")
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--run", action="store_true")
    args = parser.parse_args()
    original, cases, _, _ = check_inputs(ORIGINAL / "reruns/responses-input-validation-only")
    before = fingerprints()
    output = HERE / "results-v1"
    if output.exists():
        raise ValueError("Results already exist; preserve this attempt.")
    if args.check:
        print(json.dumps({"cases": CASE_IDS, "model": original["model"], "summary": "auto"}))
        return 0
    config = load_json(ROOT / original["config_path"])
    fixtures = load_json(ROOT / original["fixtures_path"])
    prototype = ModelInterpreter.from_environment(config, model=original["model"])
    try:
        previous = load_json(PREVIOUS / "manifest.json")
        schema_hash = sha256(json.dumps(prototype.schema, sort_keys=True).encode()).hexdigest()
        if (
            prototype.prompt_sha256 != previous["prompt_sha256"]
            or schema_hash != previous["schema_sha256"]
        ):
            raise ValueError("Prompt/schema differs from prior comparison.")
        manifest = {
            "started_at_utc": datetime.now(UTC).isoformat(),
            "model": prototype.model,
            "endpoint": "responses",
            "reasoning": {"effort": "low", "summary": "auto"},
            "max_output_tokens": 512,
            "store": False,
            "case_ids": CASE_IDS,
            "prompt_sha256": prototype.prompt_sha256,
            "schema_sha256": schema_hash,
            "files_sha256": before,
            "no_tuning_or_retries": True,
            "summary_support_reference": "https://developers.openai.com/api/docs/guides/reasoning",
        }
        output.mkdir(exist_ok=False)
        with (output / "manifest.json").open("x") as stream:
            stream.write(json.dumps(manifest, indent=2) + "\n")
        results = []
        with (output / "progress.jsonl").open("x") as journal:
            for case_id in CASE_IDS:
                case = next(case for case in cases if case["id"] == case_id)
                model = ResponsesSummaryInterpreter(
                    config, client=prototype.client, model=prototype.model
                )
                result = business_score(case, run_call(config, fixtures, case, model), effort="low")
                results.append(result)
                journal.write(json.dumps(result) + "\n")
                journal.flush()
                print(f"{case_id}: {'PASS' if result['passed'] else 'FAIL'}", flush=True)
        if fingerprints() != before:
            raise ValueError("Sources/previous results changed; journal retained.")
        payload = write_reports(output, manifest, results)
        print(json.dumps({"summary": payload["summary"]}, indent=2))
        return int(any(not result["passed"] for result in results))
    finally:
        prototype.client.close()


if __name__ == "__main__":
    raise SystemExit(main())
