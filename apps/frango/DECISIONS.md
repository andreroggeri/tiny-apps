# Decisions

Newest first. One line per deployed version: what changed and why.

- 2026-12-04: the real corpus lives outside git in `eval/cases/real/`, with a committed synthetic one beside it, because it is personal gym speech and voice, and a harness nobody can run from a clean clone rots.
- 2026-12-04: the evaluation harness is Python under `apps/frango/eval/`, dev-only and never shipped, because the decision models need the Python SDK and HF ecosystem; every other backend is reached over HTTP so it measures the path the Go app will take.
