"""Relatório de uma rodada: sai das linhas dos grupos e das mídias, então uma rodada parada tem
relatório."""

from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from pydantic import BaseModel

from ..similarity.level_zero import (
    CUTOFFS,
    CutoffResult,
    default_cutoff,
    ranked_shares_of,
    resolved_tag,
)
from .models import EvalGroup, EvalItem

SECONDS_PER_HOUR = 3600

NO_EMBEDDING_MODEL_REASON = "O servidor não lista nenhum modelo de embedding de texto."


@dataclass(frozen=True)
class GroupRows:
    """Um grupo da rodada e as mídias dele, na ordem do mosaico."""

    group: EvalGroup
    items: Sequence[EvalItem]


class Rate(BaseModel):
    """Acertos de um total de mídias: o percentual só se lê junto com o tamanho da amostra."""

    hits: int
    total: int


class Levels(BaseModel):
    """O acerto de cada nível, em mídias, sobre as mesmas mídias: quem acerta o nível de baixo
    acerta o de cima."""

    # A tag dada é uma das tags da mídia.
    exact: Rate
    # A tag dada é uma das da mídia, o pai direto ou uma filha direta de uma delas.
    type: Rate
    # A tag dada está no mesmo ramo (o primeiro segmento do caminho) de uma das da mídia.
    branch: Rate


class UnseenEvents(BaseModel):
    """Os grupos de evento inédito simulado: a tag mais comum do grupo saiu da lista do modelo."""

    # Os grupos simulados e as mídias deles; ficam fora do acerto por nível.
    groups: int
    media: int
    # Como o modelo respondeu esses grupos.
    new_tag: int
    existing_tag: int
    none_of_these: int
    # Tag nova num ramo do mesmo primeiro segmento da tag escondida, de todos os grupos simulados.
    branch: Rate
    # Tag nova no ramo-pai da tag escondida, dos grupos simulados cuja tag escondida tem pai entre
    # os ramos da lista.
    type: Rate


class NameQuality(BaseModel):
    """A parecença entre o nome proposto e o da tag escondida, de 0 (nada a ver) a 1 (mesmo
    sentido)."""

    # Os grupos simulados em que o modelo propôs uma tag nova, e quantos tiveram o nome medido.
    proposed: int
    measured: int
    mean_similarity: float | None
    # O modelo de embedding que mediu; nulo quando a rodada não teve nenhum.
    embedding_model: str | None
    # Por que há nomes sem medida; nulo quando todos foram medidos.
    reason: str | None


class IdealTagReport(BaseModel):
    """A tag que o modelo daria sem lista nenhuma, contra as tags da mídia, nos grupos com a lista
    inteira; o grupo sem tag ideal conta como erro."""

    # A tag ideal é uma das tags da mídia (o caminho inteiro).
    exact: Rate
    # A tag ideal está no mesmo ramo (o primeiro segmento) de uma das tags da mídia.
    branch: Rate
    # Os grupos com a lista inteira respondidos sem tag ideal.
    without_ideal: int
    # No evento inédito simulado: a parecença entre o nome da tag ideal e o da tag escondida.
    unseen_name: NameQuality


class AttentionReport(BaseModel):
    """Os grupos que a Revisão marcaria como "precisa de atenção" e se a marca separa o que o modelo
    erra do que ele acerta."""

    # Os grupos respondidos, de quantos pedem atenção.
    groups: Rate
    # O acerto exato das mídias dos grupos com a lista inteira, dentro dos grupos que pedem atenção
    # e fora deles. Quando a marca funciona, o acerto fora dela é bem maior que dentro.
    flagged_exact: Rate
    unflagged_exact: Rate


class TagStat(BaseModel):
    tag: str
    # Mídias com resposta que têm a tag na Biblioteca.
    with_tag: int
    # Mídias a que o app daria a tag.
    given: int
    # Mídias que têm a tag e a receberiam.
    hits: int


class GroupOutcomes(BaseModel):
    """Como o modelo respondeu os grupos que ele respondeu."""

    total: int
    tag: int
    new_tag: int
    none_of_these: int


class FailureReason(BaseModel):
    reason: str
    count: int


class Failures(BaseModel):
    # Grupos processados (com resposta válida ou falha) e quantos falharam.
    processed: int
    failed: int
    reasons: list[FailureReason]


class Timing(BaseModel):
    # Grupos com resposta, as mídias deles e o tempo médio por mídia.
    answered_groups: int
    media: int
    seconds_per_media: float | None
    # As fotos da pasta de entrada de agora e o tempo que levariam no ritmo médio.
    inbox_photos: int | None
    projected_hours: float | None


class Simulation(BaseModel):
    """A simulação de aprovações: a primeira metade dos grupos, em ordem de tempo, entrou como
    aprovada com as tags verdadeiras, e a outra metade foi medida duas vezes na mesma rodada. O
    relatório inteiro vale para a passada com as aprovações."""

    approved_groups: int
    approved_media: int
    # Os grupos da metade medida, e quantos deles já têm as duas passadas respondidas.
    measured_groups: int
    compared_groups: int
    # O acerto dos grupos comparados com o índice e o calendário sem nenhuma foto da amostra...
    without_approvals: Levels
    # ...e com a metade aprovada e as tags verdadeiras dela.
    with_approvals: Levels


class LevelZeroRow(BaseModel):
    """O que um corte do nível 0 faz na rodada: a cobertura (as mídias que as fotos parecidas
    resolvem, das avaliadas) e a precisão (as resolvidas com a tag exata certa, das resolvidas)."""

    cutoff: float
    # O corte que a classificação usa sem o usuário escolher.
    is_default: bool
    coverage: Rate
    precision: Rate


class Report(BaseModel):
    # A tag que a mídia receberia (a de conteúdo, se destoa; senão a do grupo) contra as tags dela
    # na Biblioteca, nos grupos com a lista inteira.
    levels: Levels
    # O teto sobre os mesmos grupos: o acerto se todo grupo recebesse a tag mais comum entre as
    # mídias dele.
    ceiling: Rate
    unseen: UnseenEvents
    name_quality: NameQuality
    ideal: IdealTagReport
    # Grupos com a lista inteira em que toda mídia recebeu uma das tags dela: os que a Revisão
    # aprova com um clique.
    one_click: Rate
    attention: AttentionReport
    groups: GroupOutcomes
    # As chamadas ao modelo gastas nos grupos processados.
    calls: int
    tags: list[TagStat]
    failures: Failures
    timing: Timing
    # Grupos que ainda esperam resposta.
    pending: int
    # Preenchido pelas rodadas que simularam aprovações.
    simulation: Simulation | None = None
    # O nível 0 em cada corte, sobre os grupos da lista inteira.
    level_zero: list[LevelZeroRow] = []


def received_tag(group: EvalGroup, item: EvalItem) -> str | None:
    """A tag que a mídia receberia: a de conteúdo, se ela destoa do grupo; senão a do grupo."""
    return item.content_tag or group.group_tag


def parent_path(tag: str) -> str | None:
    """`Evento/Natal` tem como pai `Evento`; a tag de primeiro nível não tem pai."""
    head, separator, _ = tag.rpartition("/")
    return head if separator else None


def first_segment(tag: str) -> str:
    return tag.split("/", 1)[0]


def is_same_type(received: str, true: str) -> bool:
    """A tag dada é a certa, o pai direto dela ou uma filha direta dela."""
    return received == true or parent_path(true) == received or parent_path(received) == true


def is_same_branch(received: str, true: str) -> bool:
    return first_segment(received) == first_segment(true)


def _matches_any(
    received: str | None, true_tags: Sequence[str], match: Callable[[str, str], bool]
) -> bool:
    return received is not None and any(match(received, true) for true in true_tags)


def ceiling_hits(items: Sequence[EvalItem]) -> int:
    """As mídias que acertam se o grupo recebesse a tag mais comum entre elas."""
    counts = Counter(tag for item in items for tag in set(item.true_tags))
    return max(counts.values(), default=0)


def level_zero_results(known: Sequence[GroupRows]) -> list[CutoffResult]:
    """O que cada corte do nível 0 resolve nos grupos: o grupo é resolvido pelas duas maiores
    parcelas do voto que a rodada gravou, e a tag resolvida acerta nas mídias que a têm."""
    media = sum(len(row.items) for row in known)
    results = [CutoffResult(cutoff, media, 0, 0) for cutoff in CUTOFFS]
    for row in known:
        ranked = ranked_shares_of(row.group.candidates or [])
        for position, cutoff in enumerate(CUTOFFS):
            tag = resolved_tag(ranked, cutoff)
            if tag is None:
                continue
            before = results[position]
            hits = sum(1 for item in row.items if tag in item.true_tags)
            results[position] = CutoffResult(
                cutoff, before.evaluated, before.resolved + len(row.items), before.correct + hits
            )
    return results


def _level_zero_rows(known: Sequence[GroupRows]) -> list[LevelZeroRow]:
    results = level_zero_results(known)
    default = default_cutoff(results)
    return [
        LevelZeroRow(
            cutoff=result.cutoff,
            is_default=result.cutoff == default,
            coverage=Rate(hits=result.resolved, total=result.evaluated),
            precision=Rate(hits=result.correct, total=result.resolved),
        )
        for result in results
    ]


def _unseen_events(done: Sequence[GroupRows], branches: Sequence[str]) -> UnseenEvents:
    """Os grupos de evento inédito julgados pela resposta de grupo: tag nova no ramo certo e no
    tipo certo."""
    unseen = [row for row in done if row.group.hidden_tag is not None]
    branch_hits = 0
    type_total = 0
    type_hits = 0
    for row in unseen:
        hidden, new_tag = row.group.hidden_tag, row.group.new_tag
        assert hidden is not None
        parent = parent_path(hidden)
        has_parent = parent is not None and parent in branches
        type_total += has_parent
        if new_tag is None:
            continue
        branch_hits += is_same_branch(new_tag["branch"], hidden)
        type_hits += has_parent and new_tag["branch"] == parent
    return UnseenEvents(
        groups=len(unseen),
        media=sum(len(row.items) for row in unseen),
        new_tag=sum(1 for row in unseen if row.group.new_tag is not None),
        existing_tag=sum(1 for row in unseen if row.group.group_tag is not None),
        none_of_these=sum(
            1 for row in unseen if row.group.group_tag is None and row.group.new_tag is None
        ),
        branch=Rate(hits=branch_hits, total=len(unseen)),
        type=Rate(hits=type_hits, total=type_total),
    )


def _name_quality(
    proposed: Sequence[EvalGroup],
    similarity_of: Callable[[EvalGroup], float | None],
    embedding_model: str | None,
) -> NameQuality:
    similarities = [
        similarity for group in proposed if (similarity := similarity_of(group)) is not None
    ]
    reason = None
    if len(similarities) < len(proposed):
        missing = len(proposed) - len(similarities)
        reason = (
            NO_EMBEDDING_MODEL_REASON
            if embedding_model is None
            else f"O servidor não devolveu o embedding de {missing} "
            f"{'nome' if missing == 1 else 'nomes'}."
        )
    return NameQuality(
        proposed=len(proposed),
        measured=len(similarities),
        mean_similarity=sum(similarities) / len(similarities) if similarities else None,
        embedding_model=embedding_model,
        reason=reason,
    )


def _ideal_tag_report(done: Sequence[GroupRows], embedding_model: str | None) -> IdealTagReport:
    known = [row for row in done if row.group.hidden_tag is None]
    exact = branch = media = 0
    for row in known:
        ideal = row.group.ideal_tag
        for item in row.items:
            media += 1
            exact += ideal is not None and ideal in item.true_tags
            branch += _matches_any(ideal, item.true_tags, is_same_branch)
    unseen = [
        row.group
        for row in done
        if row.group.hidden_tag is not None and row.group.ideal_tag is not None
    ]
    return IdealTagReport(
        exact=Rate(hits=exact, total=media),
        branch=Rate(hits=branch, total=media),
        without_ideal=sum(1 for row in known if row.group.ideal_tag is None),
        unseen_name=_name_quality(unseen, lambda group: group.ideal_similarity, embedding_model),
    )


def compute_report(
    rows: Sequence[GroupRows],
    *,
    branches: Sequence[str] = (),
    embedding_model: str | None = None,
    inbox_photos: int | None = None,
) -> Report:
    """As falhas e os grupos pendentes ficam fora das contas de acerto e de teto, e os grupos de
    evento inédito (a tag certa saiu da lista) só entram na própria seção."""
    done = [row for row in rows if row.group.status == "done"]
    failed = [row for row in rows if row.group.status == "failed"]
    known = [row for row in done if row.group.hidden_tag is None]

    exact = type_ = branch = 0
    flagged_exact = flagged_media = unflagged_exact = unflagged_media = 0
    media = 0
    ceiling = 0
    one_click = 0
    with_tag: Counter[str] = Counter()
    given: Counter[str] = Counter()
    tag_hits: Counter[str] = Counter()
    for row in known:
        ceiling += ceiling_hits(row.items)
        group_exact = 0
        for item in row.items:
            media += 1
            tag = received_tag(row.group, item)
            true = set(item.true_tags)
            with_tag.update(true)
            type_ += _matches_any(tag, item.true_tags, is_same_type)
            branch += _matches_any(tag, item.true_tags, is_same_branch)
            if tag is not None:
                given[tag] += 1
                if tag in true:
                    group_exact += 1
                    tag_hits[tag] += 1
        exact += group_exact
        if row.group.attention is None:
            unflagged_exact += group_exact
            unflagged_media += len(row.items)
        else:
            flagged_exact += group_exact
            flagged_media += len(row.items)
        one_click += bool(row.items) and group_exact == len(row.items)

    outcomes = GroupOutcomes(
        total=len(done),
        tag=sum(1 for row in done if row.group.group_tag is not None),
        new_tag=sum(1 for row in done if row.group.new_tag is not None),
        none_of_these=sum(
            1 for row in done if row.group.group_tag is None and row.group.new_tag is None
        ),
    )
    reasons = Counter(row.group.failure_reason or "sem motivo" for row in failed)
    failures = Failures(
        processed=len(done) + len(failed),
        failed=len(failed),
        reasons=[
            FailureReason(reason=reason, count=count)
            for reason, count in sorted(reasons.items(), key=lambda pair: (-pair[1], pair[0]))
        ],
    )

    # Só o servidor que respondeu entra no tempo; a falha antes dele não conta.
    timed = [
        row
        for row in rows
        if row.group.seconds is not None
        and (row.group.status == "done" or row.group.raw_text is not None)
    ]
    timed_media = sum(len(row.items) for row in timed)
    total_seconds = sum(row.group.seconds or 0.0 for row in timed)
    per_media = total_seconds / timed_media if timed_media else None
    timing = Timing(
        answered_groups=len(timed),
        media=timed_media,
        seconds_per_media=per_media,
        inbox_photos=inbox_photos,
        projected_hours=(
            None
            if per_media is None or inbox_photos is None
            else inbox_photos * per_media / SECONDS_PER_HOUR
        ),
    )

    return Report(
        levels=Levels(
            exact=Rate(hits=exact, total=media),
            type=Rate(hits=type_, total=media),
            branch=Rate(hits=branch, total=media),
        ),
        ceiling=Rate(hits=ceiling, total=media),
        unseen=_unseen_events(done, branches),
        name_quality=_name_quality(
            [
                row.group
                for row in done
                if row.group.hidden_tag is not None and row.group.new_tag is not None
            ],
            lambda group: group.name_similarity,
            embedding_model,
        ),
        ideal=_ideal_tag_report(done, embedding_model),
        one_click=Rate(hits=one_click, total=len(known)),
        attention=AttentionReport(
            groups=Rate(
                hits=sum(1 for row in done if row.group.attention is not None), total=len(done)
            ),
            flagged_exact=Rate(hits=flagged_exact, total=flagged_media),
            unflagged_exact=Rate(hits=unflagged_exact, total=unflagged_media),
        ),
        groups=outcomes,
        calls=sum(row.group.calls or 0 for row in rows),
        tags=[
            TagStat(tag=tag, with_tag=with_tag[tag], given=given[tag], hits=tag_hits[tag])
            for tag in sorted({*with_tag, *given})
        ],
        failures=failures,
        timing=timing,
        pending=sum(1 for row in rows if row.group.status == "pending"),
        level_zero=_level_zero_rows(known),
    )
