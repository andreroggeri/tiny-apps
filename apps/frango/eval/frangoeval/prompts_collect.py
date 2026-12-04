"""The situations the corpus needs covered, as prompts to speak to.

Every prompt names a *situation*, never the words. That line is the whole
point of collecting rather than generating: convincing gym Portuguese -- the
swallowed words, the half-mumbled number -- cannot be written by anyone who
does not talk that way, and a corpus of invented sentences measures the
inventor. So the prompt sets the scene and André says it however he says it.

The quotas come from `cases/real/README.md`: 50 messages weighted the way the
chat actually is, and within `set_log` weighted towards the shapes that break
things rather than the easy middle.
"""

from __future__ import annotations

import dataclasses


@dataclasses.dataclass(frozen=True, slots=True)
class Slot:
    key: str
    intent: str
    n: int
    #: Shown to the user. Portuguese: he is answering in Portuguese.
    situation: str
    #: Why this shape is in the corpus at all.
    why: str
    tags: tuple[str, ...] = ()
    #: Whether this slot wants extraction fields filled in.
    extract: bool = False
    #: How many of these should also be recorded as audio.
    audio: int = 0


SLOTS: tuple[Slot, ...] = (
    # ----------------------------------------------------------- set_log (20)
    Slot(
        "set_clean", "set_log", 5,
        "Você acabou uma série valendo e está registrando. Diga a carga, as "
        "repetições e quantas sobraram — do seu jeito, sem caprichar.",
        "The baseline. If these fail, nothing else matters.",
        ("clean",), extract=True, audio=2,
    ),
    Slot(
        "set_sloppy", "set_log", 5,
        "A mesma coisa, mas sem fôlego, no meio do treino: engolindo palavra, "
        "número pela metade, do jeito que sai de verdade entre uma série e outra.",
        "Mid-set speech is the real input, and the one nobody can fake.",
        ("sloppy",), extract=True, audio=5,
    ),
    Slot(
        "set_multi", "set_log", 3,
        "Você fez várias séries e vai registrar todas de uma vez, numa mensagem só.",
        "set_count is where multi-set messages break.",
        ("multi-set",), extract=True, audio=2,
    ),
    Slot(
        "set_drop", "set_log", 2,
        "Você fez um drop: pegou pesado, caiu a carga e emendou. Conte como foi.",
        "A drop set is several sets, not one — the glossary says so.",
        ("drop",), extract=True, audio=1,
    ),
    Slot(
        "set_nonkg", "set_log", 3,
        "A carga não é em quilos: é posição de placa num aparelho, ou peso "
        "pendurado no corpo numa barra fixa ou paralela.",
        "A load's reading depends on the implement; pin ≠ kg ≠ added.",
        ("non-kg",), extract=True, audio=2,
    ),
    Slot(
        "set_warmup", "set_log", 2,
        "Você fez um aquecimento antes de valer e quer deixar registrado.",
        "role must come out as warmup, and it is never asked for.",
        ("warmup",), extract=True, audio=1,
    ),
    # -------------------------------------------------------- deviation (7)
    Slot(
        "dev_equipment", "deviation", 3,
        "O aparelho que você ia usar está ocupado. Diga o que vai fazer no lugar.",
        "Substitution: the prescription stays, unfulfilled, naming the swap.",
        ("substitution",), audio=2,
    ),
    Slot(
        "dev_short", "deviation", 4,
        "Hoje vai sair menos do que o planejado — sem tempo, sem disposição, "
        "ou vai parar antes. Avise.",
        "A deviation is signal about the next session, not a failure.",
        ("cut-short",), audio=1,
    ),
    # --------------------------------------------------------- question (7)
    Slot(
        "q_history", "question", 4,
        "Você quer saber o que fez neste exercício da última vez.",
        "History questions are the most common non-logging message.",
        ("history",), audio=2,
    ),
    Slot(
        "q_plan", "question", 3,
        "Você quer saber o que vem agora: próximo exercício, quanto usar, "
        "quanto falta.",
        "Plan questions reach the prescription path, which Go must gate.",
        ("plan",), audio=1,
    ),
    # ------------------------------------------------------- correction (6)
    Slot(
        "corr_value", "correction", 4,
        "O registro anterior saiu errado — carga, repetição ou o que sobrou. Corrija.",
        "Only means something against the previous turn.",
        ("correction",), extract=True, audio=2,
    ),
    Slot(
        "corr_which", "correction", 2,
        "Você quer corrigir não a última série, mas uma anterior — a primeira, "
        "a de antes.",
        "Which set is being corrected is harder than the new value.",
        ("correction", "which-set"), audio=1,
    ),
    # -------------------------------------------------- session_control (6)
    Slot(
        "sess_start", "session_control", 2,
        "Você chegou e vai começar. Diga que está começando.",
        "Starting needs a label too — this is why end_session was renamed.",
        ("start",), audio=1,
    ),
    Slot(
        "sess_end", "session_control", 2,
        "Acabou o treino. Encerre.",
        "The end of a session is what closes the deviation record.",
        ("end",), audio=1,
    ),
    Slot(
        "sess_next", "session_control", 2,
        "Você quer seguir em frente: próximo exercício, ou acabou o descanso.",
        "Rest and advance are the between-sets messages.",
        ("next",), audio=1,
    ),
    # ----------------------------------------------------- out_of_scope (4)
    Slot(
        "oos", "out_of_scope", 4,
        "Algo que você poderia mandar nesse chat mas que não é sobre treinar — "
        "conversa, outro assunto, uma pergunta que o bot não deveria responder.",
        "'None of the above' has to be rare but reliable.",
        (), audio=1,
    ),
)

TOTAL = sum(s.n for s in SLOTS)
TOTAL_AUDIO = sum(s.audio for s in SLOTS)
BY_KEY = {s.key: s for s in SLOTS}
