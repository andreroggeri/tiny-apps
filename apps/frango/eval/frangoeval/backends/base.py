"""One interface, every model.

Adding next week's model should mean one adapter at worst, and usually one
line of `backends.yaml` -- which is the only reason this harness survives a
field that releases something every week.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any, Protocol


@dataclasses.dataclass(slots=True)
class Call:
    """One question put to one backend about one case."""

    task: str  # "route" | "extract"
    text: str | None
    audio: Path | None = None
    #: Labelled examples shown before the question, as prior turns. The dial
    #: #20's label-count curve turns: 0, 8, 16, 32, 64.
    examples: list[dict[str, Any]] = dataclasses.field(default_factory=list)
    #: How many labels this call saw, and how they were chosen -- recorded on
    #: the result so a point on the curve is never guessed at afterwards.
    n_examples: int = 0
    shot_strategy: str = "none"


@dataclasses.dataclass(slots=True)
class Response:
    """What came back, and everything needed to judge it.

    `valid` is deliberately separate from whether the answer is *right*:
    malformed and wrong are different failures, and a backend that is always
    well-formed and often wrong needs a different fix from one that is
    usually right and sometimes unparseable.
    """

    parsed: dict[str, Any] | None
    valid: bool
    latency_ms: float
    raw: str | None = None
    # Present only for backends that emit a distribution. The router needs a
    # confidence threshold, and a threshold on an uncalibrated point estimate
    # has already been shown to break elsewhere -- so this is measured, not
    # assumed.
    probabilities: dict[str, float] | None = None
    # True when the model was not resident before this call, so the figure
    # includes the load. Mixing a cold call into a warm p50 is how a latency
    # cliff disappears from a report.
    cold: bool | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    cost_usd: float | None = None
    error: str | None = None
    # Merged into the result's provenance: build id, quant, served model name.
    extra: dict[str, Any] = dataclasses.field(default_factory=dict)


class Backend(Protocol):
    name: str

    def supports(self, call: Call) -> bool:
        """Whether this backend can answer this call at all.

        An audio case put to a text-only backend is skipped, not failed.
        """

    def provenance(self) -> dict[str, Any]:
        """Everything that makes a number reproducible: server build, model
        id, quant, endpoint. Results without it are worthless the moment the
        server is upgraded, and it will be."""

    def run(self, call: Call) -> Response: ...

    def close(self) -> None: ...


def quant_of(model_id: str) -> str | None:
    """The quant, read off the model id the way pharos names them."""
    for marker in ("Q8_0", "Q4_K_XL", "Q4_K_M", "UD-Q4_K_M", "UD-IQ1_M", "BF16", "F16"):
        if marker in model_id:
            return marker
    return None
