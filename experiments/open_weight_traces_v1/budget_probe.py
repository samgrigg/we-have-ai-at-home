"""One explicit larger-budget cancellation opening probe; never overwrites the first pair."""

import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from jsonschema import Draft202012Validator

from experiments.open_weight_traces_v1.run import HERE, native_request, preserved_hashes


def main():
    output = HERE / "cancellation-budget-probe-v1"
    if output.exists():
        raise ValueError("Probe already exists; preserve it.")
    original = json.loads((HERE / "results-v1/results.json").read_text())
    case = next(case for case in original["cases"] if case["id"] == "FRESH-18")
    request = case["execution"]["model_metrics"]["requests"][0]["ollama"]["request"]
    changed = json.loads(json.dumps(request))
    changed["options"]["num_predict"] = 4096
    before = preserved_hashes()
    before.update(
        {
            str(path): sha256(path.read_bytes()).hexdigest()
            for path in [Path(__file__), *(HERE / "results-v1").iterdir()]
            if path.is_file()
        }
    )
    output.mkdir(exist_ok=False)
    manifest = {
        "started_at_utc": datetime.now(UTC).isoformat(),
        "scope": "Cancellation opening only, not a full-call rerun or replacement score.",
        "change": "Only num_predict changes from 2048 to 4096.",
        "request": changed,
        "files_sha256": before,
    }
    with (output / "manifest.json").open("x") as stream:
        stream.write(json.dumps(manifest, indent=2) + "\n")
    response = native_request("/api/chat", changed)
    message = response.get("message", {})
    try:
        data = json.loads(message.get("content", ""))
        valid = not list(Draft202012Validator(changed["format"]).iter_errors(data))
    except (ValueError, TypeError):
        data, valid = None, False
    checks = {
        "finished_normally": response.get("done_reason") == "stop",
        "valid_schema": valid,
        "correct_cancel_target": bool(data)
        and data.get("intent") == "cancel"
        and data.get("lookup", {}).get("service_id") == "full"
        and data.get("lookup", {}).get("date") == "2027-01-07",
        "no_handoff": bool(data) and data.get("handoff") is None,
    }
    for filename, expected in before.items():
        assert sha256(Path(filename).read_bytes()).hexdigest() == expected, filename
    with (output / "results.json").open("x") as stream:
        stream.write(
            json.dumps({"manifest": manifest, "checks": checks, "response": response}, indent=2)
            + "\n"
        )
    with (output / "trace.md").open("x") as stream:
        stream.write(
            "# Cancellation opening: 4096-token diagnostic probe\n\n"
            "Only the generation cap changed. The original two-call results remain unchanged.\n\n"
            "## Generated thinking\n\n"
            + message.get("thinking", "")
            + "\n\n## Final output\n\n```json\n"
            + message.get("content", "")
            + "\n```\n\nChecks: "
            + json.dumps(checks)
            + "\n"
        )
    print(json.dumps({"checks": checks, "generated_tokens": response.get("eval_count")}, indent=2))
    return int(not all(checks.values()))


if __name__ == "__main__":
    raise SystemExit(main())
