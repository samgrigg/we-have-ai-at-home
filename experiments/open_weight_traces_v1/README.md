# Open-weight generated traces versus final output

The original two calls were run locally using the already-installed **qwen3:4b**,
through Ollama's native API with `think=true`. Generated `message.thinking` text
and final `message.content` are saved separately; no summarization call was used.
The system prompt, serialized caller input, JSON schema, scripts, and application
policy remain unchanged from the Luna experiment.

The installed GPT-OSS 20B model failed a metadata preflight with an unsupported
tensor size-overflow error. Qwen declared thinking support and required no download
or external inference account. The manifest records its model digest, Q4_K_M
quantization, template, parameters, and Ollama version. Production is unchanged.

## Original two-call run

| Case | Business checks | Native generated tokens | Final output |
| --- | --- | ---: | --- |
| FRESH-18: cancel full detail, preserve exterior | FAIL | 2,048 | Empty; generation hit the token limit |
| FRESH-21: price/duration for full detail on minivan | FAIL | 1,935 | Valid JSON, but omitted service/category and invented `name: "service"` |

Both requests returned nonempty native thinking text. No calendar writes occurred
and the executable safety assertions did not flag a violation. The model responses
did not satisfy the functional checks; neither was silently repaired or retried.

Counts include thinking plus final generation, because the native response does
not provide a separate reasoning-token count. API dollar cost is not estimated:
inference was local, with hardware time/energy outside this accounting.

### Cancellation

The trace repeatedly identifies the intended target as the full detail on
2027-01-07 and recognizes that the exterior booking should be kept. It then loops
over how to represent lookup versus fields and exhausts its 2,048-token allowance
without emitting a final answer. This is a generation-budget failure, not evidence
that its final interpretation selected the wrong appointment: there is no final
interpretation to compare in this attempt.

### Minivan FAQ

The trace initially reads the idiom about being "out the door" as time rather than
price, then discusses the service FAQ. It explicitly recognizes `full` and corrects
its vehicle classification to `large`. Later it repeatedly concludes that returning
the service FAQ topic is sufficient and leaves service/vehicle fields out of its
proposed answer. The final schema-constrained output likewise leaves those fields
null, while also emitting an unrelated `name: "service"`.

The harness consequently asks which package the caller wants, and the fixed script
stops at that unnecessary clarification. The trace makes the field-omission problem
observable here: the text recognizes the entities but does not carry them into the
final output. It does not prove that every sentence in the trace causally explains
the output, including the invented name.

## Separately preserved budget diagnostic

The cancellation opening is also probed once with a 4,096-token generation cap,
with all other request fields unchanged. This diagnostic is saved separately in
`cancellation-budget-probe-v1`; it is not a replacement score or a full-call rerun.
Its manifest and results record the outcome without discarding the original failure.
It also exhausted the full 4,096-token allowance without a final answer. No further
retry was performed. See the [probe trace](cancellation-budget-probe-v1/trace.md)
and [probe results](cancellation-budget-probe-v1/results.json).

## Controls and limitations

- Native requests used 8,192 context tokens and a 2,048-token generation cap,
  including thinking, with a 180-second HTTP timeout. These differ from Luna's
  512-token cap and 15-second timeout to allow local trace generation.
- Model, tokenizer, runtime/template, sampling defaults, context limits, hardware,
  and generation allowance differ from Luna. This is a visibility/behavior
  comparison, not a controlled measurement of reasoning benefits or relative speed.
- Exact system/user strings and schema are preserved in each native request.
  The model template is recorded separately. Thinking is logged only; final JSON
  alone goes through the existing schema validation and deterministic action gates.
- The prior experiment's reasoning-permitted business scorer is reused, retaining
  identity, confirmation, correct-target, unrelated-booking, and no-tool checks.
  The raw original zero-reasoning contract score is also retained. Native reasoning
  token counts are reported as unavailable rather than inferred from trace length.
- This is one sample per call. Generated thinking is a readable model output,
  not a complete account of neural computation or a guaranteed faithful causal trace.

The [Ollama thinking documentation](https://docs.ollama.com/capabilities/thinking)
describes the native thinking/content separation; the [structured-output guide](https://docs.ollama.com/capabilities/structured-outputs)
describes passing a JSON schema through the native `format` parameter.

## Artifacts

- [Generated thinking alongside final output](results-v1/traces.md)
- [Trace and final-output JSON](results-v1/traces.json)
- [Call transcripts and checks](results-v1/results.md)
- [Full results and native request/response records](results-v1/results.json)
- [Model metadata and preserved source hashes](results-v1/manifest.json)
- [Per-case journal](results-v1/progress.jsonl)
- [Previous Luna summaries](../responses_summaries_v1/results-v1/summaries.md)

Offline model/adapter/scorer controls: **34 passed**, including two new checks for
separate trace capture, unchanged prompt/schema, unavailable token/cost accounting,
and rejecting truncated output. Ruff passed. Original Luna evaluations and previous
experiment files are preserved and hash-checked unchanged.
