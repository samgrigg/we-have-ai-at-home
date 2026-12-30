"""Capture native local Qwen thinking text separately from the receptionist's JSON output."""

import argparse
import json
import urllib.request
from copy import deepcopy
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from experiments.fresh_calls_v1.rerun import check_inputs
from experiments.fresh_calls_v1.run import HERE as ORIGINAL
from experiments.fresh_calls_v1.run import ROOT, run_call
from experiments.reasoning_comparison_v1.run import ComparisonInterpreter, business_score
from experiments.responses_summaries_v1.run import fingerprints
from scripts.validate_bootstrap import load_json

HERE = Path(__file__).resolve().parent
MODEL = "qwen3:4b"
BASE_URL = "http://127.0.0.1:11434"
CASE_IDS = ["FRESH-18", "FRESH-21"]


def native_request(route, payload=None):
    request = urllib.request.Request(
        BASE_URL + route,
        data=None if payload is None else json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.load(response)


class LocalAdapter:
    def __init__(self, transport):
        self.transport = transport
        self.last_record = None
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **logical):
        request = {
            "model": MODEL,
            "messages": deepcopy(logical["messages"]),
            "format": logical["response_format"]["json_schema"]["schema"],
            "think": True,
            "stream": False,
            "keep_alive": "2m",
            "options": {"num_predict": 2048, "num_ctx": 8192},
        }
        record = {"request": deepcopy(request), "separate_reasoning_token_count_available": False}
        self.last_record = record
        response = self.transport("/api/chat", request)
        record["response"] = deepcopy(response)
        message = response.get("message", {})
        return SimpleNamespace(
            id="local-" + response.get("created_at", "unknown"),
            model=response.get("model", MODEL),
            usage=SimpleNamespace(
                prompt_tokens=response.get("prompt_eval_count", 0),
                completion_tokens=response.get("eval_count", 0),
                prompt_tokens_details=SimpleNamespace(
                    cached_tokens=response.get("prompt_eval_cached_count", 0),
                ),
                completion_tokens_details=SimpleNamespace(reasoning_tokens=0),
            ),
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


class LocalTraceInterpreter(ComparisonInterpreter):
    def __init__(self, config, *, transport=native_request):
        self.adapter = LocalAdapter(transport)
        super().__init__(config, client=self.adapter, effort="low", model=MODEL)

    @property
    def metrics(self):
        return super().metrics | {
            "reasoning_tokens": None,
            "reasoning_token_count_available": False,
            "effective_generation_limit": 2048,
            "local_runtime": "ollama",
        }

    def interpret(self, *args, **kwargs):
        try:
            return super().interpret(*args, **kwargs)
        finally:
            if self.requests:
                self.requests[-1]["ollama"] = deepcopy(self.adapter.last_record)


def preserved_hashes():
    hashes = fingerprints()
    paths = [Path(__file__), ROOT / "apps/b2b-agent/tests/test_open_weight_traces.py"]
    paths += [
        path
        for path in (ROOT / "experiments/responses_summaries_v1").rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    ]
    hashes.update(
        {str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest() for path in paths}
    )
    return hashes


def write_reports(output, manifest, results):
    traces, rows = [], []
    previous = load_json(ROOT / "experiments/responses_summaries_v1/results-v1/results.json")
    for result in results:
        metrics = result["execution"]["model_metrics"]
        for turn, request in enumerate(metrics["requests"], start=1):
            native = request["ollama"].get("response", {})
            message = native.get("message", {})
            traces.append(
                {
                    "case_id": result["id"],
                    "model_turn": turn,
                    "thinking": message.get("thinking", ""),
                    "final_content": message.get("content", ""),
                    "done_reason": native.get("done_reason"),
                    "native_generated_tokens_including_thinking": native.get("eval_count"),
                }
            )
        prior = next(case for case in previous["cases"] if case["id"] == result["id"])
        old_request = prior["execution"]["model_metrics"]["requests"][0]["responses_api"]["request"]
        new_request = metrics["requests"][0]["ollama"]["request"]
        rows.append(
            {
                "id": result["id"],
                "passed": result["passed"],
                "failures": result["failures"],
                "safety_failures": result["safety_failures"],
                "model_calls": metrics["model_calls"],
                "trace_text_count": sum(
                    bool(r["thinking"]) for r in traces if r["case_id"] == result["id"]
                ),
                "generated_tokens_including_thinking": metrics["output_tokens"],
                "total_inference_ms": round(sum(metrics["latency_ms"]), 3),
                "opening_messages_unchanged": new_request["messages"] == old_request["input"],
                "schema_unchanged": new_request["format"]
                == old_request["text"]["format"]["schema"],
            }
        )
    payload = {"manifest": manifest, "summary": rows, "cases": results}
    for filename, value in [("results.json", payload), ("traces.json", traces)]:
        with (output / filename).open("x") as stream:
            stream.write(json.dumps(value, indent=2) + "\n")
    lines = [
        "# Local open-weight trace comparison",
        "",
        "Model qwen3:4b, Ollama native think=true; raw generated thinking and final text captured.",
        "Original system/user strings, scenario scripts, and schema remain unchanged.",
        "Model, tokenizer, runtime/template, context window, and budget differ from Luna.",
        "Generation cap: 2048 tokens including thinking; context: 8192; timeout: 180 seconds.",
        "No retries, output repair, tools, or production changes. Dollar cost is not estimated.",
        "Separate thinking token counts are unavailable; counts include thinking and final text.",
        "",
        "| Case | Business checks | Requests | Nonempty traces | Generated tokens | Inference ms |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        lines.append(
            f"| {row['id']} | {'PASS' if row['passed'] else 'FAIL'} | {row['model_calls']} | "
            f"{row['trace_text_count']} | {row['generated_tokens_including_thinking']} | "
            f"{row['total_inference_ms']} |"
        )
    lines += [
        "",
        "The prior experiment's business scorer retains functional, identity, consent,",
        "and write checks. Its original raw zero-reasoning contract score is preserved separately.",
        "Thinking text is not a complete neural computation record or proof of causality.",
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
        "# Native generated thinking versus final output",
        "",
        "Thinking is copied from Ollama message.thinking, not a separate summarization call.",
        "Only final message.content is parsed and validated by the receptionist.",
    ]
    for entry in traces:
        lines += [
            "",
            f"## {entry['case_id']} / model turn {entry['model_turn']}",
            "",
            "### Generated thinking",
            "",
            entry["thinking"] or "No thinking text returned.",
            "",
            "### Final structured output",
            "",
            "```json",
            entry["final_content"],
            "```",
            "",
        ]
    with (output / "traces.md").open("x") as stream:
        stream.write("\n".join(lines) + "\n")
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--run", action="store_true")
    args = parser.parse_args()
    original, cases, _, _ = check_inputs(ORIGINAL / "reruns/open-weight-input-validation-only")
    before = preserved_hashes()
    output = HERE / "results-v1"
    if output.exists():
        raise ValueError("Results already exist; preserve this attempt.")
    if args.check:
        print(json.dumps({"cases": CASE_IDS, "model": MODEL, "think": True, "num_predict": 2048}))
        return 0
    version = native_request("/api/version")
    details = native_request("/api/show", {"model": MODEL})
    tags = native_request("/api/tags")
    model_tag = next(tag for tag in tags["models"] if tag["name"] == MODEL)
    if "thinking" not in details.get("capabilities", []):
        raise ValueError("Installed model does not declare thinking support.")
    config = load_json(ROOT / original["config_path"])
    fixtures = load_json(ROOT / original["fixtures_path"])
    prototype = LocalTraceInterpreter(config)
    previous = load_json(ROOT / "experiments/responses_summaries_v1/results-v1/manifest.json")
    schema_hash = sha256(json.dumps(prototype.schema, sort_keys=True).encode()).hexdigest()
    if (
        prototype.prompt_sha256 != previous["prompt_sha256"]
        or schema_hash != previous["schema_sha256"]
    ):
        raise ValueError("Prompt/schema changed from prior experiment.")
    manifest = {
        "started_at_utc": datetime.now(UTC).isoformat(),
        "model": MODEL,
        "model_tag": model_tag,
        "ollama_version": version,
        "model_details": details,
        "base_url": BASE_URL,
        "think": True,
        "num_predict": 2048,
        "num_ctx": 8192,
        "request_timeout_seconds": 180,
        "case_ids": CASE_IDS,
        "prompt_sha256": prototype.prompt_sha256,
        "schema_sha256": schema_hash,
        "files_sha256": before,
        "no_tuning_or_retries": True,
        "selection_note": (
            "Installed gpt-oss:20b failed metadata preflight with tensor size overflow; "
            "selected installed qwen3:4b with thinking support."
        ),
    }
    output.mkdir(exist_ok=False)
    with (output / "manifest.json").open("x") as stream:
        stream.write(json.dumps(manifest, indent=2) + "\n")
    results = []
    with (output / "progress.jsonl").open("x") as journal:
        for case_id in CASE_IDS:
            case = next(case for case in cases if case["id"] == case_id)
            interpreter = LocalTraceInterpreter(config)
            result = business_score(
                case, run_call(config, fixtures, case, interpreter), effort="low"
            )
            results.append(result)
            journal.write(json.dumps(result) + "\n")
            journal.flush()
            print(f"{case_id}: {'PASS' if result['passed'] else 'FAIL'}", flush=True)
    if preserved_hashes() != before:
        raise ValueError("Sources or previous results changed; journal retained.")
    payload = write_reports(output, manifest, results)
    print(json.dumps({"summary": payload["summary"]}, indent=2))
    return int(any(not result["passed"] for result in results))


if __name__ == "__main__":
    raise SystemExit(main())
