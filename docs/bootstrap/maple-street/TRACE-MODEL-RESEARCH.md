# Models that expose generated reasoning text

Research checked December 29, 2026. Documentation findings, not new inference results.

The target is access to the generated reasoning token stream separately from the
final answer, without a provider-generated summary replacing that text. This does
not expose all neural computation or guarantee a faithful causal explanation.
Finish reasons and token limits still matter: a truncated stream is not a complete trace.

## Recommendation

**Use `openai/gpt-oss-120b` through Groq for the next hosted trace experiment.**
It has documented reasoning-text access and strict JSON-schema support, avoiding
the current local GPT-OSS loader problem. Whether it improves our call handling
must be measured. We have not tested the hosted endpoint or configured Groq access.

For the separate question of reasoning versus no reasoning, **`qwen/qwen3.8-27b`
on Groq** is particularly useful: its documented effort controls include `none`,
`low`, `medium`, and `high`. The endpoint is currently marked Preview.

## Shortlist

| Model / route | How generated reasoning is exposed | Why it fits | Limitation |
| --- | --- | --- | --- |
| GPT-OSS 120B / Groq | `message.reasoning`, alongside final `message.content`; `include_reasoning=true` | Hosted option with explicit trace access and strict structured outputs | Requires provider access; GPT-OSS effort settings do not include true `none` |
| Qwen3.8-27B / Groq | `reasoning_format="parsed"` separates reasoning text; `raw` retains `<think>` text in content | Same-model reasoning-off/on trials, with strict structured outputs | Preview; use parsed mode with JSON, since raw-in-content conflicts with JSON/tool modes |
| GPT-OSS 20B / local compatible runtime | Harmony `analysis` and `final` output channels | Self-hosted control; model card describes operation within 16 GB using its MXFP4 weights | Our cached Ollama artifact currently fails metadata loading; compatibility needs diagnosis |
| Qwen3.5-9B / local compatible runtime | Generated `<think>...</think>` block followed by final output | Alternative open-weight family with explicit thinking output | Not installed or tested here; runtime compatibility, quantization, and performance need validation |

Sources:

- [Groq reasoning API](https://console.groq.com/docs/reasoning): distinguishes parsed/raw/hidden output; GPT-OSS uses `include_reasoning`, not `reasoning_format`; Qwen3.8 supports `none` through `high`.
- [Groq strict structured outputs](https://console.groq.com/docs/structured-outputs): GPT-OSS 20B/120B and Qwen3.8-27B are listed for strict mode.
- [Groq GPT-OSS 120B endpoint](https://console.groq.com/docs/model/openai/gpt-oss-120b): hosted model and current limits/pricing.
- [Groq Qwen3.8-27B endpoint](https://console.groq.com/docs/model/qwen/qwen3.8-27b): Preview status and endpoint ID.
- [Official GPT-OSS 20B model card](https://huggingface.co/openai/gpt-oss-20b): open weights, generated chain-of-thought access, required Harmony formatting, memory guidance, and low/medium/high effort settings.
- [Official Qwen3.8-27B model card](https://huggingface.co/Qwen/Qwen3.8-27B): open-weight checkpoint under Apache 2.0.
- [Official Qwen3.5-9B model card](https://huggingface.co/Qwen/Qwen3.5-9B): thinking-block output and inference configuration.
- [llama.cpp server documentation](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md): extraction of generated reasoning into `message.reasoning_content`.

## Suggested hosted request shape

For GPT-OSS on Groq, retain our original messages and schema, explicitly request
reasoning inclusion, and capture both text fields:

```python
# Request fields for a future experiment, not executed by this research.
{
    "model": "openai/gpt-oss-120b",
    "messages": original_messages,
    "reasoning_effort": "low",
    "include_reasoning": True,
    "response_format": original_response_format,
}
# Save assistant.reasoning and assistant.content separately.
```

Do not set `reasoning_format` for GPT-OSS. For Qwen with structured output, use
`reasoning_format="parsed"` instead of raw-in-content; this parses the generated
reasoning into a separate field rather than requesting a summary. Do not combine
`reasoning_format` with `include_reasoning`.

The documentation establishes the advertised interface. An initial probe must
verify that nonempty reasoning text is actually returned with our schema, and
that the final output remains independently validated. Preserve exact messages,
schema, model/version, settings, reasoning text, final output, finish reason,
usage, and application effects. Report empty or truncated reasoning explicitly.

## Local evidence and readiness

The host is Apple Silicon with 48 GiB of memory as measured in the prior session.
GPT-OSS 20B and 120B artifacts are cached; 20B is about 13 GB on disk, while the
120B artifact is about 65 GB. The 120B artifact exceeds physical memory and is
not the practical first local experiment. Context/KV cache and runtime overhead
still need headroom for 20B; fitting the weights alone does not establish readiness.

The installed llama.cpp server reports build 9150, commit `81b0d882a`; installed
Ollama client reports 0.40.17. No runtime was changed and no model downloaded in
this research. The earlier GPT-OSS failure was an unsupported tensor size-overflow
error during metadata loading. We have not established whether it is caused by the
artifact, runtime, or their interaction; it is not evidence that GPT-OSS lacks traces.

Our [Qwen3:4B experiment](../../../experiments/open_weight_traces_v1/README.md)
already demonstrated raw generated thinking capture. Its poor outcomes concern
model/task behavior and generation limits, not lack of access to the trace. Do
not generalize those two calls to every open-weight reasoning model.

For maximum trace custody, self-host a suitable model and preserve the rendered
template and generated stream before extraction. For the quickest next comparison,
use the documented hosted interface and verify its actual returned fields. No
model training or fine-tuning is required for either route.
