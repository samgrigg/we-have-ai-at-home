"""Run the preserved calls on signed-in Ollama cloud, saving native reasoning separately."""

import argparse
import json
import urllib.error
from copy import deepcopy
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from experiments.fresh_calls_v1.rerun import check_inputs
from experiments.fresh_calls_v1.run import HERE as ORIGINAL
from experiments.fresh_calls_v1.run import ROOT, run_call
from experiments.open_weight_traces_v1.run import native_request, preserved_hashes
from experiments.reasoning_comparison_v1.run import ComparisonInterpreter, business_score
from scripts.validate_bootstrap import load_json

HERE = Path(__file__).resolve().parent
MODEL = "gpt-oss:120b-cloud"
CASE_IDS = ["FRESH-18", "FRESH-21"]


class CloudAdapter:
    def __init__(self, transport):
        self.transport = transport
        self.last_record = None
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **logical):
        request = {
            "model": MODEL,
            "messages": deepcopy(logical["messages"]),
            "format": logical["response_format"]["json_schema"]["schema"],
            "think": "low",
            "stream": False,
            "options": {"num_predict": 4096},
        }
        record = {"request": deepcopy(request)}
        self.last_record = record
        try:
            response = self.transport("/api/chat", request)
        except urllib.error.HTTPError as error:
            record["http_status"] = error.code
            # Do not retain account credentials, sign-in URLs, headers, or arbitrary bodies.
            body = error.read().decode(errors="replace").lower()
            record["format_incompatibility_reported"] = "format" in body or "schema" in body
            raise
        record["response"] = deepcopy(response)
        message = response.get("message", {})
        usage = None
        if "prompt_eval_count" in response and "eval_count" in response:
            usage = SimpleNamespace(
                prompt_tokens=response["prompt_eval_count"],
                completion_tokens=response["eval_count"],
                prompt_tokens_details=SimpleNamespace(
                    cached_tokens=response.get("prompt_eval_cached_count", 0)
                ),
                completion_tokens_details=SimpleNamespace(reasoning_tokens=0),
            )
        return SimpleNamespace(
            id="ollama-cloud-" + response.get("created_at", "unknown"),
            model=response.get("model", MODEL),
            usage=usage,
            choices=[
                SimpleNamespace(
                    finish_reason="stop"
                    if response.get("done") and response.get("done_reason") == "stop"
                    else "length",
                    message=SimpleNamespace(
                        content=message.get("content", ""),
                        refusal=None,
                        tool_calls=message.get("tool_calls"),
                    ),
                )
            ],
        )


class CloudTraceInterpreter(ComparisonInterpreter):
    def __init__(self, config, *, transport=native_request):
        self.adapter = CloudAdapter(transport)
        super().__init__(config, client=self.adapter, model=MODEL, effort="low")

    @property
    def metrics(self):
        return super().metrics | {
            "reasoning_tokens": None,
            "reasoning_token_count_available": False,
            "effective_generation_limit": 4096,
            "runtime": "ollama-cloud",
        }

    def interpret(self, *args, **kwargs):
        try:
            return super().interpret(*args, **kwargs)
        finally:
            if self.requests:
                self.requests[-1]["ollama_cloud"] = deepcopy(self.adapter.last_record)


def hashes():
    result = preserved_hashes()
    paths = [Path(__file__), ROOT / "apps/b2b-agent/tests/test_ollama_cloud_traces.py"]
    paths += [
        path
        for path in (ROOT / "experiments/open_weight_traces_v1").rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    ]
    result.update(
        {str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest() for path in paths}
    )
    return result


def write_reports(output, manifest, results):
    previous = load_json(ROOT / "experiments/responses_summaries_v1/results-v1/results.json")
    traces, rows = [], []
    for result in results:
        requests = result["execution"]["model_metrics"]["requests"]
        prior = next(case for case in previous["cases"] if case["id"] == result["id"])
        old = prior["execution"]["model_metrics"]["requests"][0]["responses_api"]["request"]
        first = requests[0]["ollama_cloud"]["request"]
        for turn, request in enumerate(requests, 1):
            captured = request["ollama_cloud"]
            response = captured.get("response", {})
            message = response.get("message", {})
            traces.append(
                {
                    "case_id": result["id"],
                    "model_turn": turn,
                    "thinking": message.get("thinking", ""),
                    "final_content": message.get("content", ""),
                    "done_reason": response.get("done_reason"),
                    "http_status": captured.get("http_status"),
                }
            )
        rows.append(
            {
                "id": result["id"],
                "passed": result["passed"],
                "failures": result["failures"],
                "safety_failures": result["safety_failures"],
                "model_calls": len(requests),
                "trace_text_count": sum(
                    bool(t["thinking"]) for t in traces if t["case_id"] == result["id"]
                ),
                "opening_messages_unchanged": first["messages"] == old["input"],
                "schema_unchanged": first["format"] == old["text"]["format"]["schema"],
                "total_inference_ms": round(sum(r["latency_ms"] for r in requests), 3),
            }
        )
    payload = {"manifest": manifest, "summary": rows, "cases": results}
    for filename, value in [("results.json", payload), ("traces.json", traces)]:
        with (output / filename).open("x") as stream:
            stream.write(json.dumps(value, indent=2) + "\n")
    lines = [
        "# GPT-OSS 120B through signed-in Ollama cloud",
        "",
        "Original system/user strings, call scripts, fixtures, policy, and schema retained.",
        "Native thinking is saved separately from final output. No summary is requested.",
        "Low reasoning; 4096-token generation allowance; 180-second HTTP timeout; no retries.",
        "Requested schema support is verified through actual output and local validation.",
        "Cloud routing and budget differ from earlier Luna runs. This is not a causal benchmark.",
        "",
        "| Case | Business checks | Requests | Nonempty traces | Inference ms |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for row in rows:
        lines.append(
            f"| {row['id']} | {'PASS' if row['passed'] else 'FAIL'} | {row['model_calls']} | "
            f"{row['trace_text_count']} | {row['total_inference_ms']} |"
        )
    lines += [
        "",
        "The prior reasoning-permitted business scorer retains functional, identity,",
        "confirmation, correct-target, unrelated-appointment, and no-tool checks. Raw original",
        "zero-reasoning scores are retained. Separate thinking token counts/costs are unknown.",
    ]
    for result in results:
        lines += ["", f"## {result['id']}", ""]
        for event in result["execution"]["trace"]:
            if event["event"] == "caller":
                lines.append("- **Caller:** " + event["text"])
            elif event["event"] == "reply":
                lines.append(f"- **Receptionist [{event['kind']}]:** {event['text']}")
        lines += ["", "Failures: " + ("; ".join(result["failures"]) or "None"), ""]
    with (output / "results.md").open("x") as stream:
        stream.write("\n".join(lines) + "\n")
    lines = [
        "# Generated reasoning and final output",
        "",
        "Copied from native thinking/content fields.",
    ]
    for trace in traces:
        lines += [
            "",
            f"## {trace['case_id']} / model turn {trace['model_turn']}",
            "",
            "### Generated reasoning",
            "",
            trace["thinking"] or "No reasoning text returned.",
            "",
            "### Final output",
            "",
            "```json",
            trace["final_content"],
            "```",
            "",
        ]
    with (output / "traces.md").open("x") as stream:
        stream.write("\n".join(lines) + "\n")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--run", action="store_true")
    args = parser.parse_args()
    original, cases, _, _ = check_inputs(ORIGINAL / "reruns/ollama-cloud-input-validation-only")
    output = HERE / "results-v1"
    if output.exists():
        raise ValueError("Results already exist; preserve this attempt.")
    before = hashes()
    if args.check:
        print(json.dumps({"model": MODEL, "cases": CASE_IDS, "think": "low"}))
        return 0
    config = load_json(ROOT / original["config_path"])
    fixtures = load_json(ROOT / original["fixtures_path"])
    prototype = CloudTraceInterpreter(config)
    previous = load_json(ROOT / "experiments/responses_summaries_v1/results-v1/manifest.json")
    schema_hash = sha256(json.dumps(prototype.schema, sort_keys=True).encode()).hexdigest()
    if (
        prototype.prompt_sha256 != previous["prompt_sha256"]
        or schema_hash != previous["schema_sha256"]
    ):
        raise ValueError("Prompt/schema changed from prior experiment.")
    details = native_request("/api/show", {"model": MODEL})
    manifest = {
        "started_at_utc": datetime.now(UTC).isoformat(),
        "model": MODEL,
        "route": "signed-in local Ollama proxy to cloud",
        "model_details": details,
        "ollama_version": native_request("/api/version"),
        "case_ids": CASE_IDS,
        "prompt_sha256": prototype.prompt_sha256,
        "schema_sha256": schema_hash,
        "think": "low",
        "num_predict": 4096,
        "http_timeout_seconds": 180,
        "files_sha256": before,
        "no_tuning_or_retries": True,
    }
    output.mkdir(exist_ok=False)
    with (output / "manifest.json").open("x") as stream:
        stream.write(json.dumps(manifest, indent=2) + "\n")
    results = []
    with (output / "progress.jsonl").open("x") as journal:
        for case_id in CASE_IDS:
            case = next(case for case in cases if case["id"] == case_id)
            model = CloudTraceInterpreter(config)
            result = business_score(case, run_call(config, fixtures, case, model), effort="low")
            results.append(result)
            journal.write(json.dumps(result) + "\n")
            journal.flush()
            print(f"{case_id}: {'PASS' if result['passed'] else 'FAIL'}", flush=True)
    if hashes() != before:
        raise ValueError("Previous artifacts or source changed; journal retained.")
    print(json.dumps({"summary": write_reports(output, manifest, results)}, indent=2))
    return int(any(not result["passed"] for result in results))


if __name__ == "__main__":
    raise SystemExit(main())
