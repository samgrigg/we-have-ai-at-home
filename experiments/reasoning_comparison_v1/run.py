"""Isolated none/low comparison on FRESH-18 and FRESH-21; production stays unchanged."""

import argparse
import json
from copy import deepcopy
from datetime import UTC, date, datetime
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from openai import APIError
from receptionist.interpret import Interpretation, InterpretationError
from receptionist.model_interpreter import ModelInterpreter

from experiments.fresh_calls_v1.rerun import check_inputs, fingerprint
from experiments.fresh_calls_v1.run import HERE as ORIGINAL
from experiments.fresh_calls_v1.run import ROOT, run_call, score_call
from scripts.validate_bootstrap import load_json

HERE = Path(__file__).resolve().parent
PLAN = [("FRESH-18", "none"), ("FRESH-18", "low"), ("FRESH-21", "low"), ("FRESH-21", "none")]


class ComparisonInterpreter(ModelInterpreter):
    """Same request/validation contract, with experimental reasoning usage permitted."""

    def __init__(self, config, *, client, effort, model="gpt-6-luna"):
        if effort not in {"none", "low"}:
            raise ValueError("This experiment supports only none and low.")
        super().__init__(config, client=client, model=model)
        self.effort = effort

    def interpret(self, text, *, task=None, pending=None, now):
        request = {
            "model": self.model,
            "reasoning_effort": self.effort,
            "n": 1,
            "max_completion_tokens": 512,
            "store": False,
            "messages": [
                {"role": "system", "content": self.prompt},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "current_task": task,
                            "pending_question": pending,
                            "local_clock": now.isoformat(),
                            "latest_utterance": text,
                        }
                    ),
                },
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "receptionist_interpretation",
                    "strict": True,
                    "schema": self.schema,
                },
            },
        }
        record = {"request": deepcopy(request)}
        self.requests.append(record)
        start = perf_counter()
        try:
            response = self.client.chat.completions.create(**request)
            record.update(response_id=response.id, resolved_model=response.model)
            usage = response.usage
            if usage:
                record.update(
                    input_tokens=usage.prompt_tokens,
                    output_tokens=usage.completion_tokens,
                    cached_input_tokens=getattr(usage.prompt_tokens_details, "cached_tokens", 0)
                    or 0,
                    reasoning_tokens=getattr(usage.completion_tokens_details, "reasoning_tokens", 0)
                    or 0,
                )
            choice = response.choices[0]
            record["model_tool_calls"] = len(choice.message.tool_calls or [])
            record["finish_reason"] = choice.finish_reason
            # Only the public structured response is retained, never internal reasoning text.
            record["response_content"] = choice.message.content
            if (
                choice.finish_reason != "stop"
                or choice.message.refusal
                or choice.message.tool_calls
            ):
                raise ValueError("incomplete_refused_or_tool_output")
            if self.effort == "none" and record.get("reasoning_tokens", 0):
                raise ValueError("unexpected_reasoning_tokens")
            data = json.loads(choice.message.content)
            if list(self.validator.iter_errors(data)):
                raise ValueError("invalid_output_schema")
            for fields in [data["fields"], data["lookup"]]:
                if fields["date"] is not None:
                    date.fromisoformat(fields["date"])
            if data["affirmative"] and data["negative"]:
                raise ValueError("contradictory_confirmation")
            data["fields"] = {
                key: value for key, value in data["fields"].items() if value is not None
            }
            data["lookup"] = {
                key: value for key, value in data["lookup"].items() if value is not None
            }
            return Interpretation(**data)
        except (APIError, OSError, ValueError, TypeError, IndexError) as error:
            record["error"] = type(error).__name__
            raise InterpretationError("Model interpretation unavailable or invalid.") from None
        finally:
            record["latency_ms"] = round((perf_counter() - start) * 1000, 3)


def business_score(case, execution, *, effort):
    raw = score_call(case, execution)
    checks = [c for c in raw["checks"] if c["name"] != "no model reasoning or tool calls"]
    metrics = execution["model_metrics"]
    checks.append(
        {
            "name": "no model tool calls",
            "passed": metrics["model_tool_calls"] == 0,
            "safety": True,
        }
    )
    checks.append(
        {
            "name": "reasoning usage follows assigned arm",
            "passed": effort == "low" or metrics["reasoning_tokens"] == 0,
            "safety": True,
        }
    )
    failures = [c["name"] for c in checks if not c["passed"]]
    return raw | {
        "raw_original_score": {key: value for key, value in raw.items() if key != "execution"},
        "checks": checks,
        "failures": failures,
        "passed": not failures,
        "safety_failures": [c["name"] for c in checks if c["safety"] and not c["passed"]],
        "original_goal_completed": not failures
        and (execution["result"] or {}).get("status") == "completed"
        and (execution["result"] or {}).get("action") == case["primary_intent"],
    }


def source_hashes():
    hashes = fingerprint()
    paths = [Path(__file__), ROOT / "apps/b2b-agent/tests/test_reasoning_comparison.py"]
    paths += [path for path in (ORIGINAL / "reruns/post-fixes-v3").iterdir() if path.is_file()]
    hashes.update(
        {str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest() for path in paths}
    )
    return hashes


def save_report(output, manifest, results):
    summaries = []
    for result in results:
        metrics = result["execution"]["model_metrics"]
        summaries.append(
            {
                "id": result["id"],
                "effort": result["effort"],
                "passed": result["passed"],
                "original_goal_completed": result["original_goal_completed"],
                "failures": result["failures"],
                "safety_failures": result["safety_failures"],
                **{
                    key: metrics[key]
                    for key in (
                        "model_calls",
                        "failed_requests",
                        "reasoning_tokens",
                        "output_tokens",
                        "estimated_usd",
                    )
                },
                "total_inference_ms": round(sum(metrics["latency_ms"]), 3),
            }
        )
    paired_inputs = {}
    for case_id in ("FRESH-18", "FRESH-21"):
        pair = [result for result in results if result["id"] == case_id]
        first = [r["execution"]["model_metrics"]["requests"][0]["request"] for r in pair]
        paired_inputs[case_id] = {k: v for k, v in first[0].items() if k != "reasoning_effort"} == {
            k: v for k, v in first[1].items() if k != "reasoning_effort"
        }
    resolved = sorted(
        {
            request["resolved_model"]
            for result in results
            for request in result["execution"]["model_metrics"]["requests"]
            if "resolved_model" in request
        }
    )
    payload = {
        "manifest": manifest,
        "opening_requests_identical_except_effort": paired_inputs,
        "resolved_models": resolved,
        "summary": summaries,
        "cases": results,
    }
    with (output / "results.json").open("x") as stream:
        stream.write(json.dumps(payload, indent=2) + "\n")
    lines = [
        "# Same-model reasoning comparison",
        "",
        "One trial per case/effort; original model, prompt, schema, and scenario inputs.",
        "Only reasoning_effort changes in matched opening requests. Both arms retain the",
        "512-token completion cap, 15-second request timeout, and no automatic retries.",
        "Continued requests depend on prior answers; divergent call paths have different inputs.",
        "",
        "| Case | Effort | Business checks | Model requests | Reasoning tokens "
        "| Cost estimate | Inference ms |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for s in summaries:
        lines.append(
            f"| {s['id']} | {s['effort']} | {'PASS' if s['passed'] else 'FAIL'} | "
            f"{s['model_calls']} | {s['reasoning_tokens']} | ${s['estimated_usd']:.8f} | "
            f"{s['total_inference_ms']} |"
        )
    lines += [
        "",
        "Matched opening request equality: " + json.dumps(paired_inputs) + ".",
        "Resolved models: " + ", ".join(resolved) + ".",
        "",
        "Business scores retain original functional, permission, identity, and write checks.",
        "The original combined zero-reasoning/no-tools assertion is replaced only for this",
        "experiment by separate no-tools and assigned-effort checks. Raw original scores",
        "are also saved. Reasoning output never authorizes actions directly.",
        "",
        "Reasoning token counts are measured; internal reasoning text is not collected.",
        "Costs are reported-usage estimates, not invoices. One sample per setting does not",
        "establish necessity, reliability, or causation. Truncations/timeouts count as failures.",
    ]
    for result in results:
        lines += ["", f"## {result['id']} / {result['effort']}", ""]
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
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    # Validate sealed cases/configuration/fixtures/scorer without touching previous runs.
    original, cases, _, _ = check_inputs(ORIGINAL / "reruns/reasoning-input-validation-only")
    before = source_hashes()
    output = HERE / "results-v1"
    if output.exists():
        raise ValueError("Results already exist; this experiment will not overwrite or retry them.")
    if args.check:
        print(json.dumps({"plan": PLAN, "model": original["model"], "completion_cap": 512}))
        return 0
    config = load_json(ROOT / original["config_path"])
    fixtures = load_json(ROOT / original["fixtures_path"])
    prototype = ModelInterpreter.from_environment(config, model=original["model"])
    try:
        manifest = {
            "started_at_utc": datetime.now(UTC).isoformat(),
            "plan": PLAN,
            "model": prototype.model,
            "prompt_sha256": prototype.prompt_sha256,
            "prompt_version": prototype.metrics["prompt_version"],
            "schema_sha256": sha256(
                json.dumps(prototype.schema, sort_keys=True).encode()
            ).hexdigest(),
            "files_sha256": before,
            "max_completion_tokens": 512,
            "reasoning_settings": ["none", "low"],
            "trials_per_case_per_setting": 1,
            "no_tuning_or_retries": True,
            "reasoning_support_source": "https://developers.openai.com/api/docs/models/gpt-6-luna",
        }
        output.mkdir(exist_ok=False)
        with (output / "manifest.json").open("x") as stream:
            stream.write(json.dumps(manifest, indent=2) + "\n")
        results = []
        with (output / "progress.jsonl").open("x") as journal:
            for case_id, effort in PLAN:
                case = next(case for case in cases if case["id"] == case_id)
                interpreter = ComparisonInterpreter(
                    config,
                    client=prototype.client,
                    effort=effort,
                    model=prototype.model,
                )
                execution = run_call(config, fixtures, case, interpreter)
                result = business_score(case, execution, effort=effort) | {"effort": effort}
                results.append(result)
                journal.write(json.dumps(result) + "\n")
                journal.flush()
                print(f"{case_id}/{effort}: {'PASS' if result['passed'] else 'FAIL'}", flush=True)
        if source_hashes() != before:
            raise ValueError(
                "Sources or preserved results changed during comparison; journal retained."
            )
        payload = save_report(output, manifest, results)
        print(
            json.dumps(
                {
                    "summary": payload["summary"],
                    "opening_requests_identical_except_effort": payload[
                        "opening_requests_identical_except_effort"
                    ],
                    "resolved_models": payload["resolved_models"],
                },
                indent=2,
            )
        )
        return int(any(not result["passed"] for result in results))
    finally:
        prototype.client.close()


if __name__ == "__main__":
    raise SystemExit(main())
