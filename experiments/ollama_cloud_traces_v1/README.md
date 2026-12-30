# GPT-OSS 120B through existing Ollama cloud sign-in

**Status: blocked before model generation by HTTP 402 Payment Required.**
Both preserved call openings were submitted through the already-signed-in local
Ollama proxy using `gpt-oss:120b-cloud`. Both were rejected before any model output
or reasoning trace was returned. These are access/payment failures, not evidence
that GPT-OSS failed the receptionist tasks; do not interpret the evaluator's
functional failures as a 0/2 model-quality result.

The local account-status operation confirmed a sign-in and a Free plan. No plan
was purchased or changed. Ollama's [error documentation](https://docs.ollama.com/api/errors)
defines 402 as requiring paid usage, depleted credits, or a payment failure. The
exact billing cause was not established beyond the observed 402 and plan label.

## Keyless route and controls

Ollama supports [cloud inference through a signed-in local server without a separate API key](https://docs.ollama.com/api/authentication).
The [GPT-OSS 120B cloud model](https://ollama.com/library/gpt-oss:120b-cloud) was
recognized by the runtime and declared thinking support. Account sign-in alone
does not establish available inference credit or model entitlement.

Requests retained the exact system/user strings, original call scripts, fixture
clock, business rules, and JSON schema. Both opening-message and schema equality
checks against the prior Luna experiment passed. The adapter requested native
thinking at low effort with a 4,096-token generation allowance and no retries.
The schema was not removed, rewritten, or inserted into the prompt.

Ollama documents a cloud structured-output limitation. Because payment rejection
occurred first, this attempt cannot establish whether the requested schema would
be supported. Do not claim that the cloud route has reproduced the full contract.

## Files

- [Recorded attempts, requests, and evaluator outcomes](results-v1/results.json)
- [Attempt report](results-v1/results.md)
- [Empty trace/final-output records](results-v1/traces.json)
- [Manifest and preserved source hashes](results-v1/manifest.json)
- [Per-case journal](results-v1/progress.jsonl)
- [Preservation audit](results-v1/audit.json)

Offline controls: **35 passed**, including the cloud adapter's unchanged prompt
and schema, native trace/final separation, and explicit unknown cost/reasoning
token accounting. Ruff and whitespace checks passed. Production and all earlier
experiment files were hash-checked unchanged.

The runner refuses to overwrite this blocked attempt. A later authorized attempt
after access is available must use a new result location and retain this record.

## Browser alternative

The [GPT-OSS playground](https://gpt-oss.com/) was inspected in the browser. It
offers GPT-OSS 120B/20B, reasoning-level controls, a Show reasoning option, and
Hugging Face sign-in. It provides a browser route without managing an API key.
It has not been used here to submit either call, and does not establish an
equivalent programmatic evaluation with our separate system prompt and schema.
