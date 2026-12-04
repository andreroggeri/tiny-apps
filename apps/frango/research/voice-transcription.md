# Transcribing pt-BR voice notes from Telegram

Research for [#7](https://github.com/andreroggeri/tiny-apps/issues/7), a sub-ticket of the
fitness-coach map ([#5](https://github.com/andreroggeri/tiny-apps/issues/5)).

**Researched:** 2026-12-03. Every claim below carries the URL it came from. Where a number is
*derived* rather than quoted, it says so.

## The shape of the problem

- Utterances are 2–8 seconds, shouted between sets, in Brazilian Portuguese.
- They carry numbers that must come out exactly: *"20 kg, 12 repetições, sobrou duas"*.
- **A wrong number is worse than a failed transcription.** This is the constraint that decides
  everything below — it is an argument for a confirmation step, not for a better model.
- Latency matters: this is mid-workout, not a batch job.
- Audio arrives from Telegram as OGG/Opus.
- Local inference shares `pharos` with `llama-server` running `gemma-3-12b-it`
  (per the map's note on `apps/meal-coach` talking to `pharos.lan:8080`).
- Map constraint 1 already says the bot must stay usable when pharos is down or slow. Voice is
  "preferred front door", never the only door — so a transcription outage is a degradation, not an
  outage.

---

## 1. whisper.cpp

### Current state

Active and moving fast. The repo lives at `ggml-org/whisper.cpp` (not `ggerganov/` any more).

| Release | Date |
| --- | --- |
| v1.9.6 | 2026-11-23 |
| v1.9.5 | 2026-10-06 |
| v1.9.4 | 2026-09-11 |
| v1.9.3 | 2026-08-20 |
| v1.9.2 | 2026-08-04 |
| v1.9.1 | 2026-06-19 |
| v1.9.0 | 2026-06-17 |
| v1.8.0 | 2025-09-30 |

Source: `gh api repos/ggml-org/whisper.cpp/releases` —
<https://github.com/ggml-org/whisper.cpp/releases>

Notable for us:

- **v1.9.0 (2026-06-17) added NVIDIA Parakeet support** — "parakeet : add support for NVIDIA
  Parakeet" (PR #3735), plus Ruby bindings for it (PR #3885).
  <https://github.com/ggml-org/whisper.cpp/releases/tag/v1.9.0>
  So whisper.cpp is no longer Whisper-only. (There is no `docs/parakeet.md` in the repo and the
  README does not mention Parakeet — the feature is newer than the docs.)
- **v1.8.0 (2025-09-30)** turned flash attention on by default.
  <https://github.com/ggml-org/whisper.cpp/releases/tag/v1.8.0>
- VAD is supported: `--vad` plus a separate VAD model. The README says it "reduces the amount of
  audio data that needs to be processed by whisper and can significantly speed up the transcription
  process." <https://github.com/ggml-org/whisper.cpp/blob/master/README.md>
- Integer quantization of ggml models is supported: "Quantized models require less memory and disk
  space and depending on the hardware can be processed more efficiently." (same README)

### Memory by model size

From the README's "Memory usage" table
(<https://github.com/ggml-org/whisper.cpp/blob/master/README.md>):

| Model | Disk | Mem |
| --- | --- | --- |
| tiny | 75 MiB | ~273 MB |
| base | 142 MiB | ~388 MB |
| small | 466 MiB | ~852 MB |
| medium | 1.5 GiB | ~2.1 GB |
| large | 2.9 GiB | ~3.9 GB |

`large-v3-turbo` is downloadable alongside these but is not in the memory table.

### pt-BR accuracy by model size

**No primary source gives per-language WER by Whisper model size.** The `openai/whisper-large-v3`
model card gives only aggregate numbers (Open ASR Leaderboard mean WER 7.44) and says "Our full
evaluation results are presented in" the paper — it does not break down by language, and never
names Portuguese. <https://huggingface.co/openai/whisper-large-v3>

What we do have is third-party-but-reproducible: the **Open ASR Leaderboard** paper
(arXiv:2510.06961v4, stamped 30 Mar 2026, figures as of 27 Mar 2026) has a multilingual track whose
Portuguese column is directly relevant. Datasets: CoVoST-2, FLEURS and MLS.
<https://arxiv.org/html/2510.06961v4>

| Model | Open weights | **PT WER** |
| --- | --- | --- |
| ElevenLabs Scribe v2 | no | **2.83** |
| AssemblyAI Universal 3 Pro | no | 3.63 |
| Mistral Voxtral Small 24B | yes | 4.40 |
| **OpenAI Whisper large-v3** | yes | **4.96** |
| Speechmatics Enhanced | no | 4.97 |
| Microsoft Phi-4 Multimodal Instruct | yes | 5.12 |
| Meta Omnilingual ASR LLM 7B v2 | yes | 5.18 |
| Cohere Labs Transcribe | yes | 5.60 |
| NVIDIA Parakeet TDT 0.6B v3 | yes | 6.16 |
| Qwen3 ASR 1.7B | yes | 6.29 |
| NVIDIA Canary 1B v2 | yes | 6.33 |
| Meta Omnilingual ASR LLM 7B | yes | 6.36 |
| Meta Omnilingual ASR CTC 7B v2 | yes | 6.57 |

Only `large-v3` appears. **Nothing authoritative exists for tiny/base/small/medium on pt-BR**, and
the gap between large and small on a non-English language is historically much wider than on
English. Treat "use a small model to go fast" as unvalidated for Portuguese until measured.

### Latency on CPU

whisper.cpp publishes no CPU latency table — the README points at `whisper-bench` and an external
issue instead, and its only quantified claims are about Core ML and integrated graphics.

The one usable primary CPU benchmark is faster-whisper's README, which times whisper.cpp on an
Intel Core i7-12700K, 8 threads, 13 minutes of audio, beam size 5:
<https://github.com/SYSTRAN/faster-whisper/blob/master/README.md>

| Implementation | Precision | Time | RAM |
| --- | --- | --- | --- |
| openai/whisper | fp32 | 6m58s | 2335 MB |
| **whisper.cpp** | fp32 | **2m05s** | **1049 MB** |
| whisper.cpp (OpenVINO) | fp32 | 1m45s | 1642 MB |
| faster-whisper | fp32 | 2m37s | 2257 MB |
| faster-whisper | int8 | 1m42s | 1477 MB |
| faster-whisper (batch 8) | int8 | 51s | 3608 MB |

**The 30-second window is the latency story, not the clip length.** The Whisper model card states
"Whisper has a receptive field of 30-seconds"
(<https://huggingface.co/openai/whisper-large-v3>) — a 3-second clip costs roughly the same encoder
pass as a 30-second one.

*Derived, not measured:* 13 min ÷ 30 s = 26 windows; 125 s ÷ 26 ≈ **4.8 s per window for `small`
on an i7-12700K**. So a single gym utterance would land around 5 s with `small`, ~1–2 s with
`base`, under 1 s with `tiny` — all on a desktop-class CPU with 8 threads free, which pharos may
not have while `llama-server` holds a 12B model.

The lever that actually fixes this: `-ac N, --audio-ctx N [0] audio context size (0 - all)` in
`whisper-cli`. Shrinking the audio context for known-short clips cuts the encoder cost directly.
<https://github.com/ggml-org/whisper.cpp/blob/master/examples/cli/README.md>
Also `--vad` to trim silence before the encoder.

### Server mode — yes, and it fits beside llama-server

`whisper-server` is shipped as an example: "HTTP transcription server with OAI-like API."
<https://github.com/ggml-org/whisper.cpp/blob/master/examples/server/README.md>

- `POST /inference`, multipart form with `file`, `temperature`, `temperature_inc`, `prompt`,
  `carry_initial_prompt`, `response_format`. Path configurable via `--inference-path`.
- `POST /load` to swap the model at runtime (`model` = path to a model file).
- `--host 127.0.0.1` (also accepts a unix socket path ending `.sock`), `--port 8080`,
  `--request-path` prefix, `--public` for static files.
- `-ng/--no-gpu` — so it can be pinned to CPU and left out of llama-server's way.
- `--convert` — "requires ffmpeg on the server".
- Same VAD flags as the CLI (`--vad`, `-vm`, `-vt`, …) and the same decode flags
  (`-l/--language`, `--prompt`, `-ac`, `-bs`, `-nth`).

Port 8080 is llama-server's on `pharos.lan` per the map, so `whisper-server` needs a different port
or the unix-socket option. The server README itself warns: do not run it as root, sandbox it,
validate inputs — "since it accepts file uploads and uses ffmpeg."

**Grammar-constrained decoding exists**, which is unusual and directly relevant to the numbers
problem:

```
--grammar GRAMMAR              [       ] GBNF grammar to guide decoding
--grammar-rule RULE            [       ] top-level GBNF grammar rule name
--grammar-penalty N            [100.0  ] scales down logits of nongrammar tokens
```

<https://github.com/ggml-org/whisper.cpp/blob/master/examples/cli/README.md>
These are CLI flags; they are **not** exposed as `/inference` form fields in the server README, so
grammar-constrained decoding over HTTP looks unavailable without patching. Worth verifying against
the source before counting on it.

---

## 2. faster-whisper, WhisperX, newer open models

### faster-whisper

A reimplementation on CTranslate2, "a fast inference engine for Transformer models". Claims up to
4x faster than openai/whisper at the same accuracy with less memory.
<https://github.com/SYSTRAN/faster-whisper/blob/master/README.md>

On **CPU** (the table above) it is not faster than whisper.cpp unbatched at fp32 — 2m37s vs 2m05s.
int8 brings it to 1m42s at 1477 MB; batching helps but costs RAM. For single short utterances
batching is irrelevant. Its real edge is GPU, where it is dramatically ahead.

Audio decoding is via PyAV, which bundles FFmpeg, so **no separate ffmpeg install and no conversion
step** — a genuine operational advantage over whisper.cpp for OGG/Opus. No built-in server; the
README points at third-party wrappers (`speaches`, an OpenAI-compatible server, and
`Whisper-FastAPI`).

Verdict for this use: **not materially better than whisper.cpp on CPU**, and it drags in Python.
Worth it only if pharos has a GPU.

### WhisperX

Adds word-level timestamps via wav2vec2 forced alignment, speaker diarization via pyannote, VAD
preprocessing and batched inference. Claims 70x realtime with large-v2 batched; under 8 GB VRAM
with the faster-whisper backend. <https://github.com/m-bain/whisperX/blob/main/README.md>

Wrong tool here:

- It is built for long-form audio — its own citation is titled "Time-Accurate Speech Transcription
  of **Long-Form** Audio". The README does not discuss short utterances.
- Its value (word timestamps, diarization) is worth nothing for a 4-second single-speaker clip.
- A GPU is recommended; the README gives no CPU speed figures.
- Alignment models are language-specific; the README names defaults for en/fr/de/es/it and
  "many other languages" via Hugging Face. **Portuguese is not named on the page.**

**Skip it.**

### Newer open models

- **Mistral Voxtral Mini 3B** (`mistralai/Voxtral-Mini-3B-2507`, Apache-2.0). Portuguese is in its
  8 supported languages. Also does audio Q&A, summarisation and **function-calling directly from
  voice**, with a 32k context and automatic language detection.
  "Running Voxtral-Mini-3B-2507 on GPU requires ~9.5 GB of GPU RAM in bf16 or fp16."
  Served via vLLM (≥0.10.0) or transformers (≥4.54.0). Mean WER 7.05 on the Open ASR Leaderboard.
  <https://huggingface.co/mistralai/Voxtral-Mini-3B-2507>
  **Voxtral Small 24B** is the best open model on pt (4.40 WER) but is far too big to sit next to a
  12B LLM on a homelab box.
  The function-calling-from-voice angle is interesting against the map's intent-router ticket, but
  it is a second model to host, and constraint 2 says the rule engine picks numbers, not the model.

- **NVIDIA Parakeet TDT 0.6B v3** (CC-BY-4.0, 600M params, FastConformer-TDT). 25 European
  languages including Portuguese. **Its own card reports Portuguese WER 4.76 (FLEURS), 7.50 (MLS),
  3.96 (CoVoST)** — better than its Open ASR Leaderboard aggregate of 6.16 suggests.
  "At least 2GB RAM for model to load." Input: 16 kHz, mono, `.wav`/`.flac`.
  <https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3>
  **Critical caveat, from the card itself:** its Portuguese training data is *European* Portuguese
  while most benchmarks use *Brazilian* Portuguese. For a Brazilian user this is a real risk, and
  the published pt numbers may not transfer.
  Relevance: **whisper.cpp v1.9.0 can run Parakeet**, so this is reachable without a second
  runtime.

- **NVIDIA Nemotron 3.5 ASR Streaming 0.6B** (`nvidia/nemotron-3.5-asr-streaming-0.6b`,
  OpenMDW-1.1, released 2026-06-04). Cache-aware streaming FastConformer-RNNT, 600M params,
  40 language-locales; **pt-BR is explicitly in its "transcription-ready" tier** (alongside pt-PT)
  — unlike Parakeet, it is not a European-Portuguese-only story.
  FLEURS Portuguese WER by chunk size: 6.29 (80 ms) → 5.48 (1.12 s) with LangID; 6.41 → 5.47 with
  auto-detect. Input: wav, mono. Benchmarked on an H100; microarchitectures listed are all NVIDIA
  GPUs, runtime is NeMo 26.06. <https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b>
  **This is a GPU/NeMo deployment** — heavy for this app unless pharos already has an NVIDIA card.

- Also present on the leaderboard and worth knowing about: Qwen3 ASR 1.7B (6.29 pt),
  Meta Omnilingual ASR, Cohere Labs Transcribe, NVIDIA Canary 1B v2.

**Bottom line:** nothing open beats Whisper large-v3 on pt-BR by enough to justify a second
runtime, *except* Voxtral Small 24B, which does not fit. The interesting local option is Parakeet
inside whisper.cpp — same server, same ops — but its European-Portuguese training data is a real
unknown for this user.

---

## 3. Hosted options

All prices quoted from the vendor's own pricing page, fetched 2026-12-03.

| Provider | Model | Price | Per hour | Notes |
| --- | --- | --- | --- | --- |
| **OpenAI** | `gpt-transcribe` | **$0.0045/min** | $0.27 | current recommended model; streaming; `keywords` param |
| OpenAI | `gpt-4o-transcribe` | $0.006/min | $0.36 | **deprecated, shutdown 2027-02-26** |
| OpenAI | `gpt-4o-mini-transcribe` | $0.003/min | $0.18 | **deprecated, shutdown 2027-02-26** |
| OpenAI | `whisper-1` | $0.006/min | $0.36 | **deprecated, shutdown 2027-02-26** |
| OpenAI | `gpt-live-transcribe` | $0.017/min | $1.02 | realtime |
| **Groq** | `whisper-large-v3-turbo` | ~$0.00067/min | **$0.04** | 216x realtime, 12% WER (English-ish) |
| Groq | `whisper-large-v3` | ~$0.00185/min | $0.111 | 189x realtime, 10.3% WER |
| **Deepgram** | Nova-3 Multilingual (pre-recorded) | **$0.0052/min** | $0.31 | promo; was $0.0092 streaming |
| Deepgram | Nova-3 Multilingual (streaming) | $0.0058/min | $0.35 | |
| Deepgram | Nova-3 Monolingual (pre-recorded) | $0.0043/min | $0.26 | pt-BR available as a monolingual code |
| Deepgram | Whisper Large (pre-recorded) | $0.0048/min | $0.29 | |
| **ElevenLabs** | Scribe v3 (batch) | ~$0.0033/min | **$0.20** | +$0.050/h for keyterm prompting |
| ElevenLabs | Scribe v3 Live | ~$0.0037/min | $0.22 | |

Sources: <https://developers.openai.com/api/docs/pricing> ·
<https://console.groq.com/docs/speech-to-text> · <https://deepgram.com/pricing> ·
<https://elevenlabs.io/pricing/api>

**Groq is an order of magnitude cheaper than everyone else.** At $0.04/hour, a year of heavy gym
use (say 300 workouts x 30 utterances x 5 s = 12.5 hours) costs **$0.50**. Even OpenAI's
$0.27/hour comes to ~$3.40/year. **Cost is not a real input to this decision.** Groq bills a 10 s
minimum per request, which matters not at all at these prices.

### Stated pt-BR quality

Nobody publishes an absolute Portuguese WER on their own site. What exists:

- **ElevenLabs Scribe**: Portuguese listed as "Portuguese (por)" and placed in the
  **"Excellent (≤ 5% WER)"** tier — but that breakdown is **for Scribe v2 only**, not v3. Scribe v3
  claims "27% fewer word errors than Scribe v2 on FLEURS". pt-BR is not broken out from pt.
  <https://elevenlabs.io/docs/capabilities/speech-to-text>
  Independently, the Open ASR Leaderboard paper puts Scribe v2 at **2.83 pt WER — best of anything
  measured**, open or closed. <https://arxiv.org/html/2510.06961v4>
- **Deepgram**: pt, pt-BR and pt-PT are supported codes on Nova-3 (monolingual), Nova-2, enhanced
  and base; Nova-3 Multilingual and `flux-general-multi` include `pt`.
  <https://developers.deepgram.com/docs/models-languages-overview>
  Their blog reports only *relative* improvements (≈34% batch / ≈21% streaming mean WER reduction
  in the Feb 2026 retrain; 24.35% relative streaming improvement for Portuguese in an earlier
  release). No absolute figure.
- **Groq**: calls both Whisper models "Multilingual" and never mentions Portuguese. The 10.3% /
  12% WER figures in its table are not labelled by language.
  <https://console.groq.com/docs/speech-to-text>
- **OpenAI**: `gpt-transcribe`'s page gives no language list at all, only that it supports
  "multiple language hints". <https://developers.openai.com/api/docs/models/gpt-transcribe.md>

### Latency

No vendor publishes an end-to-end latency figure for a short clip. The closest:

- Groq: "Real-time Speed Factor" 216 (turbo) / 189 (large-v3), undefined on the page. *Derived:*
  a 5 s clip ≈ 23 ms of compute on turbo. Network round-trip from Brazil will dominate entirely.
- OpenAI `gpt-transcribe` supports `stream=true`, emitting `transcript.text.delta` then
  `transcript.text.done`. Irrelevant for a 4-second clip — just take the final text.
  <https://developers.openai.com/api/docs/guides/speech-to-text>
- Deepgram gives no numeric latency; describes Flux STT as "ultra-low latency optimized for voice
  agent pipelines" and says "All non-Whisper models will return results faster".
- ElevenLabs states no latency figure.

**For any hosted option, the wall-clock budget is round-trip network from Brazil plus a few tens of
milliseconds.** That is almost certainly faster than whisper.cpp `small` on a CPU shared with a 12B
model — which inverts the usual "local is faster" intuition and is the single most surprising
finding here.

---

## 4. OGG/Opus conversion, per option

Telegram's own docs: voice messages "must be in an .OGG file encoded with OPUS, or in .MP3 format,
or in .M4A format", and `InlineQueryResultVoice` is "a link to a voice recording in an .OGG
container encoded with OPUS". Bots can send voice messages up to 50 MB.
<https://core.telegram.org/bots/api#sendvoice> — the `Voice` object carries `file_id`, `duration`,
`mime_type` and `file_size`. <https://core.telegram.org/bots/api#voice>

| Option | Accepts OGG/Opus? | What's needed |
| --- | --- | --- |
| **whisper.cpp** | **No, not by default** | see below |
| faster-whisper | Yes | PyAV bundles FFmpeg; no separate install, no conversion step |
| Parakeet v3 | No | card says `.wav`/`.flac`, 16 kHz mono — convert |
| Nemotron 3.5 ASR | No | card says wav, mono — convert |
| OpenAI | Yes | `flac, mp3, mp4, mpeg, mpga, m4a, ogg, wav, webm`, files up to 25 MB |
| Groq | Yes | same list incl. `ogg`; 25 MB free / 100 MB dev tier; "For lower latency… convert files to wav"; models "downsample audio to 16KHz mono before transcribing" anyway |
| Deepgram | Yes (probably) | lists both "Ogg" and "Opus" among 100+ formats, but not the combination explicitly — test a real Telegram file |
| ElevenLabs | Yes | explicitly lists both OGG and Opus; files up to 5 GB |

### The whisper.cpp Opus trap — worth knowing before you build

`examples/cli/README.md` advertises "supported audio formats: flac, mp3, ogg, wav". **The `ogg`
there is Ogg Vorbis, not Ogg Opus.** The source confirms it: `examples/common-whisper.cpp` enables
`stb_vorbis.c` ("Enables Vorbis decoding") behind miniaudio, and only falls through to ffmpeg when
compiled with `WHISPER_COMMON_FFMPEG`:

```c
// first try miniaudio. if it fails (or skipped) - try ffmpeg
...
#if defined(WHISPER_COMMON_FFMPEG)
```

<https://github.com/ggml-org/whisper.cpp/blob/master/examples/common-whisper.cpp>

The main README agrees: "Some of the examples also can use FFmpeg for decoding and broader format
support. To enable that, build with `WHISPER_COMMON_FFMPEG`."
<https://github.com/ggml-org/whisper.cpp/blob/master/README.md>

So with whisper.cpp there are exactly three routes, and the third is the one to take:

1. Build with `-D WHISPER_COMMON_FFMPEG=yes` and run `whisper-server --convert` (which "requires
   ffmpeg on the server").
2. Hand it a non-Opus file.
3. **Convert in the Go app before the call** — `ffmpeg -i voice.ogg -ar 16000 -ac 1 -c:a pcm_s16le
   out.wav`, the exact command the README gives. Costs milliseconds on a 5-second file.

Route 3 is right regardless of provider: it is one `ffmpeg` call, it normalises to the 16 kHz mono
every engine wants anyway, it removes a build flag from the deployment story, and it keeps the
untrusted-file-upload surface the server README warns about out of the transcriber.

---

## 5. Numbers and gym vocabulary — a correction pass is needed regardless

**Short answer: yes, you need a correction/confirmation pass. No provider solves this.** Every
vocabulary-biasing feature below is described by its own vendor as a *hint*.

Nobody publishes numeric-accuracy figures for pt-BR — not a single source found addresses number
formatting. OpenAI's own speech-to-text guide "doesn't address number formatting or recognition
specifically".

What each option offers, and how firmly:

- **OpenAI `gpt-transcribe`**: a `keywords` parameter — "Use `keywords` for literal terms you
  expect to hear" — immediately qualified: **"Keywords are hints, not required output."** Also
  `languages` (plural; replaces `language`, don't send both) and `prompt` for unstructured context.
  <https://developers.openai.com/api/docs/guides/speech-to-text>
  For the deprecated `whisper-1` the advice is to pass spellings in the prompt "or post-process the
  transcript with a text model" — i.e. OpenAI's own documented answer is a correction pass.
- **OpenAI's Whisper prompting guide** is blunt about the limits: these techniques "are not
  especially reliable, but can be useful in some situations"; prompts cap at 224 tokens and only
  the **last** 224 are used, earlier text silently ignored; Whisper follows the *style* of a prompt,
  not instructions in it. <https://developers.openai.com/cookbook/examples/whisper_prompting_guide>
- **Groq**: `prompt` is "limited to 224 tokens" and "only guide[s] style and context, not specific
  actions". Recommends ISO-639-1 `language` to improve "accuracy and latency" — **always send
  `pt`**, never let it auto-detect. <https://console.groq.com/docs/speech-to-text>
- **ElevenLabs**: the strongest feature here — **keyterm prompting**, up to 1,000 keyterms of 50
  chars each in batch (100 terms / 1,000 chars realtime), plus a keyterm library of up to 10,000
  terms for Scribe v3 Live. Costs $0.050/hour extra.
  <https://elevenlabs.io/docs/capabilities/speech-to-text>
  A gym-vocabulary keyterm list (*supino, agachamento, rosca direta, leg press, crucifixo, repetições,
  séries, halteres, barra, anilha…*) is a real fit for this.
- **Deepgram**: keyterm prompting, now multilingual.
- **whisper.cpp**: `--prompt` (initial prompt, max `n_text_ctx/2` tokens) and `--carry-initial-prompt`
  — both available over HTTP as `prompt` / `carry_initial_prompt` form fields. Plus GBNF grammar
  flags on the CLI, which in principle could *force* output into a `<número> kg, <número>
  repetições` shape — the strongest guarantee available anywhere — but they are CLI-only and not
  exposed by the server.

### Why a correction pass is unavoidable here

Four independent reasons, none of which a better model fixes:

1. **"A wrong number is worse than a failed transcription."** Every provider gives hints, not
   guarantees. A hint-based system cannot satisfy a correctness-critical requirement. The only
   thing that can is reading the number back.
2. **pt-BR number ambiguity is phonetic, not lexical.** *"doze"* / *"dois"*, *"três"* / *"seis"*,
   *"cem"* / *"sem"*, *"meia"* meaning six — in a noisy gym, over a phone mic, between sets.
   Keyterms do not disambiguate homophone-adjacent digits.
3. **Digits versus words is unspecified behaviour.** Nothing documents whether you get "20" or
   "vinte". The parser must handle both regardless, which means a normalisation step exists anyway
   — put the validation there.
4. **The repo already has the mechanism.** Map constraint 1 requires a deterministic path that
   always logs a set. A transcript that produces `{peso: 20, reps: 12, sobrou: 2}` and renders it
   as a one-tap confirmation is that path, reached by voice.

**Concrete recommendation for the pipeline**, independent of which transcriber wins:

```
OGG/Opus → ffmpeg → 16 kHz mono WAV → transcriber (language=pt, keyterms/prompt)
         → Go-side pt-BR number normaliser ("vinte"→20, "meia"→6)
         → structured extraction (gemma-3-12b-it on pharos, per the map)
         → confirmation message with the parsed numbers, one tap to accept/correct
```

The LLM extraction step is already on the map's route (the intent-router ticket). The transcriber's
job is to produce plausible pt-BR text; **it is not the component that guarantees the number.** The
confirmation step is. That reframing is the main result of this research: *the transcription
decision matters much less than it looks, because the number is never trusted straight from the
transcript either way.*

---

## What we still don't know

Honestly, quite a lot. In rough order of how much it would change the answer:

1. **Pharos's actual hardware.** Nothing in the repo records it (`grep -ri pharos` across the repo
   finds nothing; `apps/meal-coach` referenced by map #5 does not exist on `origin/main` yet).
   Whether it has an NVIDIA GPU decides whether Parakeet, Nemotron and faster-whisper are even on
   the table, and how much CPU `llama-server` leaves for a second model. **This should be measured
   before the local option is chosen, not guessed.**
2. **pt-BR WER by Whisper model size.** No primary source exists. Whether `base` or `small` is
   usable in Brazilian Portuguese is unknown — and the whole "local is cheap and fast" case rests
   on it being a small model.
3. **Real latency on pharos.** The 4.8 s/window figure is derived from someone else's desktop CPU,
   under no contention. The real number, with a 12B model resident, could be several times worse.
4. **Actual accuracy on *this* user's voice, in *this* gym, with *this* microphone.** Benchmark WER
   on FLEURS/CoVoST read speech says very little about shouted 4-second utterances over gym noise.
   **A 20-utterance recorded sample is worth more than everything in this document.**
5. **Whether the Open ASR Leaderboard numbers still hold.** The paper is arXiv v4, dated 30 Mar
   2026 — eight months stale. A scraped mirror of the live leaderboard showed materially different
   figures (Voxtral-Small-24B 3.77, "Nemotron-3.5-Transcribe" 4.08, whisper-large-v3-turbo 4.62 —
   the last implying turbo *beats* large-v3 on pt, which the paper does not show). **Unverified.**
   The live Space at `hf-audio/open_asr_leaderboard` has the current multilingual tab.
6. **Whether whisper.cpp's Parakeet support covers the multilingual v3 checkpoint**, or only the
   English TDT models. The feature landed in v1.9.0 with no documentation; `docs/parakeet.md` 404s.
7. **Whether GBNF grammars can be driven over `whisper-server`.** Not in the server README; would
   need a source read or a patch. If they can, grammar-constrained decoding is a stronger numbers
   guarantee than anything hosted offers.
8. **Scribe v3's per-language tiers.** The "Excellent (≤5% WER)" placement for Portuguese is
   documented for v2 only; v3's own breakdown is not published.
9. **Whether Deepgram accepts a raw Telegram OGG/Opus file.** "Ogg" and "Opus" are listed
   separately; the combination is not confirmed.
10. **Data residency / privacy.** Workout voice notes are personal data leaving the homelab under
    every hosted option. Not evaluated here — flagging it because the repo's README says
    "Everything here is personal infrastructure" and that is a stance, not an accident.

---

## Recommendation

**Default: Groq, `whisper-large-v3-turbo`, with a confirmation step.**

- $0.04/hour — a year of use costs well under a dollar, so cost is not a consideration at all.
  <https://console.groq.com/docs/speech-to-text>
- Takes Telegram's OGG directly (though convert to WAV anyway — their docs say it lowers latency,
  and it is one ffmpeg call).
- 216x realtime means network round-trip dominates; almost certainly faster than CPU Whisper on a
  box already running a 12B model.
- OpenAI-compatible API, `prompt` and `language` parameters, trivial from Go.
- Runs `large-v3`-family weights, the best-documented open model on pt (4.96 WER on the
  leaderboard's Portuguese track) — so you get large-model quality without hosting a large model.
- No new process on pharos, no new build flags, no contention with `llama-server`.

**Fallback: `whisper-server` on pharos, CPU-pinned (`-ng`), `base` or `small`, port ≠ 8080.**

- Keeps voice working when the internet is down, which matches map constraint 1's spirit.
- One binary, no Python, same ggml family as llama-server — ops you already understand.
- Convert OGG→16 kHz mono WAV in Go first; do not rely on `WHISPER_COMMON_FFMPEG`.
- Use `-ac` and `--vad` to cut the fixed 30-second encoder cost, which is the whole latency problem.
- Accept that pt-BR quality at `base`/`small` is unmeasured, and that this path is a degradation,
  not a peer.

**Considered and set aside:** ElevenLabs Scribe is the most accurate option on pt (2.83 WER for v2
on the leaderboard) and has by far the best vocabulary biasing (1,000 keyterms). It is ~5x Groq's
price, which is still trivial. **If a measured sample shows Groq mishandling gym vocabulary, Scribe
with a gym keyterm list is the upgrade** — it is a better fallback than the local option for
*quality*, just not for *availability*.

**Set aside:** WhisperX (long-form tool, wrong shape, Portuguese alignment unconfirmed);
faster-whisper (no CPU win over whisper.cpp, drags in Python); Voxtral Small 24B (best open pt
score, does not fit beside a 12B model); Nemotron 3.5 ASR (pt-BR explicitly supported and genuinely
good, but NeMo + GPU is too much machinery here); Parakeet v3 (reachable via whisper.cpp v1.9.0 and
worth revisiting, but its Portuguese training data is European and this user is Brazilian).

**Before committing to either: record 20 real utterances in the gym and run them through Groq,
Scribe and local `small`.** That sample answers more than this document does. Everything above is
vendor claims and read-speech benchmarks; none of it has heard André count reps.

**The decision stays with André.**
