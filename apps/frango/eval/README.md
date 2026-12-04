# frango-eval

The instrument every model question on the map gets answered with.

Three tickets ask three different things — which model extracts a set
([#11](https://github.com/andreroggeri/tiny-apps/issues/11)), whether an intent
router pays for itself and at how many labels
([#20](https://github.com/andreroggeri/tiny-apps/issues/20)), and whether voice
goes through ASR or straight into an audio model
([#19](https://github.com/andreroggeri/tiny-apps/issues/19)) — and this field
releases something new most weeks. So the instrument gets re-run far more often
than it gets written, and it is built to be *pointed at* things rather than
rewritten for each one.

**This is dev tooling. Nothing here ships, and the Go app never imports it.**

## Why Python

The app is Go and stays Go. The harness is Python for one reason: the decision
models in the Jev family ship a Python SDK and no HTTP server, and
[#20](https://github.com/andreroggeri/tiny-apps/issues/20) names one of them as
its leading candidate. Every other backend is reached over HTTP, deliberately,
so what gets measured is the same path the Go app will take — not a Python
client library's idea of it.

It lives under `apps/frango/eval/` with its own `pyproject.toml`, and the root
`Makefile` does not see it: that walks `apps/*/Makefile`, and there isn't one
here.

## Getting started

```bash
cd apps/frango/eval
uv venv && uv pip install -e '.[dev]'
.venv/bin/frango-eval cases          # what the corpus holds
.venv/bin/frango-eval backends       # what can be pointed at
.venv/bin/frango-eval run qwen35-4b-schema --task route
```

`uv pip install -e '.[laya]'` adds the decision-model SDK; without it that one
backend reports why it is unavailable instead of failing the run.

## The case format

One format for all three questions. A case is an input, the question's expected
answer, and tags — #20 reads the intent, #11 reads the extraction, #19 reads the
audio and the same expectations. If it needed three formats the harness would be
wrong.

```yaml
version: 1
cases:
  - id: set-clean-01
    text: "fiz 12 com 60, sobrou umas duas"
    audio: audio/set-clean-01.ogg      # optional; #19 reads this
    intent: set_log                    # one of the six
    tags: [clean, numbers-spoken]
    extract:                           # omit when there is no set to extract
      exercise: "supino inclinado"
      sets:
        - load: { kind: kg, value: 60 }
          reps: 12
          rir: 2
          role: working
```

The shape follows `apps/frango/GLOSSARY.md` rather than convenience. A **load**
is an object, not a number, because its reading depends on the implement: real
kilos, a stack position (`pin`), or the weight *added* to bodyweight (`added`).
A **set** carries a role, and a **drop set** is several sets rather than one, so
`sets` is a list. The loader rejects a role or a load kind that is not in the
glossary, loudly — a silently wrong label poisons every number measured against
it.

### Where the cases live

| | |
|---|---|
| `cases/real/` | **Out of git.** André's own gym speech and his own voice. Every number reported on #11, #19 and #20 comes from here. |
| `cases/synthetic/` | Committed. Invented, deliberately plain Portuguese, so a fresh clone can run the harness and the format has a worked example. Never a source of a reported figure. |

`--corpus` picks; with neither flag nor a populated `cases/real/`, the harness
falls back to the synthetic set and says so on stderr.

## The six intents

Refined from [#17](https://github.com/andreroggeri/tiny-apps/issues/17)'s draft
to match the glossary:

| intent | what it is |
|---|---|
| `set_log` | a set was performed — load, reps, RIR, role |
| `correction` | fixing the set just logged |
| `deviation` | substitution, equipment taken, fewer sets, stopping early |
| `question` | asking about history, plan, or the next prescription |
| `session_control` | starting, ending, rest, next exercise |
| `out_of_scope` | none of the above |

`end_session` became `session_control` because starting a session needs a label
too; `equipment_note` became `deviation` because that is the glossary's word and
it covers substitution and a session cut short in one.

## Backends

Adding next week's model is a block in `backends.yaml`. Adding a new *kind* of
backend is one adapter and one line in the registry.

| kind | what it is |
|---|---|
| `llama_server_schema` | pharos, `response_format: json_schema` — compiles to a GBNF grammar enforced from the first token |
| `llama_server_tools` | pharos, `tools` — depends on the model's chat template, and fails differently |
| `llama_server_audio` | pharos, voice note in, typed row out, one hop |
| `two_hop` | a transcriber in front of any text backend — the shape #7 assumed |
| `openrouter` | the hosted comparison, with cost per thousand calls |
| `llama_server_systemone` | pharos, `/v1/systemone` — typed decision models, one `choice` question per forward pass, returns a probability per option plus a confidence |
| `llama_server_systemone_audio` | the same, with the voice note in place of the text: one hop from audio to typed intent |
| `laya` | a decision model through its Python SDK, for checkpoints with no GGUF |

**A decision model is not a chat model.** `kev-4b`, `d1-2b`, `laya`, `julia-1`
and `d1-omni-2b` answer `/v1/chat/completions` with **HTTP 501** and a pointer
to `/v1/systemone`; they generate no tokens at all. `jebadiah-4b-v2`,
`decider-2b-v12`, `decider-flash-v1.2` and `martelo-1` are generative despite
the family name and take the `json_schema` path like anything else. The split
decides more than plumbing: **only the `systemone` backends emit
probabilities**, so Brier and ECE are measurable on those and nowhere else.

`json_schema` and `tools` are separate entries on purpose. They behave
differently — a model whose chat template carries no tool syntax makes llama.cpp
drop the `tools` array without complaining — and one number across both would
hide which one failed.

Keys come from the environment (`OPENROUTER_API_KEY`, `GROQ_API_KEY`), so
`backends.yaml` stays committable like every other config in this repo.

## What it measures

- **Accuracy per field and per intent.** Never an aggregate. "60 kg right, RIR
  wrong" is the finding; "73% correct" is not something you can act on.
- **Validity, separately.** Malformed and wrong are different failures with
  different fixes, so schema and tool-call validity is its own rate, with the
  reasons counted.
- **p50 and p95, and cold load apart from both.** `/v1/models` reports whether
  the router currently holds a model, so every call records the state it found
  and cold calls never land in the warm percentiles. The report prints the
  reload cliff explicitly.
- **Calibration** — Brier (top-label and multiclass), ECE, MCE, and a
  reliability table — for anything emitting probabilities. The router needs a
  confidence threshold, and a threshold on an uncalibrated point estimate is a
  threshold on nothing.
- **Cost per thousand calls** for the hosted backends.

### Provenance travels with every record

Not with the run: a run can mix backends, and the router can swap a model
underneath between calls. Each record carries the llama.cpp build (read from
`/props`), the model id and quant, the prompt version, the schema version, and
the timestamp. Results without those become worthless the moment the server is
upgraded, and it will be.

## Commands

```bash
# Extraction, one backend                                           (#11)
frango-eval run qwen38-27b-schema --task extract

# The same corpus, routing instead                                  (#20)
frango-eval run qwen35-4b-schema --task route

# json_schema against tools, same model, same cases                  (#6)
frango-eval run qwen38-27b-schema qwen38-27b-tools --task extract

# Voice: one hop against two, same ground truth                     (#19)
frango-eval run gemma4-e4b-audio groq-whisper-qwen38 --task extract --audio

# How many labels buy how much accuracy                             (#20)
frango-eval curve qwen35-4b-schema laya-pt-es --counts 0,8,16,32,64

# Latency spread, and keep the cold call in
frango-eval run qwen35-9b-schema --task route --repeats 5 --no-warmup
```

`curve` is #20's deliverable: a curve, not a number. Example selection is
leave-one-out k-NN over the labelled corpus using `embeddinggemma-300M`, which
is already resident on pharos, so retrieval costs no new infrastructure. A case
never retrieves itself, which would turn the curve into a lookup table.

Results land in `results/` as JSON — every record, not just the summary — so a
run can be re-analysed without re-running it. That directory is gitignored.

## Measured while building this

Things that turned up and belong to the tickets downstream, recorded here
because they were found with the instrument rather than argued:

- **Half of #20's shortlist is unreachable over the chat API.** A typed
  decision model returns `501 — "This model is a decision model without text
  generation, use /v1/systemone"`. That endpoint answers one `choice` question
  per forward pass and hands back a full distribution plus a confidence, which
  is the calibration data #17 needs before it can threshold on anything. The
  two headline "deciders" from #20 — `jebadiah-4b-v2` and the Perplexity
  `decider-flash` — are *generative*, so they emit no probabilities and cannot
  be calibrated at all.
- **#19's third shape is real and cheap.** `d1-omni-2b` took a voice note
  straight to a typed intent in **395 ms end to end**, ffmpeg conversion
  included, with a distribution attached — one hop, no transcription, no
  second runtime.

- **llama-server will not load an OGG.** A Telegram voice note sent as
  OGG/Opus comes back `Failed to load image or audio file` on build `b11804`;
  the same utterance as 16 kHz mono WAV is read correctly. So the ffmpeg hop #7
  established for the ASR path is not optional on the one-hop path either. The
  audio adapter does the conversion and times it separately, so a comparison
  between the two shapes pays it on both sides instead of measuring ffmpeg.
- **The grammar guarantee does survive audio input** — #19 asks this directly.
  `response_format: json_schema` on `gemma-4-E4B-it-Q4_K_M` with audio in
  returned conforming JSON. Whether the *contents* are any good is #19's job to
  measure on real voice notes.

## Collecting the corpus

```bash
.venv/bin/frango-eval collect
```

Serves a local page that works through the quotas in `cases/real/README.md`.
For each one it names a **situation** — never the words — records you saying
it, transcribes the recording with the local audio model so you correct a
draft instead of typing from scratch, takes the intent and the extraction
fields, and writes a case straight into `cases/real/` in the format above.
Audio lands in `cases/real/audio/`, and `GET /api/validate` runs the harness's
own loader over what has been collected so a bad label is caught at the point
it is written.

That split is the point. The situation can be specified; the words cannot.
Convincing gym Portuguese — the swallowed words, the half-mumbled number —
has to be spoken by someone who talks that way, and the transcript is only
ever a draft the speaker corrects and signs off on.

The microphone needs a secure context, so use the `localhost` URL it prints;
over the LAN from a phone the browser will refuse to record. `--no-transcribe`
turns the model off and lets you type.

## Tests

```bash
.venv/bin/python -m pytest tests -q
```

They cover the things a refactor could quietly change: that cold calls stay out
of the warm percentiles, that validity and accuracy move independently, that a
field both sides leave empty counts as correct, that overconfidence shows up as
calibration error, and that a case never retrieves itself.
