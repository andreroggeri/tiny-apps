"""Prompt text, versioned.

Portuguese, because the messages are Portuguese and the models were not asked
to translate. Each prompt carries a version string that travels into every
result: a reworded prompt is a different experiment.
"""

from __future__ import annotations

from .schemas import INTENT_GLOSS

ROUTE_PROMPT_VERSION = "route.p1"
EXTRACT_PROMPT_VERSION = "extract.p1"

_INTENT_LINES = "\n".join(f"- {k}: {v}" for k, v in INTENT_GLOSS.items())

ROUTE_SYSTEM = f"""Você classifica mensagens curtas que alguém manda pro bot de musculação \
enquanto treina. A fala é informal, abreviada e às vezes com número enrolado.

Escolha exatamente uma intenção:
{_INTENT_LINES}

Responda só com a intenção."""

EXTRACT_SYSTEM = """Você lê uma mensagem curta de alguém que acabou de fazer uma série na \
academia e extrai o que ela diz. A fala é informal e abreviada.

Regras:
- Extraia só o que a mensagem diz. O que ela não disser fica null.
- Não calcule nem adivinhe números. Não converta unidades.
- "sobrou uma", "sobrou umas duas", "deu pra fazer mais uma" é o rir.
- "aquecimento" é role=warmup; "drop" é role=drop; o resto é working.
- Um drop set vira várias séries na lista, uma por carga.
- carga: kind=kg quando são quilos; kind=pin quando é posição de placa \
("na quinta", "placa 5"); kind=added quando é peso somado ao corpo \
("barra fixa com 10"); kind=bodyweight quando é só o corpo; \
kind=unknown quando a mensagem não deixa claro.
- O exercício é o movimento, sem o aparelho ("supino inclinado", não \
"supino na máquina da esquerda"). null se não for dito."""

SYSTEM = {"route": ROUTE_SYSTEM, "extract": EXTRACT_SYSTEM}
PROMPT_VERSION = {"route": ROUTE_PROMPT_VERSION, "extract": EXTRACT_PROMPT_VERSION}

AUDIO_SUFFIX = "\n\nA mensagem está no áudio."

# `/v1/systemone` takes instructions and per-option descriptions instead of a
# system prompt, so it is a different prompt shape and carries its own
# version -- a number measured here is not comparable to one from the chat
# path by prompt alone.
SYSTEMONE_PROMPT_VERSION = "route.s1"

SYSTEMONE_INSTRUCTIONS = (
    "Classifique a mensagem curta que a pessoa mandou durante o treino de "
    "musculação. A fala é informal, abreviada e às vezes com número enrolado."
)
