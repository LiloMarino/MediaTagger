"""A pergunta ao modelo sobre um grupo (D4, D5, D8): um mosaico numerado por chamada, a resposta
presa a um JSON Schema e a tag do grupo pelo voto das chamadas."""

import json
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import cast

import httpx
from pydantic import BaseModel

from .. import llm
from ..llm import NONE_OF_THESE, REASON_OUTSIDE_SCHEMA
from ..tagpaths import MAX_SEGMENT_LENGTH, clean_tag_path, normalize_tag_path, tag_index
from .evidence import (
    ORIGIN_TEXT,
    AnswerKind,
    Candidate,
    Confidence,
    Origin,
    attention_reason,
)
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

# O tipo da resposta: uma tag da lista (`existing`), o tipo certo de uma tag que pede complemento
# (`needs_complement`) ou a tag ideal do modelo, que a lista não tem, num ramo (`new`, D4).
KIND_EXISTING: AnswerKind = "existing"
KIND_COMPLEMENT: AnswerKind = "needs_complement"
KIND_NEW: AnswerKind = "new"
CONFIDENCES: tuple[Confidence, ...] = ("high", "medium", "low")
MAX_NEW_TAG_NAME_LENGTH = MAX_SEGMENT_LENGTH
MAX_GUESSES = 3
MAX_ALTERNATIVES = 3
GROUP_SCHEMA_NAME = "group_classification"
NO_THUMBNAIL_REASON = "Nenhuma imagem do grupo está disponível."
REASON_INVALID_NEW_TAG = (
    "tag nova inválida (a tag ideal começa por um ramo da lista e termina num nome de "
    f'1 a {MAX_NEW_TAG_NAME_LENGTH} caracteres, sem "/")'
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
    """A lista fechada da D4: as tags que o modelo escolhe e os ramos onde ele propõe uma nova.
    `known_tags` são todas as tags da árvore, as que o modelo não vê inclusive: é por elas que a
    tag ideal ganha o caminho real."""

    tag_paths: Sequence[str]
    branches: Sequence[str]
    known_tags: Sequence[str] = ()


class NewTag(BaseModel):
    branch: str
    name: str


class Outlier(BaseModel):
    """A mídia que destoa do grupo: o número dela no mosaico e a tag do que ela mostra."""

    number: int
    tag: str


class CallAnswer(BaseModel):
    """A resposta válida de uma chamada."""

    kind: AnswerKind
    # Uma tag da lista ou `NONE_OF_THESE`; nula em `new`. Em `needs_complement`, o tipo.
    tag: str | None
    # O que falta para fechar a instância e os nomes prováveis do complemento.
    missing: str
    guesses: list[str]
    # A tag que o modelo daria sem lista nenhuma, com o caminho real quando a árvore já a tem.
    ideal_tag: str | None
    # Em `new`, a tag ideal repartida em ramo e nome.
    new_tag: NewTag | None
    alternatives: list[str]
    confidence: Confidence
    # O motivo de atenção que o modelo vê; vazio quando não há.
    attention: str
    outliers: list[Outlier]
    description: str


def group_schema(choices: TagChoices, cells: int, *, video: bool = False) -> dict[str, object]:
    """O JSON Schema da resposta de um mosaico de `cells` mídias. No mosaico de quadros de um
    vídeo, os quadros não são mídias diferentes e não há "destoantes"."""
    kinds = [KIND_EXISTING, KIND_COMPLEMENT, *([KIND_NEW] if choices.branches else [])]
    return {
        "type": "object",
        # A ordem das propriedades é a ordem em que o modelo gera: descreve, dá a tag ideal e só
        # então escolhe.
        "properties": {
            "description": {"type": "string"},
            "ideal_tag": {"type": "string"},
            "kind": {"type": "string", "enum": kinds},
            "tag": {"type": "string", "enum": [*choices.tag_paths, NONE_OF_THESE, ""]},
            "missing": {"type": "string"},
            "guesses": {"type": "array", "items": {"type": "string"}, "maxItems": MAX_GUESSES},
            "alternatives": {
                "type": "array",
                "items": {"type": "string", "enum": list(choices.tag_paths)},
                "maxItems": MAX_ALTERNATIVES,
            },
            "confidence": {"type": "string", "enum": list(CONFIDENCES)},
            "attention": {"type": "string"},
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
        },
        "required": [
            "description",
            "ideal_tag",
            "kind",
            "tag",
            "missing",
            "guesses",
            "alternatives",
            "confidence",
            "attention",
            "outliers",
        ],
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


def _evidence_text(candidates: Sequence[Candidate], origin: Origin | None) -> str:
    lines: list[str] = []
    if origin is not None:
        lines.append(f"Origem dos arquivos: {ORIGIN_TEXT[origin]}.")
    if candidates:
        lines.append(
            "Pistas do acervo, candidatos reunidos sem olhar a imagem, cada um com o motivo. "
            "Não são as opções: a imagem decide e a tag ideal vem de você."
        )
        lines.extend(
            f"- {candidate.tag}: {'; '.join(candidate.reasons)}" for candidate in candidates
        )
    return "\n\n" + "\n".join(lines) if lines else ""


def group_message(
    choices: TagChoices,
    *,
    cells: int,
    starts_at: datetime | None,
    ends_at: datetime | None,
    candidates: Sequence[Candidate] = (),
    origin: Origin | None = None,
    video: bool = False,
) -> str:
    """A instrução fixa da chamada: o mosaico numerado, as datas, o protocolo da resposta
    (descrever, dar a tag ideal e só então escolher), as pistas do acervo e a lista de tags. Com
    `video`, a imagem é um vídeo só e os `cells` números são quadros dele."""
    subject = "vídeo" if video else "grupo"
    new_rule = (
        f'"{KIND_NEW}" quando nenhuma tag da lista descreve o que a imagem mostra: adota a sua '
        '"ideal_tag", que começa por um dos ramos listados. '
        "Uma tag de evento serve só se for o mesmo tipo de acontecimento que a imagem mostra: um "
        "casamento não é um aniversário, uma viagem não é uma formatura. Quando a imagem mostra "
        f'um acontecimento que nenhuma tag da lista descreve, use "{KIND_NEW}" mesmo que exista '
        "uma tag parecida; candidatos com pouco voto e nenhuma data no calendário também apontam "
        "para um evento novo. "
        if choices.branches
        else ""
    )
    describe = f'Em "description", escreva uma frase curta, em português, sobre o {subject}. '
    ideal = (
        'Em "ideal_tag", escreva o caminho "Ramo/Nome" da tag que você daria ao '
        f"{subject} se não existisse lista nenhuma, exista ela ou não: em português, no nível "
        "do tipo e sem o ano. "
    )
    protocol = (
        'Só então, em "kind", diga o tipo da resposta: '
        f'"{KIND_EXISTING}" quando uma tag da lista serve ao grupo inteiro, com a instância '
        "incluída; "
        f'"{KIND_COMPLEMENT}" quando a tag da lista é o tipo certo mas a instância (de quem é, '
        'de onde é) não aparece na imagem nem nos candidatos: ponha o tipo em "tag", diga em '
        '"missing" o que falta e dê em "guesses" até 3 nomes prováveis para o complemento; '
        f"{new_rule}"
        f'Se nada serve, responda "tag" com "{NONE_OF_THESE}". '
        'Em "alternatives", dê até 3 outras tags da lista que também poderiam servir. '
        'Em "confidence", diga "high", "medium" ou "low" conforme a evidência. '
        'Em "attention", escreva em poucas palavras o que a pessoa que revisa deve olhar, ou '
        "deixe vazio. "
    )
    if video:
        opening = (
            f"A imagem é um mosaico de {cells} quadros de UM vídeo só, em ordem de tempo e "
            "espalhados pela duração dele, cada um com o número no canto. Os números são quadros "
            f"do mesmo vídeo, não mídias diferentes.{_when(starts_at, ends_at, video=True)} "
        )
        closing = 'Em "outliers", deixe a lista vazia.'
    else:
        noun = "mídia" if cells == 1 else "mídias"
        opening = (
            f"A imagem é um mosaico de {cells} {noun} do mesmo grupo, em ordem de tempo, cada uma "
            f"com o número no canto.{_when(starts_at, ends_at)} As mídias de um grupo costumam "
            "ter a mesma tag. "
        )
        closing = (
            'Em "outliers", liste só as mídias que destoam do grupo, cada uma com o número e a '
            "tag da lista que descreve o que ela mostra; se nenhuma destoa, deixe a lista "
            "vazia."
        )
    return (
        f"{opening}{describe}{ideal}{protocol}{closing}"
        f"{_evidence_text(candidates, origin)}"
        "\n\nTags:\n"
        + "\n".join(choices.tag_paths)
        + ("\n\nRamos para a tag nova:\n" + "\n".join(choices.branches) if choices.branches else "")
    )


def _outside_schema(text: str) -> llm.Failure:
    return llm.Failure(kind="failure", reason=REASON_OUTSIDE_SCHEMA, raw_text=text)


def _text_list(value: object, limit: int) -> list[str] | None:
    """Os textos não vazios e sem repetição de uma lista, no máximo `limit`; `None` quando o valor
    não é uma lista de textos."""
    if not isinstance(value, list) or not all(isinstance(entry, str) for entry in value):
        return None
    texts = list(dict.fromkeys(entry.strip() for entry in value if entry.strip()))
    return texts[:limit]


def validate_answer(text: str, choices: TagChoices, cells: int) -> CallAnswer | llm.Failure:
    """Confere a resposta contra o esquema, mesmo que o servidor tenha ignorado o enum."""
    try:
        answer = json.loads(text)
    except ValueError:
        return _outside_schema(text)
    if not isinstance(answer, dict):
        return _outside_schema(text)
    kind, tag = answer.get("kind"), answer.get("tag")
    description, outliers = answer.get("description"), answer.get("outliers")
    missing, attention, confidence = (
        answer.get("missing"),
        answer.get("attention"),
        answer.get("confidence"),
    )
    kinds = {KIND_EXISTING, KIND_COMPLEMENT, *([KIND_NEW] if choices.branches else [])}
    if not isinstance(kind, str) or kind not in kinds:
        return _outside_schema(text)
    if not isinstance(description, str) or not isinstance(outliers, list):
        return _outside_schema(text)
    if not isinstance(missing, str) or not isinstance(attention, str):
        return _outside_schema(text)
    if not isinstance(confidence, str) or confidence not in CONFIDENCES:
        return _outside_schema(text)
    guesses = _text_list(answer.get("guesses"), MAX_GUESSES)
    alternatives = _text_list(answer.get("alternatives"), MAX_ALTERNATIVES)
    if guesses is None or alternatives is None:
        return _outside_schema(text)
    if any(alternative not in choices.tag_paths for alternative in alternatives):
        return _outside_schema(text)

    chosen_tag: str | None = None
    if kind != KIND_NEW:
        valid = {*choices.tag_paths, *([NONE_OF_THESE] if kind == KIND_EXISTING else [])}
        if not isinstance(tag, str) or tag not in valid:
            return _outside_schema(text)
        chosen_tag = tag

    # O número repetido vale uma vez, o da primeira ocorrência.
    found: dict[int, str] = {}
    for entry in outliers:
        number = entry.get("number") if isinstance(entry, dict) else None
        outlier_tag = entry.get("tag") if isinstance(entry, dict) else None
        if not isinstance(number, int) or isinstance(number, bool) or not 1 <= number <= cells:
            return _outside_schema(text)
        if not isinstance(outlier_tag, str) or outlier_tag not in choices.tag_paths:
            return _outside_schema(text)
        found.setdefault(number, outlier_tag)

    ideal = _ideal_tag(answer.get("ideal_tag"), choices)
    chosen_new: NewTag | None = None
    if kind == KIND_NEW:
        chosen_new = None if ideal is None else _split_new_tag(ideal, choices.branches)
        if chosen_new is None:
            return llm.Failure(kind="failure", reason=REASON_INVALID_NEW_TAG, raw_text=text)
    # A tag ideal que a lista oferece e que a escolha não é conta como voto: vai na frente das
    # alternativas.
    if ideal is not None and ideal in choices.tag_paths:
        alternatives = [ideal, *alternatives]
    return CallAnswer(
        kind=cast(AnswerKind, kind),
        tag=chosen_tag,
        missing=missing.strip(),
        # O complemento é um nome de tag filha: sem "/" e com o tamanho do nome da tag nova.
        guesses=[
            guess for guess in guesses if len(guess) <= MAX_NEW_TAG_NAME_LENGTH and "/" not in guess
        ],
        ideal_tag=ideal,
        new_tag=chosen_new,
        alternatives=list(
            dict.fromkeys(alternative for alternative in alternatives if alternative != chosen_tag)
        )[:MAX_ALTERNATIVES],
        confidence=cast(Confidence, confidence),
        attention=attention.strip(),
        outliers=[Outlier(number=number, tag=tag) for number, tag in found.items()],
        description=description.strip(),
    )


def _ideal_tag(value: object, choices: TagChoices) -> str | None:
    """A tag ideal com o caminho real da árvore quando ela já existe lá; `None` quando o texto
    não é um caminho `Ramo/Nome`."""
    cleaned = clean_tag_path(value) if isinstance(value, str) else None
    if cleaned is None:
        return None
    known = tag_index([*choices.tag_paths, *choices.known_tags])
    return known.get(normalize_tag_path(cleaned), cleaned)


def _split_new_tag(ideal: str, branches: Sequence[str]) -> NewTag | None:
    """A tag ideal repartida no ramo da lista que a abre e no nome, o segmento que sobra."""
    key = normalize_tag_path(ideal)
    segments = ideal.split("/")
    # O ramo mais comprido que abre o caminho vale.
    for branch in sorted(branches, key=lambda item: item.count("/"), reverse=True):
        depth = branch.count("/") + 1
        if key.startswith(normalize_tag_path(branch) + "/") and len(segments) == depth + 1:
            return NewTag(branch=branch, name=segments[-1])
    return None


@dataclass(frozen=True)
class GroupAnswer:
    """A resposta do grupo, depois do voto das chamadas."""

    kind: AnswerKind
    # A tag da lista (o tipo, em `needs_complement`); nula em `new` e em "nenhuma destas".
    tag: str | None
    new_tag: NewTag | None
    # A tag que o modelo daria sem lista nenhuma; nula quando ele não deu um caminho válido.
    ideal_tag: str | None
    description: str
    # A tag de conteúdo de cada mídia que destoa, pela posição dela no grupo.
    content_tags: dict[int, str]
    missing: str
    guesses: list[str]
    alternatives: list[str]
    confidence: Confidence
    # O motivo de atenção que o modelo escreveu.
    attention: str


@dataclass(frozen=True)
class GroupResult:
    """O que a pergunta devolveu: a resposta ou a falha, e o que ela custou."""

    # As chamadas feitas, a que falhou inclusive.
    calls: int
    seconds: float
    answer: GroupAnswer | None = None
    failure: llm.Failure | None = None


def _vote(answers: Sequence[CallAnswer]) -> CallAnswer:
    """A resposta mais votada pelo tipo e pela tag; no empate vence a que apareceu primeiro, a da
    primeira chamada entre as empatadas."""
    votes = Counter((answer.kind, answer.tag) for answer in answers)
    top = max(votes.values())
    return next(answer for answer in answers if votes[(answer.kind, answer.tag)] == top)


def _vote_ideal(answers: Sequence[CallAnswer], winner: CallAnswer) -> str | None:
    """A tag ideal mais frequente entre as chamadas, comparada normalizada. Na `new` a tag ideal
    é a própria escolha; no empate vale a da chamada vencedora."""
    if winner.kind == KIND_NEW:
        return winner.ideal_tag
    counts = Counter(
        normalize_tag_path(answer.ideal_tag) for answer in answers if answer.ideal_tag is not None
    )
    if not counts:
        return None
    top = max(counts.values())
    leaders = {key for key, count in counts.items() if count == top}
    ordered = [winner, *answers]
    return next(
        answer.ideal_tag
        for answer in ordered
        if answer.ideal_tag is not None and normalize_tag_path(answer.ideal_tag) in leaders
    )


@dataclass(frozen=True)
class GroupRequest:
    """O grupo a perguntar: as imagens em ordem de tempo (`None` é a que não existe), as datas, os
    candidatos com o motivo e a origem dos arquivos. `single_video` marca o grupo de um vídeo só:
    as imagens são `VIDEO_MOSAIC_FRAMES` quadros dele, e vão num único mosaico."""

    sources: Sequence[CellSource]
    starts_at: datetime | None
    ends_at: datetime | None
    candidates: Sequence[Candidate] = ()
    origin: Origin | None = None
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
                candidates=request.candidates,
                origin=request.origin,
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
            own = outcome.tag
            outliers.append({} if own is None or own == NONE_OF_THESE else {chunk.start: own})
        else:
            outliers.append({chunk.start + item.number - 1: item.tag for item in outcome.outliers})

    winner = _vote(answers)
    # A tag de conteúdo é a de quem destoa do grupo: a mídia que já tem a tag do grupo não destoa.
    content_tags = {
        position: tag for found in outliers for position, tag in found.items() if tag != winner.tag
    }
    answer = GroupAnswer(
        kind=winner.kind,
        tag=None if winner.tag in (None, NONE_OF_THESE) else winner.tag,
        new_tag=winner.new_tag,
        ideal_tag=_vote_ideal(answers, winner),
        description=winner.description,
        content_tags=content_tags,
        missing=winner.missing,
        guesses=winner.guesses,
        alternatives=winner.alternatives,
        confidence=winner.confidence,
        attention=winner.attention,
    )
    return GroupResult(calls=len(answers), seconds=time.monotonic() - started, answer=answer)


def answer_attention(answer: GroupAnswer, candidates: Sequence[Candidate]) -> str | None:
    """Por que o grupo respondido precisa de atenção na Revisão, ou `None` quando está pronto."""
    return attention_reason(
        kind=answer.kind,
        tag=answer.tag,
        confidence=answer.confidence,
        missing=answer.missing,
        model_note=answer.attention,
        candidates=candidates,
    )
