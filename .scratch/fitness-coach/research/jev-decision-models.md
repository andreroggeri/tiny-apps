# Jev and self-hosted decision models as an intent router

Research for [#18](https://github.com/andreroggeri/tiny-apps/issues/18), feeding the intent-router decision in [#17](https://github.com/andreroggeri/tiny-apps/issues/17).
Researched 2026-12-03. Every claim below carries its source URL and is marked **[P]** primary (paper, repo, model card, official docs, released data artifact) or **[S]** secondary (blog, roundup, vendor marketing).

## Answer first

**No. The Jev family does not belong in the running for this router.**

Three facts decide it:

1. **The thing that works in Portuguese is not self-hosted, and the self-hosted things do not work in Portuguese zero-shot.** Hosted Jev scores 0.947 on Portuguese intent classification. The best self-hostable Jev-alikes score **0.731 and 0.728 on Portuguese as released** — not a router.
2. **The zero-shot premise collapses exactly where this app lives.** Those same self-hosted models reach 0.96+ on pt-BR — *after* fine-tuning on roughly 4,000 labels. "Works from zero examples" is true for the hosted API and false for everything you could run on pharos.
3. **The calibrated probability is real but is not a free threshold.** Jev's calibration is genuinely good (pooled Choice ECE 0.028). But an audit found a threshold picked by point estimate broke its own promise in **147 of 190 evaluations**, and a threshold calibrated on English held in only **8 of 51 locales**. You cannot calibrate in English and ship to pt-BR.

The counter-argument in the ticket is fair, and stronger than stated. See [section 7](#7-the-counter-argument-is-fair-and-understated).

---

## 1. What Jev actually is

Jev is a hosted commercial API from TypeSafe.AI. It takes a "state" plus typed questions and returns a typed answer — `Choice` (one of N options), `Score` (rubric position), `Noul` (probability a statement is true) — with no text generation.

- "Jev is TypeSafe's flagship model and the first System One model." Evaluates typed questions against a state, "No text generation, no parsing." **[P]** <https://docs.typesafe.ai/>
- Questions are evaluated in parallel against the same state: "Every question is evaluated in parallel and in isolation against the same state in one go." **[P]** <https://docs.typesafe.ai/>
- Pricing $0.042 per million input tokens, output free; 32k token limit for state plus longest question; version evaluated `jev-1.13.0`. **[P]** <https://arxiv.org/html/2609.37647v2>

### Architecture: unknown, and that is a primary-source finding

The independent benchmark paper states flatly: **"Jev's size, architecture and training data are not public."** **[P]** <https://arxiv.org/html/2609.37647v2>

TypeSafe describes a new architecture, a parallel sampler, and says the model is "neither small nor an LLM", but publishes no architecture, training data or reward details. **[S]** (vendor statements relayed via <https://en.wikipedia.org/wiki/Jev_(AI_model)> and third-party explainers). Claims that it is BERT-style, a decoder with constrained output, or built on an open-weight LLM are **speculation and could not be traced to any primary source**.

### RLCD: named, never defined

RLCD ("Reinforcement Learning for Calibrated Decisions") is a vendor label. I could not find a formal objective, loss function, or training description for it in any primary source.

- The arXiv benchmark paper **does not mention RLCD at all**. **[P]** <https://arxiv.org/html/2609.37647v2>
- TypeSafe's own docs do not mention RLCD on the introduction or confidence pages; the nearest is an "AI Primer" framed as "Why TypeSafe trains models for calibrated decisions instead of generated text." **[P]** <https://docs.typesafe.ai/>
- One evaluation notes the vendor "names RLCD by its goal of calibrated probabilities and gives no formal objective for it." **[S]**
- A claim that RLCD uses verifiable ground truth and proper scoring rules such as Brier comes from a third-party blog, not TypeSafe. **[S]** <https://lilting.ch/en/articles/typesafe-ai-jev-system-one-model>

**Treat RLCD as a marketing term with no published technical content.** Nothing about it can be relied on in a design.

---

## 2. Is the calibrated probability trustworthy enough to threshold on?

The calibration is real and good by the numbers, but **thresholding on it is not safe without per-locale, per-task validation data** — which is precisely what this app does not have on day one.

### The good numbers **[P]**

From <https://arxiv.org/html/2609.37647v2> (37 datasets, full evaluation splits, 346,009 requests, ECE over 15 equal-width bins):

| Metric | Value |
|---|---|
| Pooled ECE, Choice questions | **0.028** |
| CLINC150 ECE | 0.025 |
| Banking77 ECE | 0.087 |

For comparison on the same requests: Gemma-4-E4B's ECE was 0.243 (CLINC150) and 0.267 (Banking77) — an order of magnitude worse. A small instruct model's raw confidence is close to useless; Jev's is not. That part of the pitch holds up.

### The problems **[P]**

**TypeSafe itself does not call `confidence` a calibrated probability.** The docs page says it "describes how certain the answer is, but it isn't always the right number for your code to act on", measures how concentrated the distribution is rather than the probability the answer is correct, and is "one reasonable way to summarize a distribution, not the only one." No universal recommended threshold is given; the advice is "Start with conservative thresholds, test with your own data, and adjust as you observe results." **[P]** <https://docs.typesafe.ai/confidence.md>

Note also: **`Noul` returns no separate confidence** — only `Choice` and `Score` do. **[P]** same page.

**An audit paper is blunt about thresholds.** "Confidence Is Not a Promise: A Reference Audit of Typed Decision Models", Brom & Weigang, arXiv:2610.36311 v3 (2026-12-02), 51 pages, **preprint, not peer reviewed**:

- A threshold chosen by point estimate **broke the promise in 147 of 190 evaluations**.
- A threshold calibrated on English **held in only 8 of 51 locales**.
- "a probability of 0.9999 does not protect a decision from a single typo"; ordinary typing noise breaks a promise calibrated on clean text.
- Confidence separated right from wrong at AUROC 0.80–0.96 — useful, but not a guarantee.

<https://arxiv.org/html/2610.36311v3>

**What thresholding costs in coverage.** An independent reproducible benchmark fitted thresholds on a validation split and froze them before test: **[P]** <https://github.com/nibzard/decision-model-benchmark>

| Suite | Threshold | Coverage kept | Error on accepted |
|---|---|---|---|
| Banking77 | 0.96 | **51.2%** | 3.68% |
| CLINC150 | 0.62 | 88.3% | 6.65% (missed the 5% target) |
| NLU++ | none qualified | **0%** | — |

On a 77-way task, buying a 3.7% error rate means sending **half the traffic** to a fallback. That is the real shape of the trade. For a 6-intent set it would be far gentler — but nobody has published that number, and you would have to measure it yourself.

---

## 3. Verifiable accuracy, and resolving the conflicting numbers

The ticket flagged Banking77 cited as both 79.7% and 80.1%. Here is the full traceable picture — the numbers differ because **the setups differ**, not because anyone is lying.

| Source | Setup | Banking77 | CLINC150 | Mark |
|---|---|---|---|---|
| arXiv 2609.37647, full test split, one frozen template, `jev-1.13.0` | zero-shot | **79.7%** (ECE 0.087) | **89.5%** (ECE 0.025) | **[P]** |
| nibzard DMB expanded run, full Banking77 test (3,080), `jev-latest` | zero-shot | **79.2%** | **88.6%** | **[P]** |
| nibzard DMB pilot, 256 decisions, one item per intent, `jev 1.13` | zero-shot, tiny sample | 80.5% | — | **[P]** |
| nibzard DMB historical v3 | different protocol | 76.3% | — | **[P]** |
| simonmesmith, full 3,080 test, **24 BM25-retrieved examples in context** | **few-shot** | **92.40%** | — | **[P]** |

Sources: <https://arxiv.org/html/2609.37647v2> · <https://github.com/nibzard/decision-model-benchmark> · <https://github.com/simonmesmith/jev-banking77-experiment>

**I could not trace an 80.1% figure to any primary source.** The cluster of 79.2 / 79.7 / 80.5 is one number seen through three sample sizes.

**The most useful row is the last one.** Zero-shot Jev on Banking77 is ~79%. The *same model*, same test set, with 24 retrieved labelled examples in the prompt, is **92.4%** — within 1.26 points of a fine-tuned BERT (93.66%, Casanueva et al. 2020, cited not reproduced). The screening curve in that repo shows the climb: 0 examples 79.22% → 1 example 81.82% → 24 examples 90.26%. **[P]** <https://github.com/simonmesmith/jev-banking77-experiment>

That is a 13-point gain bought with a handful of labelled examples and no training. It is the clearest evidence here that **labelled examples, not the model, are what carry intent routing** — an argument for embeddings + k-NN as much as for anything else.

### Out-of-scope handling **[P]**

CLINC150 has an explicit out-of-scope option. Jev: in-scope accuracy 92.1%, and the explicit out-of-scope option "recovers 77.6% of out-of-scope requests at a precision of 94.1%." <https://arxiv.org/html/2609.37647v2>

So roughly **a fifth of out-of-scope messages leak into a real intent**. For #17's "none of the above should be rare" requirement, that is the number to beat.

### Where the paper says Jev gets worse **[P]**

Conclusion of arXiv 2609.37647: performance "drops sharply for low-resource languages, fine-grained or noisy label sets, legal judgments and rubric-based assessment of generated text." Banking77's "77 intents are known to be fine-grained and partly overlapping."

A small, well-separated intent set — which is what #17 should build — sits in Jev's *good* region, not its bad one. That cuts in favour of the whole approach, including the cheap alternatives.

---

## 4. Latency and footprint

**Hosted Jev** is fast: mean client-side latency **0.36 s** per request at 32 concurrent connections **[P]** <https://arxiv.org/html/2609.37647v2>. Independent: p50 **279–316 ms**, p95 416–570 ms **[P]** <https://github.com/nibzard/decision-model-benchmark> — faster than every hosted LLM tested there (next best p50 was 303–346 ms for gpt-oss-120b on Cerebras; most were 700 ms–5 s).

Cost is trivially small: the whole 37-dataset, 346,009-request evaluation cost **US$9.15** **[P]**; a full 3,080-message Banking77 run cost **US$0.4375** **[P]**.

**Self-hosted footprints** (all **[P]** from the respective model cards/READMEs, all SELF-REPORTED):

| Option | Size | Hardware | Latency |
|---|---|---|---|
| Laya multilingual (mmBERT-base, 322M) | ~647 MB | **CPU-only viable** | 32.8 ms on T4; **193–464 ms CPU** |
| Kev-0.8B (Qwen3.5-0.8B + LoRA) | ~3.8 GB resident | 4 GB GPU or Apple Silicon | not stated |
| jev-style 0.8B (Qwen3.5 fine-tune) | 0.53 GB Q4_K_M | CPU/MPS/CUDA | ~150–200 ms MLX M1 Max |
| jeff (GLiFormer-large) | not stated | L4 GPU recommended; README says its **8-core CPU deployment was slower and more expensive than hosted Jev** | 151 ms p50 on L4 |
| amithgc/local-jev (Qwen3.5-4B) | 9.32 GB disk, ~8.5 GB RAM | GPU recommended | 478 ms median on M4 Max |

Laya is the only one whose footprint is genuinely cheap next to a 12B model already resident — ~650 MB, CPU-only. **But see section 6: it is the one that scores 0.731 in Portuguese.**

---

## 5. Which self-hosted options are real, maintained, licensed

Verified 2026-12-03 first-hand via `gh api repos/...` **[P]**.

| Project | Stars | Licence | Last push | Verdict |
|---|---|---|---|---|
| [NandhaKishorM/laya](https://github.com/NandhaKishorM/laya) | 36,168 | Apache-2.0 | 2026-12-02 | **Real, actively maintained.** The serious one. |
| [jaredpalmer/kev](https://github.com/jaredpalmer/kev) | 10,222 | Apache-2.0 | 2026-12-03 | **Real, actively maintained.** |
| [featherless-ai/simple-jev](https://github.com/featherless-ai/simple-jev) | 661 | Apache-2.0 | 2026-11-11 | **Real, maintained, company-backed**, 7 contributors. A BYO-model harness, not a model. |
| [lawrence3699/jev-style](https://github.com/lawrence3699/jev-style) | 140 | Apache-2.0 | 2026-11-04 | Real, maintained, one person. On PyPI (1,548 downloads/month). |
| [logan-markewich/jeff](https://github.com/logan-markewich/jeff) | 322 | MIT | **2026-09-20** | **Abandoned** — entire history is 2 days, 9 commits. |
| [amithgc/local-jev](https://github.com/amithgc/local-jev) | 33 | MIT | **2026-09-21** | **Abandoned** — 2 commits total, a single code dump. Best write-up of the lot, though. |
| [ronitgupta138/Local-Jev](https://github.com/ronitgupta138/Local-Jev) | 11 | MIT | 2026-11-30 | **Avoid — see warning below.** |
| rupeshpoojary9/poorjev | 11 | MIT | 2026-09-21 | Abandoned. Wraps a DeBERTa NLI cross-encoder. |
| alanhuangyoo/OpenJev | 76 | Apache-2.0 | 2026-10-09 | Dormant. **README states "English only."** |

Every project states a licence; there were no unlicensed repos in the set.

### Corrections to the ticket's list

- **`local-jev` does not exist on PyPI** (HTTP 404). Three unrelated GitHub repos share the name; one publishes to crates.io (164 total downloads).
- **`jeff` on PyPI is an unrelated package** — a command-line licence-file generator. Do not `pip install jeff`.
- **`jeff` is not ~400M.** Its README says 400M; the actual model card for `knowledgator/gliformer-large-v1` says **575.6M**. **[P]** <https://huggingface.co/knowledgator/gliformer-large-v1>
- **"Featherless Simple Jev" is not a model.** It is a BYO-model harness that turns any HF causal LM into a classifier by reading next-token logits at prefill. Its README explicitly disclaims that its distributions "are not calibrated probabilities of correctness." It is the most honest project in the set — and what it does is *exactly* the cheap llama-server option already on #17's table.
- ⚠️ **`ronitgupta138/Local-Jev` runs no model at all.** Its source (`src/model.rs`, `src/engine.rs`) defaults to a "Zero-weight lexical-semantic heuristic engine": the "logits" are hand-tuned constants added for substring matches (+3.5 if the option string appears in the question, etc.) plus a hardcoded synonym list. Its own README's "1.0µs p50, 1,000,000+ decisions/second on CPU" is string-comparison speed, not inference. Flagged so nobody adopts it from a roundup.

### Licensing caveat worth knowing

`jev-style`'s 2B model card states its 334,739 training rows use **soft labels distilled from TypeSafe Jev 1.14 via its public API**. **[P]** <https://huggingface.co/chaoliangUNSW/Jev-Style-2B-Decision-v4>. Irrelevant for a personal homelab bot; relevant if this ever became anything else.

### Self-hosted accuracy vs hosted, on JevBench **[P]** (all SELF-REPORTED by the projects)

| Runner | JevBench public (231 items) |
|---|---|
| Hosted Jev 1.13.0 | 86.6% (cited, not re-run) |
| amithgc/local-jev with Qwen3.5-4B | **80.5%** |
| jev-style 2B v4 (self-run, Apple MPS) | **74.9%** (95% CI 68.9–80.0) |
| amithgc/local-jev with Qwen3-4B | 70.1% |
| amithgc/local-jev with DeBERTa NLI | 54.1% |

The ticket's "73.6%" could not be traced; 74.9% is the nearest published figure and is probably it under a different version. The 80.5 / 86.6 pair traces cleanly. **A self-hosted clone running a 4B model gives up ~6 points against the hosted API** — on an English benchmark.

---

## 6. Portuguese: the section that decides this

### Hosted Jev handles Portuguese well

**Recovered from the benchmark paper's released data artifact.** The paper's text, figures and appendices contain **no Portuguese datapoint at all** (Figure 5 plots 117 varieties with no labels), but the underlying JSON is published. I downloaded and verified it independently:

```
results/eval/belebele.json  ->  models: ["jev-1.13.0"], 122 subsets
  por_Latn: {n: 900, primary: 0.9567}   <- rank 8 of 122
  eng_Latn: {n: 900, primary: 0.9722}      median over all: 0.9106
```

| Dataset | Jev, Portuguese (`por_Latn`) | English | Median, all varieties | Qwen3.8-27B, Portuguese |
|---|---|---|---|---|
| Belebele (reading comp.) | **0.9567** (rank 8/122) | 0.9722 | 0.9106 | 0.9422 |
| SIB-200 (7-way topic) | **0.8971** (rank 49/205) | 0.8971 | 0.8775 | 0.8922 |

**[P]** <https://github.com/AppliedMachineLearning-Lab/jev-benchmarking> (MIT; data also at <https://doi.org/10.5281/zenodo.23039006>), verified by direct download 2026-12-03.

Three caveats, all load-bearing:

1. `por_Latn` is a single FLORES-200-lineage Portuguese variety. **There is no pt-BR/pt-PT split anywhere in the data** — `por_Latn` is the only Portuguese key in both files.
2. Neither task is intent routing. Portuguese ranking 8th of 122 says the tokenizer and representations are healthy, not that it routes bot intents.
3. **MASSIVE was deliberately not run.** The repo's `docs/datasets.md` lists `mteb/amazon_massive_intent (multilingual intent)` under "Optional, **not run**". MTOP and Multi-CLINC appear nowhere. CLINC150 was run English-only.

Note also that on Portuguese specifically, Jev's lead over an open 27B model is small (+1.5 and +0.5 points), much smaller than its aggregate lead.

### A direct Portuguese intent result does exist

From the audit paper — MASSIVE 1.1 **pt-PT**, 5 options per decision (gold intent + 4 distractors), 1,000 reporting items, `jev-1.13`: **[P]** <https://arxiv.org/html/2610.36311v3>

| Model | pt-PT accuracy |
|---|---|
| **Jev 1.13 (hosted)** | **0.947** (95% CI 0.931–0.959), macro-F1 0.945, ECE 0.020, Brier 0.082, AUROC 0.905 |
| **Laya multilingual, as released** | **0.731** (95% CI 0.703–0.758) |
| Laya multilingual, fine-tuned | 0.973 (95% CI 0.961–0.981) |

And an independent pt-BR replication on MASSIVE pt-BR, 20 options (chance 0.050): **[P]** <https://huggingface.co/Synth-NLP/kev-0.8b-intencao-ptbr-sintetico> (Apache-2.0, 5,405 real + 20,383 synthetic pt-BR rows, 25,788 total)

| Model | Unseen scenarios | Seen |
|---|---|---|
| Jev (hosted, reference) | 0.863 | 0.864 |
| Kev-4B + synthetic pt-BR | 0.867 | 0.933 |
| Kev-0.8B + synthetic pt-BR | 0.815 | 0.917 |
| Laya + synthetic pt-BR | 0.763 | 0.908 |
| **Kev-0.8B, no fine-tuning** | **0.728** | 0.672 |

Its own caveats: one seed; one task; MASSIVE's pt-BR is an LLM localisation from pt-PT, not native pt-BR.

### The pattern, stated plainly

**Hosted Jev in Portuguese: 0.947 / 0.863. Self-hostable Jev-alikes in Portuguese, as released: 0.731 and 0.728.**

The ~21-point gap is the whole story. The zero-shot, no-training-data property that made the Jev family interesting for this ticket **belongs to the hosted API**, which cannot run on pharos. The models that can run on pharos need labels — the audit paper puts it at **about 4,000 labelled utterances for Laya to reach Jev's accuracy on MASSIVE Portuguese**. **[P]** <https://arxiv.org/html/2610.36311v3>

### Supporting evidence on language support

- **No official TypeSafe list of supported languages exists.** The only primary statement found is a changelog entry for Jev 1.14 (2026-10-14): "Better multilingual support." No numbers. **[P]** <https://docs.typesafe.ai/changelog>
- **Laya's root checkpoint is English-only by construction** (ModernBERT-large). Its card says: "English only on root: Use `laya-multilingual` for anything outside English." The multilingual checkpoint is a *different, smaller* backbone (mmBERT-base, 322M). **Its card has no Portuguese row** — per-language results cover Arabic, Bengali, Azerbaijani, Hindi, Korean, Turkish, Swahili, Tamil, Amharic. Headline: MASSIVE macro-accuracy across 51 locales **0.366** at 20 options; 45 of 51 languages clear 3x random. **[P]** <https://huggingface.co/convaiinnovations/laya-multilingual>
- **Kev names non-English as explicitly out of scope** on its 0.8b card. **[P]** <https://huggingface.co/jaredpalmer/kev-0.8b>
- **jeff / GLiFormer, OpenJev, poorjev: English only**, stated on their own pages. **[P]**
- **jev-style is the only clone with multilingual evidence** — 19 training languages, 51 MASSIVE locales, macro accuracy 74.3% — but the languages are not named and a repo search for "Portuguese"/"pt-PT" returns zero hits. Its mix is 91% English, 7% Chinese. **Portuguese coverage: could not verify.** **[P]** <https://huggingface.co/chaoliangUNSW/Jev-Style-2B-Decision-v4>

### One genuinely pt-BR-native option, for the record

**JATOBÁ** — 169.1M params (20.1M trained), frozen `Itau-Unibanco/NorBERTo-base` encoder plus a decision head, same CHOICE/NOUL/SCORE primitives. MASSIVE pt-BR intent **0.785 top-1 at K=60**, 0.989 at K=2. English is near chance (0.329). **[P]** <https://huggingface.co/leoabreu288/jatoba-decision>

**Weights are CC BY-NC-SA 4.0 — non-commercial.** Fine for a personal bot, a dead end if this ever changed. Code is Apache-2.0. Hard 256-token context. No hardware or latency figures published.

It is the only decision-model-shaped thing built for Brazilian Portuguese, and 0.785 on a 60-way task is not embarrassing. But it is one person's model card with no independent evaluation, and a 6-intent set would be a completely different operating point from K=60.

---

## 7. The counter-argument is fair, and understated

> *With solid labelled data for a fixed task, a small trained local model beats Jev on accuracy and cost; Jev's edge is when the rules change and there is no data to retrain.*

**Fair, and the evidence is stronger than the claim.**

Supporting it:

- Fine-tuned BERT 93.66% vs zero-shot Jev 79.7% on Banking77 — a **14-point** gap. **[P]**
- Fine-tuned Laya 0.973 vs Jev 0.947 on pt-PT; fine-tuned Kev-4B 0.867 vs Jev 0.863 on pt-BR. Small trained models **match or beat the hosted API once trained**. **[P]**
- The training is cheap: 32–43 s on one GPU for Laya; Laya can adapt on 300 answers in 34 s on 8 CPU threads with 6.4 GB RAM, no GPU. **[P]**
- The data requirement is modest: ~4,000 labels for pt-PT parity; 250–8,000 across four other domains. **[P]**

Qualifying it:

- Fine-tuned checkpoints are **more fragile**. The audit found fine-tuned Laya loses 2.4–5.7 points under typo/mixed noise and breaks its confidence promise in 11 of 12 noisy conditions, while Jev's ECE stays 0.009–0.030 across all 51 locales. **[P]** For two people typing on phones in Portuguese, that fragility is not hypothetical.
- You can recover much of the zero-shot gap **without training at all**: 0 examples 79.22% → 24 retrieved examples 90.26% on Banking77. **[P]** That is retrieval over labelled examples — the k-NN option already on #17's list — not fine-tuning.

### Which case is this app in?

**Day one.** Two users, zero labels, pt-BR, a small intent set. The counter-argument says a trained model needs data this app does not have — so this *looks* like Jev's case. **It is not**, because the zero-shot property does not survive self-hosting into Portuguese: 0.731 / 0.728 is not a router. Meanwhile every published number here is on 20-, 60-, 77- or 151-way label sets. #17's intent set is maybe six well-separated classes. **Nothing in this research shows that a 6-way pt-BR intent decision is hard for a 12B instruct model with constrained single-token output** — and that costs zero new processes.

**A year in.** Two users on a logging bot generate labelled traffic continuously, and every routed message is a free label once its handler succeeds. By then there is far more than the ~4,000 examples the audit says a small model needs. The "if the rules change" escape hatch does not apply either: the intent set of a fitness bot is stable — a `set_log` is still a `set_log` next year.

**Both horizons favour the cheap options.** Day one on constrained decoding from the model already loaded, growing into embeddings + k-NN over accumulated real examples (worth ~11 points by the Banking77 retrieval curve), and only then a trained classifier if the numbers demand it. At no point does a second resident model with no Portuguese evidence earn its place against the repo's one-process rule.

---

## 8. What we still don't know

Honest gaps. None is resolvable from published sources today.

1. **How anything performs on a ~6-intent pt-BR set.** Every number in this document is from 5-, 7-, 20-, 60-, 77-, 122- or 151-way tasks. The operating point #17 actually needs is unmeasured everywhere. **This is the biggest gap**, and it is cheap to close in-house with ~50 hand-labelled messages.
2. **How `gemma-3-12b-it` does at constrained single-token classification in pt-BR.** Not benchmarked anywhere I could find. The paper's Gemma comparison used `Gemma-4-E4B`, a different and newer model, zero-shot with option probabilities — 0.683 on CLINC150, ECE 0.243. Suggestive of weak raw calibration, but says nothing directly about the 12B model on pharos on a 6-way task.
3. **Jev's architecture, parameter count, and what RLCD actually optimises.** Not public; the benchmark paper says so explicitly.
4. **Whether `jev-style` covers Portuguese.** 19 training languages, never enumerated; zero repo hits for "Portuguese"/"pt-PT". Unverified either way.
5. **pt-BR vs pt-PT.** No source distinguishes them for any model, and MASSIVE's pt-BR is itself an LLM localisation from pt-PT. Real Brazilian gym slang ("acabei", "tá ocupada", "fiz 3x12") is outside every dataset here.
6. **Laya's Banking77 figures are internally ambiguous** — a quoted 0.425 for a released checkpoint versus 87.5% attributed on the card to "the newer engine with a 4B reader". Different configurations, not cleanly separable from the card. Treat Laya's high-cardinality behaviour as unresolved.
7. **Replication depth.** The nibzard benchmark is mostly one repeat per item; the Synth-NLP pt-BR result is one seed; all three arXiv papers are **preprints with no peer review**. The benchmark paper's authors (Univ. Bonn / Lamarr-Institute / Fraunhofer IAIS) are at least verifiably not TypeSafe employees. **[P]**
8. **Latency of any of these on pharos specifically**, contending with a resident 12B model for RAM and CPU. All self-hosted latency figures above come from M-series Macs, T4s, L4s and A100s on otherwise idle machines.
9. **The ticket's "80.1%" and "73.6%".** Could not be traced to any primary source. Nearest traceable: 79.7% / 79.2% / 80.5%, and 74.9%.

---

## Sources

**Primary — papers (all arXiv preprints, none peer reviewed)**

- Deußer, Ramamurthy, Sparrenberg, Sifa — "Evaluating and Benchmarking the System One Model Jev", arXiv:2609.37647 (v1 2026-09-29, v2 2026-10-29). Univ. Bonn / Lamarr-Institute / Fraunhofer IAIS; no TypeSafe affiliation. <https://arxiv.org/html/2609.37647v2>
- Released data artifacts for the above: <https://github.com/AppliedMachineLearning-Lab/jev-benchmarking> (MIT) and <https://doi.org/10.5281/zenodo.23039006>
- Brom & Weigang — "Confidence Is Not a Promise: A Reference Audit of Typed Decision Models", arXiv:2610.36311 v3 (2026-12-02). <https://arxiv.org/html/2610.36311v3>
- Ling, Xue, Ye — "Jev in the Wild", arXiv:2609.30216 (2026-09-24) — ecosystem study of 2,170 GitHub projects; no architecture, benchmark or language content. <https://arxiv.org/abs/2609.30216>

**Primary — official docs**

- <https://docs.typesafe.ai/> · <https://docs.typesafe.ai/confidence.md> · <https://docs.typesafe.ai/changelog>

**Primary — independent benchmarks**

- <https://github.com/nibzard/decision-model-benchmark> (reproducible: pinned checksums, run manifests; no licence stated for the repo itself)
- <https://github.com/simonmesmith/jev-banking77-experiment> (no licence stated; README discloses it was written by an LLM)

**Primary — model cards and repos**

- <https://huggingface.co/convaiinnovations/laya-multilingual> · <https://github.com/NandhaKishorM/laya>
- <https://huggingface.co/jaredpalmer/kev-0.8b> · <https://github.com/jaredpalmer/kev>
- <https://huggingface.co/Synth-NLP/kev-0.8b-intencao-ptbr-sintetico>
- <https://huggingface.co/leoabreu288/jatoba-decision>
- <https://huggingface.co/chaoliangUNSW/Jev-Style-2B-Decision-v4> · <https://github.com/lawrence3699/jev-style>
- <https://huggingface.co/knowledgator/gliformer-large-v1> · <https://github.com/logan-markewich/jeff>
- <https://github.com/featherless-ai/simple-jev> · <https://github.com/alanhuangyoo/OpenJev> · <https://github.com/amithgc/local-jev> · <https://github.com/ronitgupta138/Local-Jev> · <https://github.com/rupeshpoojary9/poorjev>
- Repo stars, licences and push dates verified 2026-12-03 via the GitHub API.

**Secondary — read but not relied on for any number**

- <https://en.wikipedia.org/wiki/Jev_(AI_model)> · <https://lilting.ch/en/articles/typesafe-ai-jev-system-one-model> · <https://www.firecrawl.dev/blog/what-is-jev> · <https://www.truefoundry.com/blog/typesafe-ai-jev> · <https://github.com/heyjunpenn/awesome-jev> (catalog; its star counts are stale and its own project count is internally inconsistent — 997 vs 896)

<sub>Researched by Claude, an AI agent, on André's behalf for issue #18. Scope: establish whether the Jev family belongs in the running. The router choice belongs to #17.</sub>
