# Model tool-calling and structured output: what is actually possible

Research for [#6](https://github.com/andreroggeri/tiny-apps/issues/6). Establishes what is on offer.
Does **not** pick a model — [#11](https://github.com/andreroggeri/tiny-apps/issues/11) does that empirically.

- **Researched:** 2026-12-03
- **llama.cpp state checked:** `master`, around release `b12973` (published 2026-12-03T23:47Z)
- **Method:** llama.cpp source and docs on GitHub, the OpenRouter live API, the Gemma model card and
  technical report. Where the docs and the source disagree, the source wins and the disagreement is noted.

> **Staleness warning.** This area moved a lot in 2026. llama.cpp replaced its tool-calling
> architecture: the old "generic" tool-call handler is gone, replaced by an auto-parser that derives a
> parser from the chat template. OpenRouter now lists Gemma 4, DeepSeek V4.1, Qwen3.7 and GPT-5 Nano.
> Anything here not carrying a source URL should be distrusted.

---

## Headline

1. llama-server **does** support OpenAI-style `tools`, but only with `--jinja`, and only for models
   whose **chat template** has tool syntax. Support is a property of the template, not of llama.cpp.
2. `gemma-3-12b-it` has **no tool syntax in its template at all** — verified, zero occurrences of the
   word "tool". By the current source it cannot emit tool calls through llama-server.
3. What Gemma 3 *does* have is **grammar-constrained JSON** via `response_format`, which is
   structurally guaranteed and already proven in this repo by `coruja` and `pombo`.
4. On OpenRouter, tool calling is cheap and plentiful, but `supported_parameters` on a model is a
   **union across providers** and lies at the model level — you must check per endpoint.
5. For a short prompt, **generation dominates, not prompt processing** — and on CPU the gap narrows to
   ~2x, so a CPU-only box is slow at both.

---

## Q1. Does llama-server support OpenAI-style `tools` / function calling today?

**Yes, gated behind `--jinja`.**

> "[OpenAI-style function calling](https://platform.openai.com/docs/guides/function-calling) is
> supported with the `--jinja` flag (and may require a `--chat-template-file` override to get the
> right tool-use compatible Jinja template; worst case, `--chat-template chatml` may also work)."
>
> — [tools/server/README.md](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)

The `/v1/messages` (Anthropic-style) endpoint states it too: "Tool use requires `--jinja` flag", and
accepts `tool_choice` as `{"type": "auto"}`, `{"type": "any"}` or `{"type": "tool", "name": "..."}`
([same README](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)).

`parallel_tool_calls` is supported but conditional:

> "`parallel_tool_calls` : Whether to enable parallel/multiple tool calls (only supported on some
> models, verification is based on jinja template)."
>
> — [tools/server/README.md](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)

### Which models

[docs/function-calling.md](https://github.com/ggml-org/llama.cpp/blob/master/docs/function-calling.md)
(last substantive edit 2026-10-09) lists these as having **native** tool-call formats:

Llama 3.1 / 3.2 / 3.3 (incl. builtin tools), Functionary v3.1 / v3.2, Hermes 2/3, Qwen 2.5,
Qwen 2.5 Coder, Mistral Nemo, Firefunction v2, Command R7B, DeepSeek R1 (marked WIP),
GPT-OSS (Harmony), LLM-jp-4.1.

**Gemma is not on that list.** It appears only as a "Generic" example.

### How reliable — this is the important part

Reliability is decided by a single flag in the grammar builder:

```cpp
bool include_grammar = has_response_format || (has_tools &&
        ((inputs.tool_choice == COMMON_CHAT_TOOL_CHOICE_AUTO && (!trigger_marker.empty() || !trigger_pattern.empty())) ||
          inputs.tool_choice == COMMON_CHAT_TOOL_CHOICE_REQUIRED));

if (include_grammar) {
    data.grammar_lazy = !has_response_format && inputs.tool_choice == COMMON_CHAT_TOOL_CHOICE_AUTO;
```

— [common/chat-auto-parser-generator.cpp](https://github.com/ggml-org/llama.cpp/blob/master/common/chat-auto-parser-generator.cpp)

Read that carefully, because it answers "reliable or best-effort":

| Request | Grammar | Guarantee |
| --- | --- | --- |
| `tool_choice: "auto"` | **lazy** — armed, fires only once a trigger marker appears | **Best-effort.** The model is free to emit prose instead. Once it starts a call, the call's *shape* is constrained. |
| `tool_choice: "required"` | **not lazy** — applied from the first token | **Forced.** A syntactically valid tool call is structurally guaranteed. |
| `response_format` with `json_schema` | **not lazy** | **Forced.** See Q3. |

So "will it call the tool at all" is a model-quality question under `auto`, and a solved problem
under `required`. "Will the call parse" is solved in both cases once the call starts.

A caveat llama.cpp itself notes about `required`:

> "the grammar of tool_choice: required allows content before the call, so this needs a model trained
> on tool calls"
>
> — [tools/server/tests/unit/test_tool_call.py](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/tests/unit/test_tool_call.py)

### Two hard constraints worth knowing before designing the surface

**You cannot combine a custom GBNF grammar with tools.** It throws:

```cpp
if (params.tool_choice != COMMON_CHAT_TOOL_CHOICE_NONE && !params.grammar.empty()) {
    throw std::runtime_error("Cannot specify grammar with tools");
}
```

— [common/chat.cpp](https://github.com/ggml-org/llama.cpp/blob/master/common/chat.cpp)

**If you pass both `response_format` and `tools`, `response_format` silently wins** and the tools are
not parsed. In `autoparser::build_parser` the response-format branch is checked first and the tools
branch is the `else if`:

```cpp
if (has_response_format) {
    ...
} else if (has_tools && inputs.tool_choice != COMMON_CHAT_TOOL_CHOICE_NONE && jinja_caps.supports_tool_calls) {
    parser = tools.build_parser(ctx);
```

— [common/chat-auto-parser-generator.cpp](https://github.com/ggml-org/llama.cpp/blob/master/common/chat-auto-parser-generator.cpp)

**llama.cpp warns about its own fallback** when a template is half-equipped:

> "Template supports tool calls but does not natively describe tools. The fallback behaviour used may
> produce bad results, inspect prompt w/ --verbose & consider overriding the template."
>
> — [common/chat.cpp](https://github.com/ggml-org/llama.cpp/blob/master/common/chat.cpp)

---

## Q2. Does `gemma-3-12b-it` support function calling?

**By the current source, no.**

The chat template is 1,532 bytes and contains **zero** occurrences of "tool" — verified by fetching it
(Google's own repo is gated, so this is the redistributed copy of the same template):
[unsloth/gemma-3-12b-it/chat_template.jinja](https://huggingface.co/unsloth/gemma-3-12b-it/raw/main/chat_template.jinja).
It handles only `user` and `assistant` (renamed `model`) turns, plus a system message folded into the
first user turn.

Neither the model card nor the technical report mentions function calling, tools, or structured
output anywhere:
[model card](https://huggingface.co/google/gemma-3-12b-it) ·
[ai.google.dev model card](https://ai.google.dev/gemma/docs/core/model_card_3) ·
[technical report (arXiv:2503.19786)](https://arxiv.org/html/2503.19786v1)

llama.cpp detects tool support by analysing the template, and has an explicit "none" state:

```cpp
enum class tool_format {
    NONE,             // No tool support detected
    JSON_NATIVE,      // Pure JSON: {"name": "X", "arguments": {...}}
    TAG_WITH_JSON,    // Tag-based with JSON args: <function=X>{...}</function>
    TAG_WITH_TAGGED,  // Tag-based with tagged args: <param=key>value</param>
};
```

— [common/chat-auto-parser.h](https://github.com/ggml-org/llama.cpp/blob/master/common/chat-auto-parser.h)

With `mode == NONE`, `has_tools` is false, no tool grammar is built, and `build_parser` falls through
to the plain content parser. Expected behaviour: **the `tools` array is accepted and silently
ignored; no `tool_calls` come back.**

### Conflicting evidence — flagged, not resolved

Two primary sources point the other way, and this was **not** settled:

1. [docs/function-calling.md](https://github.com/ggml-org/llama.cpp/blob/master/docs/function-calling.md)
   still says "Function calling is supported for all models" and "Generic tool call is supported when
   the template isn't recognized by native format handlers". That doc's last substantive edit predates
   the auto-parser refactor visible in the source, so it may simply be stale.
2. [test_tool_call.py](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/tests/unit/test_tool_call.py)
   has `bartowski/gemma-2-2b-it-GGUF:Q4_K_M` in the **active** parameter lists of
   `test_completion_with_required_tool_real_model`, `test_weather` and `test_hello_world`, asserting a
   correct tool call comes back. Those tests are `@pytest.mark.slow`, so they do not run in ordinary CI
   and could be stale too.

**This is a 5-minute experiment, not a reading exercise.** It belongs in #11. I could not run it:
`pharos.lan` did not resolve from this machine.

```bash
curl -s http://pharos.lan:8080/v1/chat/completions -H 'Content-Type: application/json' -d '{
  "model": "gemma-3-12b-it",
  "messages": [{"role":"user","content":"Registra 20 kg, 12 repetições no supino."}],
  "tools": [{"type":"function","function":{"name":"log_set","description":"Registra uma série",
    "parameters":{"type":"object","properties":{"peso":{"type":"number"},"reps":{"type":"integer"}},
    "required":["peso","reps"]}}}],
  "tool_choice": "required"
}' | jq '.choices[0].message'
```

Also check `curl -s http://pharos.lan:8080/props | jq .chat_template_caps` — it reports
`supports_tools` and `supports_tool_calls` for the loaded template
([caps.cpp](https://github.com/ggml-org/llama.cpp/blob/master/common/jinja/caps.cpp),
[server README](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)).
That single field settles the question. Note the server must have been started with `--jinja`.

### What Gemma 3 does support instead

**Grammar-constrained JSON, and it already works in this repo.** Both sibling apps send
`response_format: {"type": "json_schema", ...}` to this exact server and model, with `temperature: 0`
and `chat_template_kwargs: {"enable_thinking": false}`:

- `apps/coruja/internal/llm/llm.go` — title + summary, pt-BR prompt
- `apps/pombo/internal/handlers/reservas/llm.go` — booking extraction with booleans, enums and
  integers, entirely in pt-BR, with a deterministic `parse.go` fallback

(The brief for this ticket referred to `apps/meal-coach/internal/coach/llama.go`, which does not exist
in this repo. The two files above are the real equivalents.)

`pombo` is close to the fitness-coach problem: short pt-BR speech into a typed row, with the model
doing extraction only and Go doing the calendar maths. Its comment is worth carrying into the design
discussion: *"The model only extracts the words; it gets calendar math wrong, so that's done here."*

### Upgrade path: Gemma 4 has native tool calling

The Gemma 4 template bundled with llama.cpp is 16,448 bytes with **53** occurrences of "tool",
including a `format_function_declaration` macro and `<|tool_response>` markers:
[models/templates/google-gemma-4-31B-it.jinja](https://github.com/ggml-org/llama.cpp/blob/master/models/templates/google-gemma-4-31B-it.jinja).
OpenRouter lists `google/gemma-4-26b-a4b-it:free` and `google/gemma-4-31b-it:free`. Homelab fit not
investigated.

### Template constraints that will bite a multi-turn coach

The Gemma 3 template `raise_exception`s on non-alternating roles:

> `Conversation roles must alternate user/assistant/user/assistant/...`

and there is **no system role** — a leading system message is concatenated onto the first user turn.
A chat-shaped logging surface must keep strict alternation, and tool-result turns have nowhere
natural to go.

---

## Q3. What constrained decoding does llama-server expose, and does any of it guarantee parseable output?

### The options

On `/completion`:

> `grammar`: "Set grammar for grammar-based sampling. Default: no grammar"
>
> `json_schema`: "Set a JSON schema for grammar-based sampling (e.g. `{"items": {"type": "string"},
> "minItems": 10, "maxItems": 100}` of a list of strings, or `{}` for any JSON). See
> [tests](https://github.com/ggml-org/llama.cpp/blob/master/tests/test-json-schema-to-grammar.cpp) for
> supported features. Default: no JSON schema."
>
> — [tools/server/README.md](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)

On `/v1/chat/completions`:

> "The `response_format` parameter supports both plain JSON output (e.g. `{"type": "json_object"}`) and
> schema-constrained JSON (e.g. `{"type": "json_object", "schema": {...}}` or
> `{"type": "json_schema", "schema": {...}}`), similar to other OpenAI-inspired API providers. The
> OpenAI wrapper form `{"type": "json_schema", "json_schema": {"name": ..., "strict": ..., "schema":
> {...}}}` is also accepted."
>
> — [tools/server/README.md](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)

The wrapper form is what `coruja` and `pombo` already send.

### Does it guarantee parseable output? Structurally, yes.

A JSON schema is compiled to a GBNF grammar
([`json_schema_to_grammar` in chat.cpp](https://github.com/ggml-org/llama.cpp/blob/master/common/chat.cpp))
and applied as a **non-lazy** grammar — `grammar_lazy = !has_response_format && ...`, so with a
response format present it is false, meaning the constraint is live from the very first token
([chat-auto-parser-generator.cpp](https://github.com/ggml-org/llama.cpp/blob/master/common/chat-auto-parser-generator.cpp)).
Grammar-based sampling masks disallowed tokens, so the model *cannot* emit text outside the grammar.

**This is the strongest guarantee on offer, and it is stronger than tool calling under `auto`.**

### The four ways it still fails

Structural validity is not the same as a usable answer:

1. **Truncation.** The grammar constrains shape, not length. Hitting `max_tokens` mid-object yields
   valid-prefix-but-unparseable JSON. `coruja` already guards this (`llm: invalid JSON %q`). Set
   `max_tokens` with headroom.
2. **Schema feature coverage.** Only what the converter supports; the README points at
   [test-json-schema-to-grammar.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tests/test-json-schema-to-grammar.cpp)
   rather than publishing a keyword list. No list of unsupported keywords is documented. Keep schemas
   boring — flat objects, primitives, `enum`, `required`. That is what `pombo` does.
3. **Semantics.** A grammar cannot stop `{"peso": 12, "reps": 20}` when the user said 20 kg for 12
   reps. Values still need validating in Go.
4. **The template must tolerate it.** There is a guard that drops the schema grammar when the template
   would reject the generation prompt: *"drop the schema grammar when the template does not use it,
   since it would reject the generation prompt"*
   ([chat.cpp](https://github.com/ggml-org/llama.cpp/blob/master/common/chat.cpp)).

---

## Q4. OpenRouter: which models are cheap *and* reliable for tool calling?

Pulled live from [https://openrouter.ai/api/v1/models](https://openrouter.ai/api/v1/models) on
2026-12-03: **468 models total, 411 advertise `tools`.**

### The biggest gotcha: `supported_parameters` is a union and lies at the model level

`google/gemma-3-12b-it` advertises `tools`, `tool_choice` and `structured_outputs` at the model level.
Per endpoint
([/api/v1/models/google/gemma-3-12b-it/endpoints](https://openrouter.ai/api/v1/models/google/gemma-3-12b-it/endpoints)):

| Provider | `tools` | `structured_outputs` |
| --- | --- | --- |
| DeepInfra | no | yes |
| DeepInfra | **yes** | yes |
| DeepInfra | no | yes |
| NextBit | no | yes |

Only one endpoint of four. That "yes" is provider-side scaffolding around a model whose template has
no tool syntax — not a Gemma capability. OpenRouter's own docs confirm support is per endpoint and can
change:

> "Endpoint support can also change over time."
>
> — [OpenRouter structured outputs docs](https://openrouter.ai/docs/features/structured-outputs)

Use `require_parameters: true` in provider preferences to restrict routing to endpoints that actually
support what you sent; otherwise "The request will fail with an error indicating lack of support"
([same doc](https://openrouter.ai/docs/features/structured-outputs)).

Models are filterable via
[openrouter.ai/models?supported_parameters=tools](https://openrouter.ai/models?supported_parameters=tools)
([tool-calling docs](https://openrouter.ai/docs/features/tool-calling)).

### Structured output conformance is weaker than llama.cpp's

> "exact compliance is not guaranteed on every endpoint."
>
> — [OpenRouter structured outputs docs](https://openrouter.ai/docs/features/structured-outputs)

Some providers enforce the schema natively; others treat it as a hint. `strict: true` only binds
providers with a native strict mode. Ironically, **the local llama-server gives a harder guarantee
than most OpenRouter endpoints**, because it constrains sampling directly.

### Cheap and credible tool-calling candidates

Prices are USD per million tokens, prompt / completion, as returned by the API on 2026-12-03.
"Credible" means an established instruct model with native tool training — not a judgement of
accuracy, which is #11's job.

| Model | Prompt | Completion | Context | Structured outputs |
| --- | ---: | ---: | ---: | --- |
| `mistralai/mistral-nemo` | 0.029 | 0.030 | 131k | yes |
| `qwen/qwen3.7-flash` | 0.030 | 0.130 | 1M | no |
| `openai/gpt-oss-120b` | 0.030 | 0.187 | 131k | yes |
| `cohere/command-r7b-12-2024` | 0.037 | 0.150 | 128k | yes |
| `meta-llama/llama-3.1-8b-instruct` | 0.050 | 0.080 | 131k | yes |
| `google/gemma-3-12b-it` | 0.050 | 0.150 | 131k | yes (tools: 1 endpoint only) |
| `openai/gpt-5-nano` | 0.050 | 0.400 | 400k | yes |
| `deepseek/deepseek-v4.1-flash-1017` | 0.020 | 0.200 | 1M | yes |
| `google/gemini-2.5-flash-lite` | 0.100 | 0.400 | 1M | yes |

`mistralai/mistral-nemo`, `cohere/command-r7b-12-2024` and `meta-llama/llama-3.1-8b-instruct` are all
on llama.cpp's **native** tool-format list, so they would also work locally with `--jinja`. Mistral
Nemo at 0.029 / 0.030 is the cheapest of those by a wide margin.

Free tiers exist (`google/gemma-4-31b-it:free`, several Nemotron and GLM entries) but free endpoints
carry rate limits and routing uncertainty not investigated here. Meta-models such as `openrouter/auto`
return a sentinel price of -1; ignore them for costing.

### Brazilian Portuguese

**No vendor publishes per-language tool-calling or extraction accuracy for pt-BR.** Searched the Gemma
model card, the Gemma 3 technical report and OpenRouter's docs; none break results out by language.

What does exist:

- Gemma 3 claims "multilingual support in over 140 languages"
  ([model card](https://ai.google.dev/gemma/docs/core/model_card_3)).
- Gemma 3 12B instruction-tuned scores **Global-MMLU-Lite 69.5** and **WMT24++ 51.6** (Table 18,
  [technical report](https://arxiv.org/html/2503.19786v1)). Aggregate across languages — Portuguese is
  never named anywhere in the report.
- OpenRouter publishes **no** language-quality data at all.

The most relevant evidence is local and already in this repo: `pombo`'s booking extraction runs an
entirely pt-BR prompt through `gemma-3-12b-it` with a JSON schema, in production, with a deterministic
fallback. That is existence proof that pt-BR extraction at this size works for short, domain-specific
utterances.

What nobody has measured is the fitness-coach-specific hard part: colloquial gym pt-BR with implicit
units and elliptical phrasing — "sobrou duas", "vinte quilos", "fiz mais uma série igual". That is a
#11 question, and the test set should be André's own phrasing, not a benchmark.

---

## Q5. Realistic latency for a ~12B model on a homelab box

### Prompt processing and generation are different animals

llama.cpp benchmarks them separately:

> - "Prompt processing (pp): processing a prompt in batches (`-p`)"
> - "Text generation (tg): generating a sequence of tokens (`-n`)"
>
> — [tools/llama-bench/README.md](https://github.com/ggml-org/llama.cpp/blob/master/tools/llama-bench/README.md)

Prompt processing is batched matrix work, so it parallelises. Generation is sequential and
memory-bandwidth-bound. The gap is enormous on a GPU and small on a CPU.

### Numbers from llama.cpp's own README

All from [tools/llama-bench/README.md](https://github.com/ggml-org/llama.cpp/blob/master/tools/llama-bench/README.md).

**GPU, fully offloaded** (Qwen2.5-7B-Instruct Q4_K_M, RTX 4080, CUDA):

| Test | t/s |
| --- | ---: |
| pp 512 | **7,263** |
| tg 128 | **120** |

A ~60x gap. Prompt processing is effectively free.

**GPU, larger model** (llama 13B Q4_0, CUDA, full offload): tg 128 = **82 t/s**. A 12B sits near this.

**CPU only** (llama 7B Q4_0):

| Threads | pp 64 | tg 16 |
| ---: | ---: | ---: |
| 1 | 6.17 | 4.05 |
| 4 | 23.18 | 12.22 |
| 8 | 32.29 | 16.71 |
| 16 | 33.52 | 15.32 |
| 32 | 59.00 | 16.41 |

Two things to notice. The pp/tg gap collapses to about **2x** — on CPU, prompt processing is *not*
free. And **generation stops scaling with threads past about 8** (16.71 → 15.32 → 16.41): it is
bandwidth-bound, so more cores do not help. A 12B is roughly 1.7x the work of this 7B, so expect
**single-digit to low-double-digit t/s generation on a CPU-only box**.

**Partial GPU offload is the cliff** (llama 7B Q4_0, CUDA, `ngl` = layers on GPU):

| ngl | pp 512 | tg 128 |
| ---: | ---: | ---: |
| 10 | 373 | **13.45** |
| 20 | 473 | **21.36** |
| full | 2,250+ | **~130** |

Spilling layers to CPU costs roughly an order of magnitude on generation. **Fitting the model in VRAM
is the single biggest latency lever** — bigger than quantisation choice or thread count.

### Does it fit?

Gemma 3 12B footprints at 32,768-token context, from Table 3 of the
[technical report](https://arxiv.org/html/2503.19786v1):

| Format | Weights | Weights + KV cache |
| --- | ---: | ---: |
| bf16 | 24.0 GB | 38.9 GB |
| int4 (per-channel) | 6.6 GB | 21.5 GB |
| int4 (per-block) | 7.1 GB | 22.0 GB |
| SFP8 | 12.4 GB | 27.3 GB |

The KV cache dominates at long context. A short-prompt logging workload does not need 32k — shrinking
`--ctx-size` is the cheapest way to stay inside VRAM.

### So what dominates for "20 kg, 12 repetições, sobrou duas"?

**Generation.** The prompt is short (a system prompt plus one utterance — order 10^2 to 10^3 tokens),
and the output is a small JSON object or one tool call (order 10^1 to 10^2 tokens).

- On a GPU box at ~80–120 t/s generation, a 50-token JSON answer is **under a second**, and prompt
  processing is noise.
- On a CPU box at ~5–15 t/s generation, the same answer is **4–10 seconds**, and the prompt costs real
  time too.

Two levers specific to this workload:

- **`cache_prompt` defaults to `true`** and reuses the KV cache for a shared prefix
  ([server README](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)). A fixed
  system prompt is then processed once, not per request. The README warns it "can cause
  nondeterministic results" because logits are not bit-identical across batch sizes — worth knowing,
  since both sibling apps run at `temperature: 0`.
- **Keep the output small.** Generation is the cost, so a terse schema is a latency decision, not just
  a tidiness one. Both existing apps already disable thinking via
  `chat_template_kwargs: {"enable_thinking": false}` for exactly this reason — `coruja`'s comment says
  "thinking would only add latency".

### Measure, do not guess

llama-server returns real numbers per request:

```js
"timings": {
  "cache_n": 236,            // prompt tokens reused from cache
  "prompt_n": 1,
  "prompt_ms": 30.958,
  "prompt_per_second": 32.30,
  "predicted_n": 35,
  "predicted_ms": 661.064,
  "predicted_per_second": 52.94
}
```

— [tools/server/README.md](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)

Set `"timings_per_token": true` for per-response speed info. For streaming, `"return_progress": true`
exposes prompt-processing progress. One `curl` against pharos with a realistic prompt beats every
estimate above.

---

## What we still don't know

Ordered by how much it would change a decision.

1. **Whether `gemma-3-12b-it` on pharos actually emits tool calls.** The source says no; stale docs and
   slow tests say yes. Unresolved because `pharos.lan` did not resolve from this machine. Settle it
   with `GET /props` → `chat_template_caps.supports_tools` / `supports_tool_calls`, plus one
   `tool_choice: "required"` request. **5 minutes, and it decides whether tool calling is even on the
   table locally.**
2. **Whether llama-server on pharos runs with `--jinja` at all.** Without it, no tool calling,
   regardless of model. Also unknown: which llama.cpp build it runs. The release cadence is multiple
   builds per day, and the tool-calling architecture changed materially during 2026, so behaviour is
   build-dependent. Note for whoever upgrades: llama.cpp changed the server's default port from 8080
   to 9931 on 2026-10-09
   ([PR #30159](https://github.com/ggml-org/llama.cpp/pull/30159)) — an upgrade could move the port
   out from under the existing apps.
3. **Real pt-BR accuracy on gym utterances**, for any model. No benchmark covers it. Needs André's own
   phrasings as the test set. This is #11's core job.
4. **Actual pharos hardware** — GPU or CPU, VRAM, quantisation, `--ctx-size`. Every latency number
   above is from llama.cpp's reference benches on other hardware. Without knowing whether the 12B fits
   in VRAM, the honest estimate spans "under a second" to "ten seconds".
5. **Which JSON Schema keywords the GBNF converter supports.** Not documented; the README points at a
   test file. Matters if the row schema grows beyond flat primitives and enums.
6. **Whether Gemma 4 is homelab-viable.** It has native tool calling (53 template references vs Gemma
   3's zero), which would remove the whole problem. OpenRouter lists 26B-A4B (MoE) and 31B variants.
   The MoE variant may run well on modest hardware, but this was not investigated.
7. **OpenRouter tool-calling accuracy per model.** The price table says what things cost, not which
   ones follow a schema reliably in pt-BR. Price was researched; quality was not, by design.
8. **Latency and reliability of OpenRouter as a fallback path** — network round-trip from Brazil,
   provider routing variance, and what happens when the chosen endpoint drops `tools` support (which
   the docs say can change over time).
