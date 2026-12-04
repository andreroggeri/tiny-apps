"""What the model is asked to produce.

Two tasks, two schemas. Both are versioned, because a schema change
invalidates every number measured against the old one -- which is why the
version travels in the provenance record of every result.
"""

from __future__ import annotations

# ---------------------------------------------------------------- intents

# The six labels every routing number is reported against. Refined from #17's
# draft to match apps/frango/GLOSSARY.md: `end_session` became
# `session_control` because starting a session needs a label too, and
# `equipment_note` became `deviation` because that is the glossary's word and
# it covers substitution and a session cut short in one.
INTENTS: tuple[str, ...] = (
    "set_log",
    "correction",
    "deviation",
    "question",
    "session_control",
    "out_of_scope",
)

INTENT_GLOSS: dict[str, str] = {
    "set_log": "uma série foi feita (carga, repetições, quantas sobraram)",
    "correction": "corrigir a série que acabou de ser registrada",
    "deviation": "substituição, aparelho ocupado, menos séries, parar antes",
    "question": "pergunta sobre histórico, plano ou a próxima prescrição",
    "session_control": "começar, terminar, descanso, próximo exercício",
    "out_of_scope": "nada disso",
}

ROUTE_SCHEMA_VERSION = "route.v1"

ROUTE_JSON_SCHEMA: dict = {
    "type": "object",
    "required": ["intent"],
    "additionalProperties": False,
    "properties": {
        "intent": {"type": "string", "enum": list(INTENTS)},
    },
}

ROUTE_TOOL: dict = {
    "type": "function",
    "function": {
        "name": "route",
        "description": "Classifica a mensagem do usuário em uma das intenções.",
        "parameters": ROUTE_JSON_SCHEMA,
    },
}

# ------------------------------------------------------------- extraction

EXTRACT_SCHEMA_VERSION = "extract.v1"

# Glossary-faithful. A *load*'s reading depends on the implement, so it is an
# object and not a number: real kilos on a bar, a stack position on a pin
# machine, or the weight *added* to bodyweight. A *set* carries a role, and a
# drop set is several sets rather than one -- hence a list.
LOAD_SCHEMA: dict = {
    "type": "object",
    "required": ["kind", "value"],
    "additionalProperties": False,
    "properties": {
        "kind": {
            "type": "string",
            "enum": ["kg", "pin", "added", "bodyweight", "unknown"],
            "description": "kg = quilos reais; pin = posição na placa; "
            "added = peso somado ao corpo; bodyweight = só o corpo.",
        },
        "value": {"type": ["number", "null"]},
    },
}

SET_SCHEMA: dict = {
    "type": "object",
    "required": ["load", "reps", "rir", "role"],
    "additionalProperties": False,
    "properties": {
        "load": LOAD_SCHEMA,
        "reps": {"type": ["integer", "null"]},
        "rir": {
            "type": ["integer", "null"],
            "description": "Quantas repetições sobraram no fim da série.",
        },
        "role": {"type": "string", "enum": ["working", "warmup", "drop", "unknown"]},
    },
}

EXTRACT_JSON_SCHEMA: dict = {
    "type": "object",
    "required": ["exercise", "sets"],
    "additionalProperties": False,
    "properties": {
        "exercise": {
            "type": ["string", "null"],
            "description": "O padrão de movimento, sem citar o aparelho. "
            "null se a mensagem não disser.",
        },
        "sets": {"type": "array", "items": SET_SCHEMA},
    },
}

EXTRACT_TOOL: dict = {
    "type": "function",
    "function": {
        "name": "log_sets",
        "description": "Registra as séries que o usuário acabou de fazer.",
        "parameters": EXTRACT_JSON_SCHEMA,
    },
}

TASKS = ("route", "extract")

SCHEMA_VERSION = {"route": ROUTE_SCHEMA_VERSION, "extract": EXTRACT_SCHEMA_VERSION}
JSON_SCHEMA = {"route": ROUTE_JSON_SCHEMA, "extract": EXTRACT_JSON_SCHEMA}
TOOL = {"route": ROUTE_TOOL, "extract": EXTRACT_TOOL}
SCHEMA_NAME = {"route": "route", "extract": "log_sets"}
