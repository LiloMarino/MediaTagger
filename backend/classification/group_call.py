"""A pergunta ao modelo sobre um grupo (D4, D5, D8): um mosaico numerado por chamada, a resposta
presa a um JSON Schema e a tag do grupo pelo voto das chamadas."""

import json
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

import httpx
from pydantic import BaseModel

from .. import llm
from ..llm import NONE_OF_THESE, REASON_OUTSIDE_SCHEMA
from .calendar import CalendarEntry
from .mosaic import CellSource, build_mosaic, grid_columns, split_evenly

# Quantas mídias do grupo vão em cada chamada: 1 (cada mídia sozinha, com o contexto do grupo),
# 4 (mosaico 2 por 2) ou 9 (3 por 3).
MOSAIC_SIZE = 9
MOSAIC_SIZES = (1, 4, 9)
# O pedido leva o calendário do grupo.
USE_CALENDAR = True
# O grupo de um vídeo só vai num mosaico de 3 colunas por 2 linhas, com 6 quadros espalhados pela
# duração dele.
VIDEO_MOSAIC_COLUMNS = 3
VIDEO_MOSAIC_FRAMES = 6

# A resposta que propõe uma tag nova num ramo da árvore (D4).
NEW_TAG = "novo"
MAX_NEW_TAG_NAME_LENGTH = 60
GROUP_SCHEMA_NAME = "group_classification"
NO_THUMBNAIL_REASON = "Nenhuma imagem do grupo está disponível."
REASON_INVALID_NEW_TAG = (
    f'tag nova inválida (ramo da lista e nome de 1 a {MAX_NEW_TAG_NAME_LENGTH} caracteres, sem "/")'
)


@dataclass(frozen=True)
class CallOptions:
    """O que a chamada varia entre uma medição e outra; não aparece na Configuração."""

    mosaic_size: int = MOSAIC_SIZE
    use_calendar: bool = USE_CALENDAR

    def __post_init__(self) -> None:
        if self.mosaic_size not in MOSAIC_SIZES:
            raise ValueError(f"A chamada leva {', '.join(map(str, MOSAIC_SIZES))} mídias.")


DEFAULT_OPTIONS = CallOptions()


@dataclass(frozen=True)
class ModelSettings:
    """O servidor e o modelo de cada chamada."""

    base_url: str
    model: str
    max_side: int
    timeout: float


@dataclass(frozen=True)
class TagChoices:
    """A lista fechada da D4: as tags que o modelo escolhe e os ramos onde ele propõe uma nova."""

    tag_paths: Sequence[str]
    branches: Sequence[str]


class NewTag(BaseModel):
    branch: str
    name: str


class Outlier(BaseModel):
    """A mídia que destoa do grupo: o número dela no mosaico e a tag do que ela mostra."""

    number: int
    tag: str


class CallAnswer(BaseModel):
    """A resposta válida de uma chamada."""

    # Uma tag da lista, `NEW_TAG` ou `NONE_OF_THESE`.
    group_tag: str
    new_tag: NewTag | None
    outliers: list[Outlier]
    description: str


def group_schema(choices: TagChoices, cells: int, *, video: bool = False) -> dict[str, object]:
    """O JSON Schema da resposta de um mosaico de `cells` mídias. No mosaico de quadros de um
    vídeo, os quadros não são mídias diferentes e não há "destoantes"."""
    group_options = [*choices.tag_paths, NONE_OF_THESE]
    if choices.branches:
        group_options.append(NEW_TAG)
    return {
        "type": "object",
        "properties": {
            "group_tag": {"type": "string", "enum": group_options},
            "new_tag": {
                "type": "object",
                "properties": {
                    "branch": {"type": "string", "enum": [*choices.branches, ""]},
                    "name": {"type": "string"},
                },
                "required": ["branch", "name"],
                "additionalProperties": False,
            },
            "outliers": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "number": {"type": "integer", "enum": list(range(1, cells + 1))},
                        "tag": {"type": "string", "enum": list(choices.tag_paths)},
                    },
                    "required": ["number", "tag"],
                    "additionalProperties": False,
                },
                "maxItems": 0 if video else cells,
            },
            "description": {"type": "string"},
        },
        "required": ["group_tag", "new_tag", "outliers", "description"],
        "additionalProperties": False,
    }


def _when(starts_at: datetime | None, ends_at: datetime | None, *, video: bool = False) -> str:
    if starts_at is None or ends_at is None:
        return ""
    if video:
        return f" Foi gravado em {starts_at:%d/%m/%Y} às {starts_at:%H:%M}."
    if starts_at == ends_at:
        return f" Foram tiradas em {starts_at:%d/%m/%Y} às {starts_at:%H:%M}."
    if starts_at.date() == ends_at.date():
        return f" Foram tiradas em {starts_at:%d/%m/%Y}, das {starts_at:%H:%M} às {ends_at:%H:%M}."
    return f" Foram tiradas de {starts_at:%d/%m/%Y %H:%M} a {ends_at:%d/%m/%Y %H:%M}."


def _calendar_text(calendar: Sequence[CalendarEntry]) -> str:
    if not calendar:
        return ""
    lines = [
        f"- {entry.tag}: {entry.media} {'mídia' if entry.media == 1 else 'mídias'}, "
        f"em {', '.join(str(year) for year in entry.years)}"
        for entry in calendar
    ]
    return (
        "\n\nPerto deste dia do ano, em outros anos, o acervo deu estas tags de evento:\n"
        + "\n".join(lines)
    )


def group_message(
    choices: TagChoices,
    *,
    cells: int,
    starts_at: datetime | None,
    ends_at: datetime | None,
    calendar: Sequence[CalendarEntry],
    video: bool = False,
) -> str:
    """A instrução fixa da chamada: o mosaico numerado, as datas, o calendário e a lista de tags.
    Com `video`, a imagem é um vídeo só e os `cells` números são quadros dele."""
    new_tag_rule = (
        f'Se nenhuma serve mas o grupo merece uma tag nova, responda "{NEW_TAG}" e preencha '
        '"new_tag" com um dos ramos listados e um nome curto, em português, sem o ano. '
        if choices.branches
        else ""
    )
    if video:
        opening = (
            f"A imagem é um mosaico de {cells} quadros de UM vídeo só, em ordem de tempo e "
            "espalhados pela duração dele, cada um com o número no canto. Os números são quadros "
            f"do mesmo vídeo, não mídias diferentes.{_when(starts_at, ends_at, video=True)} "
            'Em "group_tag", escolha a tag da lista que serve ao vídeo. '
        )
        closing = (
            'Em "outliers", deixe a lista vazia. Em "description", escreva uma frase curta, em '
            "português, sobre o vídeo."
        )
    else:
        noun = "mídia" if cells == 1 else "mídias"
        opening = (
            f"A imagem é um mosaico de {cells} {noun} do mesmo grupo, em ordem de tempo, cada uma "
            f"com o número no canto.{_when(starts_at, ends_at)} As mídias de um grupo costumam "
            'ter a mesma tag. Em "group_tag", escolha a tag da lista que serve ao grupo inteiro. '
        )
        closing = (
            'Em "outliers", liste só as mídias que destoam do grupo, cada uma com o número e a '
            "tag da lista que descreve o que ela mostra; se nenhuma destoa, deixe a lista "
            'vazia. Em "description", escreva uma frase curta, em português, sobre o grupo.'
        )
    return (
        f"{opening}{new_tag_rule}"
        f'Se nada serve, responda "{NONE_OF_THESE}". Com qualquer outra resposta, deixe "branch" '
        f'e "name" vazios. {closing}'
        f"{_calendar_text(calendar)}"
        "\n\nTags:\n"
        + "\n".join(choices.tag_paths)
        + ("\n\nRamos para a tag nova:\n" + "\n".join(choices.branches) if choices.branches else "")
    )


def _outside_schema(text: str) -> llm.Failure:
    return llm.Failure(kind="failure", reason=REASON_OUTSIDE_SCHEMA, raw_text=text)


def validate_answer(text: str, choices: TagChoices, cells: int) -> CallAnswer | llm.Failure:
    """Confere a resposta contra o esquema, mesmo que o servidor tenha ignorado o enum."""
    try:
        answer = json.loads(text)
    except ValueError:
        return _outside_schema(text)
    if not isinstance(answer, dict):
        return _outside_schema(text)
    group_tag, description = answer.get("group_tag"), answer.get("description")
    outliers, new_tag = answer.get("outliers"), answer.get("new_tag")
    allowed = {*choices.tag_paths, NONE_OF_THESE, *([NEW_TAG] if choices.branches else [])}
    if not isinstance(group_tag, str) or group_tag not in allowed:
        return _outside_schema(text)
    if not isinstance(description, str) or not isinstance(outliers, list):
        return _outside_schema(text)

    # O número repetido vale uma vez, o da primeira ocorrência.
    found: dict[int, str] = {}
    for entry in outliers:
        number = entry.get("number") if isinstance(entry, dict) else None
        tag = entry.get("tag") if isinstance(entry, dict) else None
        if not isinstance(number, int) or isinstance(number, bool) or not 1 <= number <= cells:
            return _outside_schema(text)
        if not isinstance(tag, str) or tag not in choices.tag_paths:
            return _outside_schema(text)
        found.setdefault(number, tag)

    chosen_new: NewTag | None = None
    if group_tag == NEW_TAG:
        branch = new_tag.get("branch") if isinstance(new_tag, dict) else None
        name = new_tag.get("name") if isinstance(new_tag, dict) else None
        name = name.strip() if isinstance(name, str) else ""
        valid_name = 0 < len(name) <= MAX_NEW_TAG_NAME_LENGTH and "/" not in name
        if not isinstance(branch, str) or branch not in choices.branches or not valid_name:
            return llm.Failure(kind="failure", reason=REASON_INVALID_NEW_TAG, raw_text=text)
        chosen_new = NewTag(branch=branch, name=name)
    return CallAnswer(
        group_tag=group_tag,
        new_tag=chosen_new,
        outliers=[Outlier(number=number, tag=tag) for number, tag in found.items()],
        description=description.strip(),
    )


@dataclass(frozen=True)
class GroupAnswer:
    """A resposta do grupo, depois do voto das chamadas."""

    # A tag da lista; nula em "novo" e em "nenhuma destas".
    tag: str | None
    new_tag: NewTag | None
    description: str
    # A tag de conteúdo de cada mídia que destoa, pela posição dela no grupo.
    content_tags: dict[int, str]


@dataclass(frozen=True)
class GroupResult:
    """O que a pergunta devolveu: a resposta ou a falha, e o que ela custou."""

    # As chamadas feitas, a que falhou inclusive.
    calls: int
    seconds: float
    answer: GroupAnswer | None = None
    failure: llm.Failure | None = None


def _vote(answers: Sequence[CallAnswer]) -> CallAnswer:
    """A resposta mais votada pela `group_tag`; no empate vence a que apareceu primeiro, a da
    primeira chamada entre as empatadas."""
    votes = Counter(answer.group_tag for answer in answers)
    top = max(votes.values())
    return next(answer for answer in answers if votes[answer.group_tag] == top)


@dataclass(frozen=True)
class GroupRequest:
    """O grupo a perguntar: as imagens em ordem de tempo (`None` é a que não existe), as datas e o
    calendário. `single_video` marca o grupo de um vídeo só: as imagens são `VIDEO_MOSAIC_FRAMES`
    quadros dele, e vão num único mosaico."""

    sources: Sequence[CellSource]
    starts_at: datetime | None
    ends_at: datetime | None
    calendar: Sequence[CalendarEntry]
    single_video: bool = False


def _ask_mosaic(
    sources: Sequence[CellSource],
    request: GroupRequest,
    choices: TagChoices,
    model: ModelSettings,
    options: CallOptions,
    transport: httpx.BaseTransport | None,
) -> CallAnswer | llm.Failure:
    video = request.single_video
    columns = VIDEO_MOSAIC_COLUMNS if video else grid_columns(options.mosaic_size)
    mosaic = build_mosaic(sources, max(model.max_side // columns, 1), columns)
    if mosaic is None:
        return llm.Failure(kind="failure", reason=NO_THUMBNAIL_REASON, raw_text=None)
    try:
        text = llm.complete_text(
            model.base_url,
            model=model.model,
            prompt=group_message(
                choices,
                cells=len(sources),
                starts_at=request.starts_at,
                ends_at=request.ends_at,
                calendar=request.calendar if options.use_calendar else (),
                video=video,
            ),
            image_jpeg=mosaic,
            schema_name=GROUP_SCHEMA_NAME,
            schema=group_schema(choices, len(sources), video=video),
            timeout=model.timeout,
            transport=transport,
        )
    except llm.LlmError as error:
        return llm.Failure(
            kind="failure", reason=error.reason, raw_text=error.raw_text, error_kind=error.kind
        )
    return validate_answer(text, choices, len(sources))


def ask_group(
    request: GroupRequest,
    choices: TagChoices,
    model: ModelSettings,
    options: CallOptions,
    transport: httpx.BaseTransport | None = None,
) -> GroupResult:
    """Pergunta o grupo em quantos mosaicos for preciso e junta as respostas. A primeira chamada
    que falha encerra a pergunta com essa falha. Falha do servidor ou da resposta é um resultado,
    não uma exceção."""
    started = time.monotonic()
    # O vídeo sozinho é um mosaico só, com todos os quadros.
    chunks = (
        [range(len(request.sources))]
        if request.single_video
        else split_evenly(len(request.sources), options.mosaic_size)
    )
    answers: list[CallAnswer] = []
    outliers: list[dict[int, str]] = []
    for chunk in chunks:
        outcome = _ask_mosaic(
            [request.sources[position] for position in chunk],
            request,
            choices,
            model,
            options,
            transport,
        )
        if isinstance(outcome, llm.Failure):
            seconds = time.monotonic() - started
            # Sem imagem aberta o pedido nem sai: a chamada só conta quando foi ao servidor.
            sent = outcome.reason != NO_THUMBNAIL_REASON
            return GroupResult(calls=len(answers) + sent, seconds=seconds, failure=outcome)
        answers.append(outcome)
        if request.single_video:
            # Os quadros de um vídeo não são mídias diferentes: nenhum destoa.
            outliers.append({})
        elif len(chunk) == 1:
            # A mídia que vai sozinha tem a resposta só dela: a tag da chamada é a tag dela.
            own = outcome.group_tag
            outliers.append({} if own in (NEW_TAG, NONE_OF_THESE) else {chunk.start: own})
        else:
            outliers.append({chunk.start + item.number - 1: item.tag for item in outcome.outliers})

    winner = _vote(answers)
    # A tag de conteúdo é a de quem destoa do grupo: a mídia que já tem a tag do grupo não destoa.
    content_tags = {
        position: tag
        for found in outliers
        for position, tag in found.items()
        if tag != winner.group_tag
    }
    answer = GroupAnswer(
        tag=None if winner.group_tag in (NEW_TAG, NONE_OF_THESE) else winner.group_tag,
        new_tag=winner.new_tag,
        description=winner.description,
        content_tags=content_tags,
    )
    return GroupResult(calls=len(answers), seconds=time.monotonic() - started, answer=answer)
