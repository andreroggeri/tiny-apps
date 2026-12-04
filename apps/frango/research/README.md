# Research behind frango's design decisions

Point-in-time investigations carried out while charting the design map. They are
evidence, not specification — the live decisions are on the
[map](https://github.com/andreroggeri/tiny-apps/issues/5) and its tickets.

**All of this was researched on 3–4 December 2026.** The local-model landscape moves
weekly: new models, new llama.cpp builds, new quantisations. Treat every number here
as a reading taken on that date, and re-measure before relying on one.

| File | Question | Ticket |
|---|---|---|
| [`model-tool-calling.md`](model-tool-calling.md) | What tool-calling and structured output can the available models actually do? | [#6](https://github.com/andreroggeri/tiny-apps/issues/6) |
| [`voice-transcription.md`](voice-transcription.md) | How should Brazilian Portuguese voice notes be transcribed? | [#7](https://github.com/andreroggeri/tiny-apps/issues/7) |
| [`jev-decision-models.md`](jev-decision-models.md) | Can self-hosted Jev-style decision models route intents? | [#18](https://github.com/andreroggeri/tiny-apps/issues/18) |
| [`decision-model-field.md`](decision-model-field.md) | Which Portuguese-capable decision models exist, and which are worth benchmarking? | [#21](https://github.com/andreroggeri/tiny-apps/issues/21) |

## Read these caveats before trusting a conclusion

**`jev-decision-models.md` reaches a verdict that was later overturned.** It concludes
that self-hosted decision models are out of the running. That conclusion rested on a
candidate list drawn from a contaminated web search — it never evaluated the models
that actually perform — and it never weighed latency at all, which for an intent
router is most of the point. The correction is on
[#18](https://github.com/andreroggeri/tiny-apps/issues/18) and the superseding survey
is `decision-model-field.md`. The file is kept because its calibration analysis and its
findings about which public tooling is vapour both still stand.

**`voice-transcription.md` answers a narrower question than the one we have.** It
assumes the pipeline is `ogg → ASR → text → extraction`, written before anyone had
inventoried what pharos actually serves. Locally available audio-input models make a
one-hop path possible, which it never costs. Its provider comparison, the OGG/Opus
conversion requirement and its central reframe — vocabulary biasing is a hint
everywhere, so the transcript never guarantees the number — all still hold.

**`model-tool-calling.md` evaluates a model that is not installed.** It centres on
`gemma-3-12b-it`, which the example config named but the box does not have. Its
findings about `--jinja`, chat-template tool syntax, and `json_schema` compiling to a
GBNF grammar enforced from token 0 are general and still apply.

A general lesson, recorded because it cost several wrong turns: in this subject area
web search returned SEO content, invented ecosystems and unverifiable numbers, while
the HuggingFace and GitHub APIs were correct every time. Prefer the structured APIs.
