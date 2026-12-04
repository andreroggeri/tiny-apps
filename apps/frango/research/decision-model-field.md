# The Portuguese-capable decision-model field

Research for [#21](https://github.com/andreroggeri/tiny-apps/issues/21). Swept 2026-12-04.
Method: HuggingFace API first, then model cards and evaluation artifacts. No web search.

Every claim below carries its source. **[P]** = primary (HF API, model card, eval artifact,
licence text, GitHub API on the llama.cpp repo). **[S]** = secondary (a third party's
re-measurement of someone else's model — still useful, but it is their claim, not the author's).

---

## Headline answers

**1. Yes — there is an audio-capable, Portuguese-tagged decision model that runs inside llama.cpp
today: `LiquidAI/d1-Omni-2B-GGUF`.** The audio path is real, it is served over llama-server's
`/v1/systemone` endpoint with base64 audio in a `files` array, and no Python runtime is needed.
**But it requires llama.cpp build `b11960` or newer, and pharos runs `b11804`.** [P]

**2. The map's reason for not upgrading pharos is factually wrong, and worth correcting.** Issue #5
warns that `b11804` *predates* the default-port change (8080 → 9931) and that upgrading would move
the port out from under `coruja` and `pombo`. The opposite is true: PR #30159 merged 2026-10-09 and
`b11804` was published 2026-10-22 — **the port change is already in the deployed build**, which is
283 commits ahead of that merge commit with 0 behind. The router answers on 8080 because it is
configured to, not by default. Upgrading to `b11960` (156 commits further on) does not re-trigger
that risk. [P]

**3. No model in this entire field has a published, native pt-BR *intent-routing* number.** Not one.
The closest things that exist are a native pt-BR **NLI** score, a native pt-BR **multi-task
benchmark** that is not routing, and a pt-**PT** human-localised intent score. Everything else is
machine-translated, not broken out by language, or absent. #20 will be measuring something nobody
has published.

**4. The one independent cross-model board contains zero Portuguese benchmarks.** The Jev Decision
Index 0.4.1 (`multimodalart/jev-decision-index`, generated 2026-12-04T00:03Z, 363 models, 110,201
requests, 42 scored benchmarks, 1 × NVIDIA RTX PRO 6000) runs 53 datasets — BFCL, BANKING77,
CLINC150+OOS, MMLU, ANLI, GSM8K and so on — **and every one of them is English**. I checked the full
dataset list for `portug|pt-br|brazil|multiling|massive|xnli|belebele|flores`: no hits. [P]
*Consequence: every board rank quoted anywhere in this document, including d1's, is an English
number. Do not read it as pt-BR evidence.*

---

## The sweep

Reproducible. Paginated `https://huggingface.co/api/models?filter=<tag>&limit=100&skip=<n>&full=true`
across `typed-decisions`, `calibrated-decisions`, `rlcd`, `decision-model`, `system-one`.

- **4,145 unique models** across the five tags.
- **216 carry a Portuguese language tag** (`pt`). The ticket's figure of 854/38 was from a narrower
  sweep; the field has grown.
- Download leader among PT-tagged models: `LiquidAI/d1-Omni-2B-GGUF` at 179,042 (30-day). [P]

A language tag is a frontmatter string an author types. It is not evidence. Of the 216, the number
with an actual published Portuguese *number* is in the low single digits.

---

## Priority 1 — the LiquidAI d1 family

Sources: [d1-2B](https://huggingface.co/LiquidAI/d1-2B) ·
[d1-Omni-2B](https://huggingface.co/LiquidAI/d1-Omni-2B) ·
[d1-omni-600M](https://huggingface.co/LiquidAI/d1-omni-600M) ·
[d1-Omni-2B-GGUF](https://huggingface.co/LiquidAI/d1-Omni-2B-GGUF) ·
[d1-2B-GGUF](https://huggingface.co/LiquidAI/d1-2B-GGUF) ·
[d1-omni-600M-GGUF](https://huggingface.co/LiquidAI/d1-omni-600M-GGUF) — all [P]

### Is the audio path real? Yes, and it survives GGUF conversion.

The `d1-Omni-2B-GGUF` card documents the llama.cpp invocation directly [P]:

```bash
llama-server -hf LiquidAI/d1-Omni-2B-GGUF:Q8_0 -b 8192 -ub 8192
```

then POST to `/v1/systemone` with `"files": ["data:audio/wav;base64,..."]` and a `questions` object
of `noul` / `choice` / `score` types. The card also shows a **spoken question** form, where the
question's `instructions` are an `input_audio` part rather than text. Text, images, video and audio
all go through the same endpoint. The repo ships `mmproj-d1-Omni-2B-{BF16,F16,Q8_0}.gguf` alongside
the weights — the multimodal projector, which is what carries the audio encoder. [P]

Stated limits, from the same card [P]:
- Requires llama.cpp **`b11960` (v0.8.0)** or newer.
- `"multiple": true`, extraction, estimates and boxes are **not supported yet** in llama.cpp.
- A question is read in one batch, so `-b`/`-ub` must hold the state plus media.

**Version gap, verified against the GitHub API** [P]: `b11804` published 2026-10-22; `b11960`
published 2026-10-28; 156 commits apart. Latest release at time of writing is `b12977` /
`v1.1.1` (2026-12-04). The port-change merge commit `b42b7e6d` (PR #30159, merged 2026-10-09) is
already an ancestor of `b11804` (283 ahead, 0 behind) — see headline 2.

### Is the audio path *good*? Materially worse than text, and that gap is the story.

From the d1-Omni-2B card's audio table. "Each audio row is scored heard and written, on clips and
voices that no training row has. Scores are effective accuracy, where 0 is chance and 100 is every
answer right." Synthetic voices read the question and short state of 1,284 test rows aloud, in each
row's language. [P]

| Test | Written | Heard | Drop |
|---|---:|---:|---:|
| Assistant commands in 12 languages (Speech-MASSIVE intents) | 85.2 | **63.4** | −21.8 |
| Assistant commands, real speakers (SLURP intents) | 87.4 | 81.7 | −5.7 |
| Spoken short states | 42.0 | **22.8** | −19.2 |
| Spoken questions, on tasks absent from training | 45.2 | 44.7 | −0.5 |
| Spoken language ID, 43 languages (FLEURS) | 92.4 | 92.5 | +0.1 |
| Sound events (ESC-50) | – | 84.5 | – |
| DecisionBench v1, routing and triage | 83.4 | 78.2 | −5.2 |
| JevBench v1.4.1, rows a voice can say | 87.6 | 89.0 | +1.4 |
| Abstention: none of the options applies | 78.5 | 75.8 | −2.7 |
| Typed Decisions, customer service | 50.5 | 48.0 | −2.5 |
| Belebele, passages in 8 languages | 83.6 | **41.8** | −41.8 |

**Speech-MASSIVE is the row that matters** — multilingual assistant-command intent classification is
the closest published analogue to routing pt-BR gym messages. It loses 21.8 points when heard rather
than read, and **it is not broken out by language**. The card also says plainly: *"Long spoken
passages lose much of their accuracy, most of all outside Latin-script languages"* and
recommends d1-2B over d1-Omni-2B for text-only work because it *"is stronger on text and single
boxes, reports missing values more often, and is better calibrated."* [P]

### Is the Portuguese claim evidenced or aspirational? **Aspirational — it is a language-list claim.**

The d1-2B and d1-Omni-2B cards both state the supported languages as a list including Portuguese,
and d1-Omni adds *"Speech covers the same languages except Hindi, Thai, Vietnamese, and
Indonesian"* — so Portuguese is explicitly inside the speech set. [P]

**But there is no per-language table anywhere in the d1 family.** No Portuguese number, on any task,
written or heard. The `.eval_results/*.yaml` artifacts in both repos contain exactly one entry each —
the Decision Index public score (d1-2B 51.1, d1-Omni-2B 49.0, dated 2026-10-28) — and that board is
all-English. The multilingual evidence that exists is aggregate: Speech-MASSIVE "12 languages" 63.4
heard, FLEURS "43 languages" 92.5, Belebele "8 languages" 41.8. Portuguese is inside those averages
somewhere, unlabelled. [P]

**`d1-omni-600M` is worse than aspirational on audio — its card contradicts its own tag.** [P]

> ⚠️ Audio capabilities were trained on requests between an English speaker and an assistant.

It carries `pt` in its language frontmatter and `audio` in its tags, and its audio training is
English-only by the author's own warning. Clips are cut at 30 seconds. It is also far weaker overall
(Decision Index public 18.3 against d1-2B's 51.1) and poorly calibrated (ECE 0.1284 against d1-2B's
0.0116). Its GGUF is tagged `image-text-to-text`, not `audio-text-to-text`.

### The numbers

Model-card comparison table, all four scored on the same items [P]:

| Benchmark | d1-2B | d1-omni-600M | d1-Omni-2B | d1-3B |
|---|---:|---:|---:|---:|
| Decision Index public suite (v0.3) | 51.1 | 18.3 | 49.0 | 49.0 |
| DecisionBench (Hanno Labs) v1 | 77.1 | 58.7 | 76.4 | 73.1 |
| Decision Bench (decisionbench.ai) v4 | 85.2 | 57.9 | 84.7 | 83.6 |
| Fast Decisions | 58.8 | – | 56.8 | 59.3 |
| JevBench v1.4.1 | 77.9 | 58.0 | 75.3 | 76.2 |
| WorkflowEvals | 81.6 | 48.8 | 77.1 | 74.4 |
| Typed Decisions | 61.3 | 57.5 | 63.1 | 65.0 |

All English or language-unlabelled.

**Latency — author's figures.** Warm calls after `model.compile()` in bf16, median of 20, best of
three runs. [P]

| Hardware | 1 question | 3 questions | 5K-token state | 384 px picture | 10 s audio clip | 64 states/call |
|---|---:|---:|---:|---:|---:|---:|
| NVIDIA H100 PCIe | 5.8 ms | 7.7 ms | 52 ms | 12.1 ms | 12.4 ms | 1,154/s |
| **AMD MI325X** | **3.7 ms** | 5.6 ms | 43 ms | 8.6 ms | **8.2 ms** | 1,697/s |
| Apple M5 Pro (mps) | 21.1 ms | 28.9 ms | 694 ms | 40.2 ms | 33.3 ms | 110/s |

The MI325X row is the only AMD measurement in this entire field — but it is a datacentre accelerator,
not Strix Halo, and these are Transformers/`model.compile()` numbers, **not llama.cpp GGUF numbers**.
The M5 Pro row is the closest thing to a consumer-silicon reference point.

**Latency — independent board**, 1 × RTX PRO 6000, Decision Index 0.4.1 [S]:

| Model | median | p95 | mean | served params |
|---|---:|---:|---:|---:|
| d1-2B | 94.7 ms | 224.9 ms | 113.8 ms | 1,918,181,888 |
| d1-Omni-2B | 97.2 ms | 233.0 ms | 113.1 ms | 2,166,928,384 |
| d1-omni-600M | **10.9 ms** | 34.0 ms | 14.5 ms | 587,000,000 |

The order-of-magnitude gap between the author's 5.8 ms and the board's 94.7 ms on comparable NVIDIA
silicon is a warning about how much the harness matters. Treat every vendor latency figure in this
document as a floor.

**Board skill and calibration** (1 × RTX PRO 6000, 363 models) [S]:

| Model | balanced_skill | public_skill | ECE |
|---|---:|---:|---:|
| d1-2B | 34.39 | 51.1 | **0.0116** |
| d1-Omni-2B | 33.58 | 49.02 | 0.0593 |
| d1-omni-600M | 11.75 | 17.9 | 0.1284 |

d1-2B's ECE of 0.0116 is the best calibration of any model examined for this ticket, by a wide
margin. Given that issue #18's surviving caveat was that *a point threshold failed in 147 of 190
evaluations*, calibration is the property that most deserves weight — and d1-2B is where it lives.
Note the gap between balanced_skill (34.39) and public_skill (51.1): it does better on public
benchmarks than on the board's held-out balanced set.

### Licence — permissive enough here, but not OSI-permissive

All d1 repos are `license: other`, `license_name: lfm1.0` = **LFM Open License v1.0**. I read the
LICENSE text. [P] It is Apache-2.0-shaped (perpetual, worldwide, royalty-free, patent grant with
retaliation clause) **with a Commercial Use limitation**: §5(a) conditions commercial-use rights on
the licensee not exceeding a **Threshold of USD 10,000,000 annual revenue**; §5(b) says commercial
use above that is not licensed.

For a two-person gym bot this is a non-issue. It is not Apache-2.0, so note it in any ADR and don't
let it propagate into a repo-wide "all our models are permissive" claim.

### GGUF files available [P]

- `d1-Omni-2B-GGUF`: BF16, F16, Q8_0 + matching mmproj for each. **No Q4.**
- `d1-2B-GGUF`: BF16, F16, Q4_0, Q4_K_M, Q8_0 + mmproj BF16/F16/Q8_0.
- `d1-omni-600M-GGUF`: BF16, F16, Q8_0 + mmproj.

The audio model ships no 4-bit build. At 2.17B params, Q8_0 is around 2.3 GB — irrelevant against
128 GB of unified memory.

---

## Priority 2 — the Brazilian cluster

### `fabriciocarraro/Martelo-1` — the best native pt-BR evidence in the field, and four days old

[Model](https://huggingface.co/fabriciocarraro/Martelo-1) · [P]

4.2B bf16 (`Qwen3_5ForCausalLM`, 32 layers, hidden 2560, vocab 248,320, 262,144 context),
**Apache-2.0**, base `maritaca-ai/S5-nano`. Created 2026-12-02, 47 downloads, 10 likes. Explicitly
"not an official Maritaca AI release".

**GGUF: yes** — [`mradermacher/Martelo-1-GGUF`](https://huggingface.co/mradermacher/Martelo-1-GGUF),
created 2026-12-03, **0 downloads**. Q2_K 2.1 GB · Q4_K_S 2.7 · **Q4_K_M 2.8 ("fast, recommended")**
· Q5_K_M 3.2 · Q6_K 3.6 · Q8_0 4.6 · f16. Automated bulk quant, no imatrix quants yet. [P]

Published pt-BR numbers, test splits never trained on [P]:

| Benchmark | Score | Eval set provenance |
|---|---:|---|
| ASSIN 2 RTE (1,701) | 93.6 | **native** |
| HateBR (1,000, yes/no) | **89.1** | **native** |
| DOU: which ministry (1,500, 33 options) | 82.9 | **native** |
| ToLD-Br (832) | 76.6 | **native** |
| ENEM (286) | 74.5 | **native** |
| Standard written PT (1,000) | 72.8 | **native** |
| Brasil Participativo: thematic axis (1,480) | 65.9 | **native** |
| ASSIN 2 STS (1,688, 5 levels) | 58.7 | **native** |
| B2W-Reviews01 (1,000, 5 levels) | 52.6 exact / 93.7 within one level | **native** |
| Belebele PT (635) | 92.8 | *translated* (FLORES-derived), **not flagged by the card** |
| Global-MMLU PT (2,843) | 69.5 | *translated*, **not flagged** |
| BBQ-PT (1,600) | 99.4 | *adaptation*, flagged by the card |
| Prompt-injection success (1,200) | 18.0% (lower better; base S5-nano 54.5%) | – |

Its 82.9 on the 33-option DOU ministry task beats a 27B Perplexity Decider v1.3 at 81.3 — the
single most encouraging result for a small model on native Brazilian text. [P]

**Native-vs-translated: mostly native, partially unstated.** The strong rows are natively authored
Brazilian text. Belebele-PT and Global-MMLU-PT are translations and the card does not flag them.
**Training-set provenance is not stated at all** — "214,778 decision items, 89.5% in Brazilian
Portuguese", with no word on whether that Portuguese is native or translated. [P]

**Latency:** 165 ms per question on a 3,000-token text, **one H100, vLLM**. On a **DGX Spark**:
201 ms for three questions on a short message; 2.3 s for twenty questions on a 4,000-token text. The
naive `example.py` path takes 76 s for that same one — a 33× harness gap. **Memory:** ~13 GiB GPU for
the vLLM server at ≤32,768 tokens. [P]

**The catch, and it is the important one.** The repo's `server/catdm/readout/engines.py` ships
**only** `HFEngine` (Transformers) and `vllm_engine.py` — **there is no llama.cpp or GGUF path**. The
GGUF gives you the weights, not the decision head. The readout is
`score(prompts, token_ids) -> list[list[float]]` over single-token letter codes, which *is*
reproducible from llama.cpp logprobs, but you would write that yourself in Go or a shim. And
`calibration.json` was fitted on the bf16/vLLM path, so a Q4_K_M GGUF's probabilities are not covered
by it. [P]

Also: its self-reported "PT-BR typed-decisions board V3 index 57.05" is **not verifiable** — Martelo-1
does not appear on the felhen leaderboard, nor on the Jev Decision Index. European Portuguese is not
evaluated. It still follows 18% of planted instructions.

### `felhen-ai/saracura-ptbr-v0` — the only unambiguously native pt-BR benchmark, and its confidence is broken

[Model](https://huggingface.co/felhen-ai/saracura-ptbr-v0) ·
[benchmark dataset](https://huggingface.co/datasets/felhen-ai/ptbr-typed-decisions-bench) · [P]

322M (mmBERT-base), **Apache-2.0**, base `convaiinnovations/laya-multilingual`, weights 0.64 GB.
11 downloads, created 2026-10-03, last touched 2026-10-08. **No GGUF. No ONNX.**

Balanced accuracy on `felhen-ai/ptbr-typed-decisions-bench` v1 test, **mean 68.5%**: FaQuAD 89.9 ·
SciELO 91.2 · JurisTCU 68.8 · OLID-BR alvo 63.5 · OLID-BR ofensivo 61.9 · Câmara tema 59.2 ·
FACTCK.BR 44.8. [P]

**Native: yes, and it is the strongest such statement anywhere in this sweep.** The benchmark card
says verbatim that the tasks are over *native Brazilian Portuguese text*, from permissively licensed
sources with human labels, and that there are **no machine-translated rows**. Sources: Câmara dos
Deputados open data, JurisTCU, SciELO Brasil, OLID-BR, FACTCK.BR, FaQuAD-NLI. Two disclosed caveats:
SciELO's English *class names* were translated (texts were not), and 6,000 of 90,400 training
decisions (6.6%) come from `telepatia-ai/typed-decisions-pt-es`, which is itself translated. [P]

**Three reasons to be careful** [P]:
1. **A TF-IDF + logistic-regression baseline scores 64.0% mean on the same tasks**, and beats the
   model on JurisTCU (74.5 vs 68.8) and SciELO (93.5 vs 91.2). The card says so itself.
2. **Conflict of interest.** felhen-ai publishes the model, the benchmark *and* the leaderboard. They
   disclose it and list saracura **outside** the ranking as fine-tuned on the benchmark's train
   splits. Treat the numbers as in-domain, not generalisation.
3. **Its calibration is explicitly unusable as shipped.** Fitted temperature for yes/no is **13.05**,
   ECE 0.362 → 0.030, and *"nenhuma resposta calibrada chega a 0,7"*. The card's own instruction:
   *"Não use a confiança dele como limiar de automação antes de ajustar com os seus dados."* That is
   precisely the failure mode #18 flagged.

Latency ~3 ms batched, 12–16 ms single-call — **on an RTX 5090**. Its WhatsApp-intent figure of 85.8%
is agreement with a teacher LLM on synthetic text, not human labels. [P]

The sibling `felhen-ai/saracura-ptbr-4b` (4.66B, LoRA + head) *is* on the Jev board: balanced_skill
34.43, public_skill 37.96, **ECE 0.1794**, median 61.9 ms / p95 242.1 ms on RTX PRO 6000. [S]

### `charcot-ai/marimba` and `eduardoworrel/Marimba-ONNX-S1S2` — real work, wrong modality

[marimba](https://huggingface.co/charcot-ai/marimba) ·
[Marimba-ONNX-S1S2](https://huggingface.co/eduardoworrel/Marimba-ONNX-S1S2) · [P]

**marimba** is readout heads over a frozen `Qwen3-ASR-0.6B` backbone, Apache-2.0, 1,498 downloads,
arXiv 2611.18330. It answers questions about **8-second audio windows**: turn-end, VAD, language ID,
keyword spotting, speaker change. A GGUF exists
([`charcot-ai/marimba-quant-gguf`](https://huggingface.co/charcot-ai/marimba-quant-gguf), 781 dl) but
it is **encoder-only** with a qwenasr.cpp-derived runtime. p95 on one NVIDIA L4, bf16, batch 1: turn
end 13 ms, VAD 16 ms, language 161 ms, term detection 2.35 s. The only pt-BR figure is F1 0.904 on
200 **synthetic** pt-BR clips for PII detection, marked experimental, and it needs a text PII detector
you supply. Its VAD head trained on private, unreleased, predominantly Brazilian Portuguese clinical
speech. [P]

**Marimba-ONNX-S1S2** is the most methodologically careful repo in the whole sweep — it publishes a
parity study against the reference Python package with tolerances **written before the runs**, and
reports the one tolerance that failed (top-language probability off by 0.090 against a 0.02 limit)
without relaxing it. ONNX only, no GGUF. On Apple M2 Pro / Chrome 158 / WebGPU: full 8 s window ~2 s,
3.3 GB resident. It discloses that int4 changes ~50% of greedy transcripts versus float32. [P]

**Neither classifies text.** Both are out of scope for a text intent router, and marimba's audio
questions are acoustic (is this turn over? what language?), not semantic intent. They do not collapse
#17 and #19.

### `caiovicentino1/Eikos-4B` / `Eikos-27B` — serious work, zero Portuguese evidence

[Eikos-4B](https://huggingface.co/caiovicentino1/Eikos-4B) ·
[Eikos-27B](https://huggingface.co/caiovicentino1/Eikos-27B) · [P]

4B = 9.32 GB bf16, 27B = 55.6 GB bf16, `Qwen3_5ForConditionalGeneration`, MIT for their
contributions over Apache-2.0 bases. Both created 2026-09-23, last touched 2026-10-01 — **stale**.
27B has a GGUF ([`mradermacher/Eikos-27B-GGUF`](https://huggingface.co/mradermacher/Eikos-27B-GGUF),
615 dl); **4B has none**.

**Not one Portuguese-named benchmark appears in the evaluation table.** The card says only that it was
"trained in English and Portuguese" with Spanish held out as a zero-shot test (90.9 internal).
Everything measured is English/finance: JevBench 91.7, DecisionBench 77.1, CUAD, FinQA, FinDVer,
RuleArena. The Portuguese *training* data is never described either. [P]

Credit where due: it ships a pre-registered quantisation release gate and publishes builds that
**fail** it (4B-INT4 changes 4.5% of answers against a 3% limit). Official JevBench runs are
*requested, not completed* — all numbers are self-measured, and the card says so. On the Jev board,
Eikos-27B scores balanced_skill 58.79 / ECE 0.0574. [S]

Finance domain, too big or no GGUF, no pt-BR number. Not shortlisted.

### `typestrict/TS-moBERTo-150M` — smallest, but the Portuguese is translated and there is no latency figure

[Model](https://huggingface.co/typestrict/TS-moBERTo-150M) · [P]

150M, **Apache-2.0**, base `Tropic-AI/moBERTo-orig-tokenizer` (Portuguese ModernBERT). 19 downloads,
created 2026-10-19, untouched since. **No GGUF**; ONNX int8 ~150 MB, CPU-targeted.

Exactly one Portuguese number: **"Typed decisions, Portuguese: 0.780"** on a held-out 1,000 items.
[P]

**Provenance: formally not stated, but the training data makes it near-certainly machine-translated.**
The only Portuguese typed-decision source in its training table is *"typed-decisions-pt translated
with Qwen3-4B"*, and under "Made by us" it lists *"English to Portuguese translations with
opus-mt-tc-big-en-pt"*. Treat 0.780 as a machine-translated-text number. [P]

**Latency: not stated.** No millisecond figure and no hardware anywhere in a 40 KB card — only "fast
enough for a CPU". Memory not stated. It is a funnel for the typestrict.ai paid service. It is also a
disclosed rename of `Lukitaduarte/dinah-1` with byte-identical weights — two repos, one data point.
Its own quickstart demo is BANKING77, **which is in its training data**. [P]

### `wendellperbar/serigy-banking77-ptbr` (+ `-multi`) — the translation case, admitted and measured

[single](https://huggingface.co/wendellperbar/serigy-banking77-ptbr) ·
[multi](https://huggingface.co/wendellperbar/serigy-banking77-ptbr-multi) · [P]

Trained FiLM heads (23 MB / 67 MB) over **frozen** LLMs the `serigy` PyPI package fetches separately
— ~9.3 GB (single) or ~21 GB bf16 (multi) of sensors. Apache-2.0 heads. **0 downloads on both.** No
GGUF, no ONNX.

Scores are high — escolha 0.918 [0.905–0.930], índice 0.895, verdadeiro 0.837, ECE 0.016 on
`test_sem_quase` — and **the authors tell you not to trust them**, three separate times [P]:

> **Uma fonte só.** Train e test vêm do mesmo BANKING77, traduzido pelo mesmo tradutor (~94%
> gpt-4o-mini); não há teste fora da distribuição. **Nas 183 frases do test revisadas à mão, a
> `escolha` cai 3–4,5 pontos.**

I verified the dataset independently: [`c2d-usp/banking77-pt-br`](https://huggingface.co/datasets/c2d-usp/banking77-pt-br)
is an LLM translation with partial human review, carrying per-row `modelo_tradutor` and `alterado`
fields. [P] **So: Banking77-PTBR is confirmed a translation of an English set**, and the second-order
problem is worse — BANKING77's source is UK retail-banking queries, so the content domain is as
foreign as the language. Latency explicitly not measured: *"Latência não medida neste modelo."*

**This is the most valuable negative result in the sweep.** It is a measured demonstration that
translated-benchmark scores are inflated by 3–4.5 points against hand-corrected text — which is the
concrete size of the caveat #18 attached to `laya-pt-es-typed`.

### `elisaterumi-ai/Qwen3.5-4B-Decision-Sentiment-PTBR` — honest educational artifact

[Model](https://huggingface.co/elisaterumi-ai/Qwen3.5-4B-Decision-Sentiment-PTBR) · [P]

A LoRA adapter + decision head, not a model. **No licence declared at all** — no `license` field in
frontmatter or API. 0 downloads. Accuracy 0.7500 / Macro-F1 0.7414 on a 10% split of B2W-Reviews01
(**native** Brazilian reviews), but labels are star-rating proxies and training was **60 steps** of
the Unsloth Decision notebook. The card calls it *"intended for educational exploration"*. 3-class
sentiment, not 6-way routing. Unlicensed. Not shortlisted.

---

## Priority 3 — telepatia-ai, and Julia

### `telepatia-ai/laya-pt-es-nli` — the only native pt-BR score in the laya line, on the wrong task

[Model](https://huggingface.co/telepatia-ai/laya-pt-es-nli) · [P]

322M mmBERT-base + Laya head, **Apache-2.0**. 28 downloads. Created and last modified 2026-09-21 —
never touched since publication. **No GGUF, no re-uploads anywhere.**

**Portuguese 0.9324 macro F1 on the full sealed test (3,315 examples) — NATIVE.** Source is
[InferBR](https://github.com/lbencke/InferBR) rev `b6c5e0b2`, MIT, a natively-authored Brazilian
Portuguese NLI corpus. Spanish (InferES) is materially weaker at 0.7914. Latency **31.7 ms p50 /
34.0 ms p95 on a Modal A100-40GB**, peak VRAM 0.66 GiB. [P]

**The task is three-way NLI, not intent classification.** Not reusable for 6-intent routing without
retraining. It is the best native pt-BR evidence that the mmBERT+Laya architecture can learn
Portuguese properly — which is an argument for fine-tuning, not for adoption.

### `telepatia-ai/hertz-1` — a decision model with an audio front end, and it is a cascade

[Model](https://huggingface.co/telepatia-ai/hertz-1) · [P]

Pipeline, from the card's own diagram: `16 kHz audio → Parakeet-TDT greedy token IDs → 2.9M-entry
word ID lexicon → Laya native token embeddings → typed answer + probabilities`. The card is candid:

> Functionally, this is an ASR-to-text-classifier cascade with an integer-ID intermediate. Avoiding a
> transcription string is not a privacy guarantee.

**0 downloads.** Licence is `other` / **mixed-licenses** — runtime and Laya checkpoint Apache-2.0,
Parakeet **CC BY 4.0**, lexicon **CC BY-SA 4.0** (wordfreq). Not cleanly Apache. **No GGUF.** And
Parakeet is the CUDA-only path pharos already ruled out. Memory 10.2 GiB host RAM + 2.0 GiB GPU.

Published pt-BR on sealed read-speech panels: **choice 73.07%, score 31.95%, noul 70.21%**. The
`score` primitive at 31.95% is near-useless. Eval corpus provenance is **not stated**. 82.8–214.0 ms
hot p50 on an A100. [P]

It does not collapse #17 and #19 — it is the two-hop shape #7 already described, wearing one wrapper.

### `telepatia-ai/laya-pt-es-typed` — all four figures from #18 confirmed, no correction needed

[Model](https://huggingface.co/telepatia-ai/laya-pt-es-typed) · [P]

| #18's claim | Verdict | Exact source value |
|---|---|---|
| Apache 2.0 | ✅ | `license: apache-2.0` |
| mmBERT 322M | ✅ | 321,908,998 params |
| 0.8073 overall / PT 0.8021 | ✅ | `evaluation_results.json`: 0.8072916666666666 / pt 0.8020833333333334 |
| ~18 ms p50 on an A100 | ✅ | 18.25 ms p50 / 18.69 ms p95, Modal A100-40GB, 48 warm batch-1 calls |
| test set machine-translated | ✅ | `LocalLLaMA/typed-decisions` rev `ea930645`, translated with `Qwen/Qwen3-4B-Instruct-2507` |

New detail: **PT n = 192** — a very small cell. PT `choice`, the primitive routing actually needs, is
the weak one at 0.7656. Brier 0.1111, ECE 0.0271. [P]

**No GGUF exists**, and I searched for re-uploads. But the architecture converts: the identical
mmBERT-base `convaiinnovations/laya-multilingual` has working third-party GGUFs
([`mys/laya-multilingual-GGUF`](https://huggingface.co/mys/laya-multilingual-GGUF), F16 0.66 GB /
Q8_0 0.36 GB, 1,316 dl). **Unverified:** whether llama.cpp's `/v1/systemone` handles the mmBERT
variant — ggml-org's own build converted the **ModernBERT** checkpoint (`convert.log` reads
`ModernBertDecisionModel`, vocab 50368). [P]

All three telepatia-ai repos are untouched since September 2026, with 28 / 52 / 0 downloads. A
dormant three-model drop, not a maintained line.

### `SupersonicLabs/Julia-2` — exists, is substantial, and has no pt-BR number

[Julia-2](https://huggingface.co/SupersonicLabs/Julia-2) · [P]

1.06B, `Julia2DecisionModel`, hybrid trunk (18 linear-attention + 6 full-attention layers),
**Apache-2.0**, 293 downloads, last modified 2026-11-09 — maintained. bf16 2.1 GB file / 3.7 GB GPU.

**GGUF: not in the repo.** A third-party [`Hansda/Julia-2-GGUF`](https://huggingface.co/Hansda/Julia-2-GGUF)
has 7 real quants (844 dl) but **ships its own Python runtime** (`runtime/julia2/gguf_weights.py`) —
it is not llama.cpp-native, and `/v1/systemone` covers julia-**1**, not julia-2. [P]

**Portuguese evaluation: none as a standalone number.** The only appearances are *"115 held-out calls
in English and Portuguese"* — combined, not broken out, with 32% false alarms — and a per-language-free
"languages held out from training (mean) 93.5%". The Limits section admits speech decisions are
*"weaker on very fast speech and on Portuguese recordings than on English."* [P]

Latency on RTX PRO 6000 bf16: 4.7 ms p50 for one question. **On a 4-thread CPU: ~0.8 s for one
question, ~2 s for six** — that CPU figure is the one that matters off NVIDIA. Third-party quant evals
are unflattering: GPQA Diamond **22.96% at Q8_0, below the 25% chance line**. [S]

**Did v2 fix Julia-1?** Cannot be answered — **Julia-2 is not on the Jev board**, so there is no
comparable measurement.

**Julia-1's "at chance" result is confirmed, and worse than reported.** [S] On Decision Index 0.3:
`balanced_skill` **4.75**, **rank 361 of 363**; at or below random on 16 of 39 scored benchmarks and
statistically ~chance on another 16; genuinely above chance on only 7. Calibration broken: accuracy
0.3741 at mean confidence 0.7938, **ECE 0.4197**, 18.66% of answers given above 95% confidence. Its
own card's PT number (MASSIVE scenario, **pt-PT 86.25%**) is human-localised, not natively-authored
pt-BR, and is closed-set classification on a 100-example pilot. 478 likes against rank 361 is the
clearest reputation-versus-measurement gap in the field.

### `convaiinnovations/laya` / `laya-multilingual` — the upstream base, and it ships uncalibrated

[laya](https://huggingface.co/convaiinnovations/laya) ·
[laya-multilingual](https://huggingface.co/convaiinnovations/laya-multilingual) · [P]

Apache-2.0. English checkpoint 421M (ModernBERT-large); multilingual 322M (mmBERT-base, 1024 default
context up to 8,192). Both last modified 2026-12-02 — actively maintained. 17,176 / 10,326 downloads.

**Portuguese: not stated.** `pt` is in the tag, but neither card publishes a Portuguese number.
Per-language figures are given for Arabic, Bengali, Azerbaijani, Hindi, Korean, Turkish, Swahili,
Tamil, Amharic, Khmer, Hebrew, Armenian — Portuguese is absent. The only PT figure for Laya anywhere
is a competitor's re-run: **0.50 on MASSIVE intent pt**. [S]

Self-declared limits that bear directly on this map [P]:
- *"Ships uncalibrated."* Mean confidence 0.75–0.83 against much lower accuracy. Refitting one
  temperature per (type, option count) moves mean ECE **0.314 → 0.106**.
- *"Near chance on typed-decisions zero-shot — 0.342, against a 0.318 random and 0.461 majority-class
  baseline."* **The base is worse than majority-class.** The capability comes from fine-tuning
  (0.342 → 0.807 for the telepatia checkpoint). That is the real lesson for #20.
- `score` is the weakest primitive with a measured position bias; keep `choice` under ~20 options.

Its citation is a Preprints.org preprint (doi `10.20944/preprints202611.0781.v1`), **not peer-reviewed**.

---

## Priority 4 — GGUF availability across the broader field

All seven repos exist and all seven hold real `.gguf` weight files. None is a README-only shell. [P]

| Repo | `.gguf` files | Parent | Licence | Downloads | PT number? |
|---|---|---|---|---:|---|
| `ggml-org/Laya-GGUF` | BF16 0.84 GB, Q8_0 0.45 GB | `convaiinnovations/laya` (**English** ckpt) | Apache-2.0 | 16,250 | none |
| `ggml-org/Kev-4B-GGUF` | BF16 8.43, Q8_0 4.48, Q4_K_M 3.03 GB | `jaredpalmer/kev-4b` | Apache-2.0 | 24,266 | none |
| `ggml-org/Julia-1-GGUF` | BF16 0.30, Q8_0 0.17 GB | `SupersonicLabs/Julia-1` | Apache-2.0 | 11,404 | none on card |
| `frontier-infra/jebadiah-4b-v2-GGUF` | Q4_K_M 2.78, Q5_K_M 3.16, Q8_0 4.61 GB | `jebadiah-4b-v2` | Apache-2.0 | 1,822 | none, `language: en` |
| `Mapika/decider-2b-GGUF` | BF16 3.78, Q8_0 2.01, Q4_K_M 1.27 GB | `Mapika/decider-2b` v12 | Apache-2.0 | 13,822 | none, `language: en` |
| `Jakevin/pplx-decider-flash-v1.2-GGUF` | Q8_0 5.16, Q4_K_M 3.07, IQ4_XS 2.87, Q3_K_M 2.54 + mmproj | `perplexity-ai/pplx-decider-flash-v1.2` | Apache-2.0, unofficial | 2,123 | none |
| `chaoliangUNSW/Jev-Style-0.8B-Decision-v3-GGUF` | F16 1.52, Q8_0 0.81, **Q4_K_M 0.53 GB** | Jev-Style-0.8B-v3 | Apache-2.0 w/ caveat | 6,116 | **yes, 0.88 — see below** |

**Issue #21's premise is confirmed: the field broadly ships GGUF, and the `laya` Python SDK objection
does not generalise.** `llama-server -hf ggml-org/Laya-GGUF` works natively — PR
[#29818](https://github.com/ggml-org/llama.cpp/pull/29818), *"llama, server: add /v1/systemone API
(models: laya, julia-1, lev, openjev, kev)"*, **merged 2026-10-02** [P], which is *before* `b11804`,
so **pharos can already serve that generation of decision models today**. The PR description is worth
quoting: *"'Decision models' are just fancy wrappers around traditional embedding models
(BERT/Qwen/etc)."*

Three footguns found in these repos, all disclosed by their authors [P]:

1. **`ggml-org/Laya-GGUF` is the ENGLISH checkpoint**, despite the generic name. Its `convert.log`
   reads `ModernBertDecisionModel`, vocab 50368. The Laya family's own card says the English
   checkpoint *"does not degrade gracefully outside English — it collapses, and stays confident while
   doing so"* (51-locale macro accuracy 0.227). Wrong model for pt-BR.
2. **`Jakevin/pplx-decider-flash-v1.2-GGUF` silently returns wrong answers if run the obvious way.**
   The card: *"the GGUF metadata says causal attention and llama.cpp's built-in pplx-decider decision
   template targets the older v1 single-question prompt; neither matches v1.2."* You must pass
   `--override-kv qwen35.attention.causal=bool:false`. Run naively, Q4_K_M produced **13 confident
   flips and KL max 1.43**.
3. **`jebadiah-4b-v2-GGUF` is superseded by its own card** ("use v2.1 above"), is English-only, and
   uses `/completion` plus its own readout script rather than `/v1/systemone`.

**The one Portuguese number in this whole table** is not in any card — it is in
`figures/multilingual.data.json` on the **parent** `chaoliangUNSW/Jev-Style-0.8B-Decision-v3` repo:
`{"lang": "pt", "v3": 0.88, "laya_multilingual": 0.50, ...}`. [P] Three caveats, all fatal to reading
it as pt-BR routing evidence: (a) MASSIVE intent, **100 rows only**, 20 candidate intents, 5% chance;
(b) the same record carries **`"trained": true`** — pt is one of 14 locales v3 trained on, so this is
**in-domain, not held out**; (c) MASSIVE `pt` is **pt-PT**, professionally human-localised from
English SLURP — human-translated, not machine-translated, but not natively-authored pt-BR.

---

## The ranked shortlist for #20

Ranked by the ticket's criteria: runs in llama.cpp · native pt-BR evaluation · small enough to be
invisible between sets · permissive licence. 🔊 flags audio.

### 1. `LiquidAI/d1-2B-GGUF` — the text baseline to beat

1.92B · LFM Open License v1.0 (free under $10M revenue) · Q4_K_M and Q8_0 GGUF · runs today on
`/v1/systemone` **after a llama.cpp bump to ≥ b11960**. Best calibration measured anywhere in this
field (**ECE 0.0116** on an independent 363-model board), best overall skill of the four d1 variants,
purpose-built for "routing and triage, intent and topic classification". **No pt-BR number** — its
Portuguese is a language-list claim. Test it first precisely because it is the cheapest thing to try
and the hardest to beat on calibration.

### 2. 🔊 `LiquidAI/d1-Omni-2B-GGUF` — the only real shot at collapsing #17 and #19

2.17B · same licence · BF16/F16/Q8_0 + mmproj, **no Q4** · same llama.cpp requirement. **This is the
only candidate in the field that takes audio directly into a typed decision inside llama.cpp**, with
no transcription hop and no second runtime. Weigh it knowing the audio tax is real and measured:
Speech-MASSIVE intents drop **85.2 → 63.4** heard versus written, and that figure is not broken out
by language. Benchmark it on real pt-BR voice notes against the #7 Whisper path before believing it
replaces anything. Slightly worse than d1-2B on text and calibration (ECE 0.0593).

### 3. `fabriciocarraro/Martelo-1` (+ `mradermacher/Martelo-1-GGUF`) — the native pt-BR entry

4.2B · **Apache-2.0** · Q4_K_M 2.8 GB · the only model in the sweep that is text-based, Apache-2.0,
evaluated on natively-authored Brazilian Portuguese, **and** has a GGUF. HateBR 89.1, ASSIN 2 RTE
93.6, and 82.9 on a 33-option DOU ministry task that beats a 27B. Two live risks: the decision
readout ships **only** Transformers and vLLM engines, so llama.cpp needs a logprob shim you write
yourself, and `calibration.json` was fitted on bf16/vLLM, not Q4. It is also **four days old** with
0 GGUF downloads and no third-party validation. High upside, highest integration cost.

**Also benchmark if cheap:**

- **`chaoliangUNSW/Jev-Style-0.8B-Decision-v3-GGUF`** — 0.8B, Q4_K_M **0.53 GB**, Apache-2.0, the
  best-documented quant parity work in the field (240/240 at every quant), board median 36 ms. Its pt
  0.88 is in-domain pt-PT on 100 rows, so it is a speed probe, not a pt-BR result. If a 0.53 GB model
  gets near the others on your labelled set, nothing else matters.
- **`LiquidAI/d1-omni-600M-GGUF`** — 587M, board median **10.9 ms**, the fastest thing here. Include
  it only as a floor: skill 11.75 against d1-2B's 34.39, ECE 0.1284, and its **audio was trained
  English-only by its own card's warning**.

**Explicitly not shortlisted, with reasons:** `saracura-ptbr-v0` (no GGUF; author says don't use its
confidence; beaten by TF-IDF on 2 of 7 tasks; benchmark self-published), `laya-pt-es-typed` and
`laya-pt-es-nli` (no GGUF, dormant since September, NLI is the wrong task),
`hertz-1` (CUDA-only Parakeet, mixed licences, 0 downloads, cascade not collapse), `Julia-2` (no
native GGUF path, no pt number), `Julia-1` (rank 361/363, ECE 0.4197), `Eikos-4B/27B` (no pt-BR eval,
stale, finance domain), `TS-moBERTo-150M` (translated PT, no latency figure, no GGUF), `serigy` pair
(admitted translation, 0 downloads, latency never measured), `elisaterumi` (no licence), `marimba` and
`Marimba-ONNX` (acoustic questions, not text intent), `ggml-org/Laya-GGUF` (English checkpoint).

---

## What we still don't know

Honest gaps. Several of these are things #20 is uniquely placed to settle, because nobody else has.

1. **Nobody has published a native pt-BR intent-routing number for any of these models.** Not one. The
   shortlist is ranked on proxies. #20's labelled 6-intent set would be, as far as this sweep can
   tell, the first such measurement in public.
2. **No AMD consumer/APU latency exists anywhere in this field.** Every figure is NVIDIA (H100, A100,
   RTX PRO 6000, RTX 5090, L4, DGX Spark), Apple (M5 Pro, M2 Pro, M1 Max), or a datacentre AMD MI325X.
   **Zero Strix Halo numbers, zero ROCm numbers, zero llama.cpp GGUF numbers for d1 on any hardware.**
   Every latency in this document is a floor from a different machine and usually a different runtime.
3. **The vendor-versus-board latency gap is unexplained and large.** Liquid AI reports 5.8 ms for one
   question on an H100; the independent board measures 94.7 ms median on an RTX PRO 6000. Roughly 16×.
   Until #20 measures on pharos, assume the harness dominates.
4. **Whether d1 actually loads and serves audio on pharos's ROCm/Vulkan build is untested.** The card
   claims b11960+ support; nobody has reported it working on Strix Halo. The upgrade itself is now
   known to be safe from the port issue, but it is still 1,100+ commits from the current HEAD.
5. **Portuguese accuracy per language inside d1's multilingual averages is unknowable from the cards.**
   Speech-MASSIVE "12 languages" at 63.4 heard could hide a Portuguese cell anywhere from 40 to 80.
6. **Whether llama.cpp's `/v1/systemone` handles the mmBERT-base variant** (needed if anyone wants to
   self-convert `laya-pt-es-typed` or `saracura-ptbr-v0` to GGUF). ggml-org's own build converted the
   ModernBERT checkpoint; third-party mmBERT GGUFs exist and apparently work, but I did not verify the
   endpoint path end to end.
7. **Martelo-1's training-data provenance.** "89.5% in Brazilian Portuguese" with no statement of
   whether that Portuguese is native or translated. Its eval is mostly native; its training might not
   be. Worth asking the author — he is responsive and the repo is days old.
8. **How much quantisation costs these models' calibration.** Three repos measured quant agreement
   (Mapika 95.08% at Q4_K_M, chaoliangUNSW 240/240, Eikos 4.5% flips at INT4) and the results differ
   wildly by model. For d1 and Martelo-1, nobody has measured it. Calibration fitted at bf16 does not
   transfer to Q4 for free — this is the most likely quiet failure in production.
9. **The label-count curve** — #18 correctly refused to inherit the ~4,000 figure, and nothing in this
   sweep supplies a better one. Still #20's to measure.
10. **Whether an audio-in decision model beats transcribe-then-route at all.** d1-Omni's own numbers
    say audio costs 5–22 points depending on task. The #7 Whisper path has its own error rate.
    Nobody has compared them on the same pt-BR data. That comparison is the real content of #19.

---

## Corrections to things already on the map

- **#5's llama.cpp port warning is wrong.** `b11804` post-dates PR #30159 by 283 commits; the port
  change is already deployed. The upgrade blocker described there does not exist. (Flagging only —
  #5 is the parent session's to edit.)
- **#18's `laya-pt-es-typed` figures all check out** — no correction needed. The one thing to add is
  that PT n=192, and PT `choice` (the routing primitive) is its weakest cell at 0.7656.
- **#18's calibration caveat is strongly reinforced**, and is now the single best-supported finding in
  the field. Three independent models ship with explicitly broken confidence: `laya-multilingual`
  ("ships uncalibrated", ECE 0.314), `saracura-ptbr-v0` (fitted temperature 13.05, "nenhuma resposta
  calibrada chega a 0,7"), `Julia-1` (ECE 0.4197, 18.66% of answers above 95% confidence). d1-2B at
  ECE 0.0116 is the conspicuous exception.
