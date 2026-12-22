"""Medição da descoberta de categorias: os nomes que o modelo deu aos grupos que ficaram sem tag
se juntam por parecença do embedding de texto do jeito que uma pessoa os juntaria à mão?

O CSV sai daqui com os grupos sem tag, a pessoa escreve o grupo de cada linha, e a medição agrupa
os embeddings de cada modelo e texto numa faixa de cortes e compara com os grupos à mão."""

import csv
import io
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal, cast, get_args

import httpx
import numpy as np
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..classification.clustering import average_linkage
from ..classification.models import ClassificationGroup
from ..jobs import Job, JobContext, JobStatus, Work
from ..llm import LlmError, embed_texts
from ..state import StateDatabase
from .models import DiscoveryResult, DiscoveryRun
from .report import Rate

# O texto que vira embedding: a descrição, a tag ideal ou as duas juntas.
DiscoveryText = Literal["description", "ideal_tag", "both"]
TEXTS: tuple[DiscoveryText, ...] = get_args(DiscoveryText)

# Os cortes medidos: a distância de cosseno até a qual dois grupos ainda se juntam.
CUTOFFS = tuple(round(step * 0.05, 2) for step in range(1, 13))

# Os desfechos dos grupos que ficaram sem uma tag da lista.
EXPORTED_OUTCOMES = ("none_of_these", "new")
COLUMNS = ("group_id", "description", "ideal_tag", "manual_group")
# O Excel em pt-BR abre direto o CSV com `;` e o BOM do UTF-8.
DELIMITER = ";"
EXPORT_ENCODING = "utf-8-sig"
# O Excel em pt-BR grava o "CSV (separado por vírgulas)" em Windows-1252.
FALLBACK_ENCODING = "cp1252"
# Quantos textos vão em cada pedido de embeddings.
EMBED_BATCH = 32

NO_GROUPS_MESSAGE = (
    "Ainda não há grupos sem tag para exportar: eles aparecem quando a classificação responde "
    '"nenhuma destas" ou propõe uma tag nova, com descrição ou tag ideal.'
)
NO_FILLED_ROWS_MESSAGE = (
    "Nenhuma linha do CSV tem o grupo à mão preenchido: escreva o grupo de cada linha na coluna "
    "manual_group e salve o arquivo."
)
FEW_ROWS_MESSAGE = "Menos de duas linhas têm este texto: não há o que agrupar."


class DiscoveryError(Exception):
    """O pedido não dá para atender; a mensagem é para quem usa o app."""


@dataclass(frozen=True)
class ManualRow:
    """Uma linha do CSV preenchido."""

    group_id: str
    description: str
    ideal_tag: str
    manual_group: str


@dataclass(frozen=True)
class Comparison:
    """O agrupamento de um corte comparado com os grupos à mão, sobre as mesmas linhas."""

    groups: int
    exact: int
    predicted_pairs: int
    manual_pairs: int
    pair_hits: int


# Exportar.


def exportable_groups(session: Session) -> list[ClassificationGroup]:
    """Os grupos sem uma tag da lista ("nenhuma destas" ou tag nova) que têm descrição ou tag
    ideal, na ordem em que foram montados."""
    groups = session.scalars(
        select(ClassificationGroup)
        .where(ClassificationGroup.outcome.in_(EXPORTED_OUTCOMES))
        .order_by(ClassificationGroup.id)
    )
    return [group for group in groups if _clean(group.description) or _clean(group.ideal_tag)]


def _clean(value: str | None) -> str:
    return (value or "").strip()


def export_file_name(now: datetime, attempt: int) -> str:
    stamp = now.strftime("%Y-%m-%d-%H%M")
    suffix = "" if attempt == 1 else f"-{attempt}"
    return f"descoberta-{stamp}{suffix}.csv"


def export_groups(session: Session, folder: Path, now: datetime) -> tuple[Path, int]:
    """Grava os grupos sem tag num CSV novo da pasta e devolve o caminho e quantos grupos foram.
    Um arquivo que já existe nunca é sobrescrito: o nome ganha um número."""
    if not folder.is_dir():
        raise DiscoveryError(f"A pasta {folder} não existe.")
    groups = exportable_groups(session)
    if not groups:
        raise DiscoveryError(NO_GROUPS_MESSAGE)
    attempt = 1
    while True:
        path = folder / export_file_name(now, attempt)
        try:
            file = path.open("x", encoding=EXPORT_ENCODING, newline="")
        except FileExistsError:
            attempt += 1
            continue
        break
    with file:
        writer = csv.writer(file, delimiter=DELIMITER)
        writer.writerow(COLUMNS)
        for group in groups:
            writer.writerow([group.id, _clean(group.description), _clean(group.ideal_tag), ""])
    return path, len(groups)


# Ler o CSV preenchido.


def _decode(raw: bytes) -> str:
    try:
        return raw.decode(EXPORT_ENCODING)
    except UnicodeDecodeError:
        return raw.decode(FALLBACK_ENCODING)


def read_filled_csv(path: Path) -> list[ManualRow]:
    """As linhas com o grupo à mão preenchido; as outras ficam de fora. Aceita o CSV como saiu
    daqui e como o Excel o salva de novo (com `;` ou `,`, em UTF-8 ou Windows-1252)."""
    if not path.is_file():
        raise DiscoveryError(f"O arquivo {path} não existe.")
    try:
        text = _decode(path.read_bytes())
    except OSError as error:
        raise DiscoveryError(f"Não foi possível ler o arquivo {path}.") from error
    header = text.splitlines()[0] if text else ""
    delimiter = DELIMITER if DELIMITER in header or "," not in header else ","
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)
    fields = {name.strip().lower(): name for name in reader.fieldnames or []}
    for column in COLUMNS[1:]:
        if column not in fields:
            raise DiscoveryError(
                f"O CSV não tem a coluna {column}: use o arquivo que esta tela exporta."
            )
    rows: list[ManualRow] = []
    for record in reader:
        cells = {
            column: (record.get(fields[column]) or "").strip() if column in fields else ""
            for column in COLUMNS
        }
        if not cells["manual_group"]:
            continue
        rows.append(ManualRow(**cells))
    if not rows:
        raise DiscoveryError(NO_FILLED_ROWS_MESSAGE)
    return rows


def manual_key(row: ManualRow) -> str:
    """O grupo à mão sem diferença de maiúsculas e espaços: "Praia" e "praia " são o mesmo."""
    return " ".join(row.manual_group.split()).casefold()


def text_of(row: ManualRow, text: DiscoveryText) -> str:
    """O texto da linha que vira embedding; vazio quando a linha não o tem. As duas juntas usam
    o que houver."""
    if text == "description":
        return row.description
    if text == "ideal_tag":
        return row.ideal_tag
    if row.description and row.ideal_tag:
        return f"{row.description.rstrip(' .')}. {row.ideal_tag}"
    return row.description or row.ideal_tag


# Medir.


def _pairs(size: int) -> int:
    return size * (size - 1) // 2


def compare(labels: Sequence[str], clusters: Sequence[Sequence[int]]) -> Comparison:
    """Compara o agrupamento (índices de `labels`) com os grupos à mão (`labels`): os grupos à mão
    de duas linhas ou mais que saíram com exatamente as mesmas linhas e os pares de linhas no
    mesmo grupo."""
    manual: dict[str, set[int]] = {}
    for index, label in enumerate(labels):
        manual.setdefault(label, set()).add(index)
    predicted = [frozenset(cluster) for cluster in clusters]
    predicted_sets = set(predicted)
    hits = 0
    for cluster in predicted:
        hits += sum(_pairs(count) for count in Counter(labels[index] for index in cluster).values())
    return Comparison(
        groups=len(predicted),
        # Só conta o grupo à mão de duas linhas ou mais: o de uma linha sai igual em qualquer corte
        # baixo, em que nada se junta, e premiaria não agrupar.
        exact=sum(
            1
            for members in manual.values()
            if len(members) >= 2 and frozenset(members) in predicted_sets
        ),
        predicted_pairs=sum(_pairs(len(cluster)) for cluster in predicted),
        manual_pairs=sum(_pairs(len(members)) for members in manual.values()),
        pair_hits=hits,
    )


def normalized(vectors: Sequence[Sequence[float]]) -> np.ndarray:
    matrix = np.asarray(vectors, dtype=np.float64)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.where(norms == 0, 1.0, norms)


def measure_cutoffs(
    vectors: np.ndarray, labels: Sequence[str], cutoffs: Sequence[float] = CUTOFFS
) -> list[tuple[float, Comparison]]:
    """O agrupamento de ligação média em cada corte, comparado com os grupos à mão."""
    return [(cutoff, compare(labels, average_linkage(vectors, cutoff))) for cutoff in cutoffs]


def _precision(comparison: Comparison) -> float:
    # Sem nenhum par formado, a precisão não existe e perde de qualquer uma que exista.
    if comparison.predicted_pairs == 0:
        return -1.0
    return comparison.pair_hits / comparison.predicted_pairs


def _recall(comparison: Comparison) -> float:
    if comparison.manual_pairs == 0:
        return -1.0
    return comparison.pair_hits / comparison.manual_pairs


def best_cutoff(results: Sequence[tuple[float, Comparison]]) -> float | None:
    """O corte que mais reproduz os grupos à mão; no empate, o de maior precisão dos pares, depois
    o de maior cobertura e, por fim, o menor corte."""
    if not results:
        return None
    best = max(
        results,
        key=lambda item: (
            item[1].exact,
            _precision(item[1]),
            _recall(item[1]),
            -item[0],
        ),
    )
    return best[0]


Embed = Callable[[str, list[str]], list[list[float]]]


def embed_in_batches(embed: Embed, model: str, texts: Sequence[str]) -> list[list[float]]:
    vectors: list[list[float]] = []
    for start in range(0, len(texts), EMBED_BATCH):
        vectors.extend(embed(model, list(texts[start : start + EMBED_BATCH])))
    return vectors


def failure_message(error: LlmError, model: str) -> str:
    message = str(error)
    if error.kind == "http":
        return f"{message} Confira se o modelo {model} existe no servidor."
    return message


def _result(
    run_id: int,
    model: str,
    text: DiscoveryText,
    *,
    rows: int,
    manual_groups: int,
    cutoff: float | None = None,
    comparison: Comparison | None = None,
    error: str | None = None,
) -> DiscoveryResult:
    return DiscoveryResult(
        run_id=run_id,
        model=model,
        text=text,
        cutoff=cutoff,
        rows=rows,
        manual_groups=manual_groups,
        groups=0 if comparison is None else comparison.groups,
        exact=0 if comparison is None else comparison.exact,
        predicted_pairs=0 if comparison is None else comparison.predicted_pairs,
        manual_pairs=0 if comparison is None else comparison.manual_pairs,
        pair_hits=0 if comparison is None else comparison.pair_hits,
        error=error,
    )


def measure_combination(
    run_id: int, rows: Sequence[ManualRow], model: str, text: DiscoveryText, embed: Embed
) -> list[DiscoveryResult]:
    """As linhas de resultado de um modelo e um texto: uma por corte, ou uma só com o motivo
    quando não há o que agrupar. A falha do servidor (`LlmError`) sobe para quem chamou."""
    used = [row for row in rows if text_of(row, text)]
    labels = [manual_key(row) for row in used]
    # Os grupos à mão que dá para reproduzir: os de duas linhas ou mais, como no `compare`.
    manual_groups = sum(1 for count in Counter(labels).values() if count >= 2)
    if len(used) < 2:
        return [
            _result(
                run_id,
                model,
                text,
                rows=len(used),
                manual_groups=manual_groups,
                error=FEW_ROWS_MESSAGE,
            )
        ]
    vectors = normalized(embed_in_batches(embed, model, [text_of(row, text) for row in used]))
    return [
        _result(
            run_id,
            model,
            text,
            rows=len(used),
            manual_groups=manual_groups,
            cutoff=cutoff,
            comparison=comparison,
        )
        for cutoff, comparison in measure_cutoffs(vectors, labels)
    ]


def rows_of(run: DiscoveryRun) -> list[ManualRow]:
    return [ManualRow(**row) for row in run.rows]


def done_combinations(session: Session, run_id: int) -> set[tuple[str, str]]:
    return {
        (model, text)
        for model, text in session.execute(
            select(DiscoveryResult.model, DiscoveryResult.text)
            .where(DiscoveryResult.run_id == run_id)
            .distinct()
        )
    }


def make_work(
    database: StateDatabase,
    run_id: int,
    *,
    timeout: float,
    transport: httpx.BaseTransport | None,
) -> Work:
    """O trabalho que mede cada modelo e texto que ainda não tem resultado, gravando cada um
    assim que sai. O andamento conta combinações de modelo e texto. Quando o servidor falha num
    modelo, os outros textos desse modelo ficam com a mesma mensagem, sem pedir de novo."""

    def work(context: JobContext) -> None:
        with database.session() as session:
            run = session.get(DiscoveryRun, run_id)
            if run is None:
                return
            base_url = run.base_url
            models = list(run.models)
            rows = rows_of(run)
            done = done_combinations(session, run_id)

        def embed(model: str, texts: list[str]) -> list[list[float]]:
            return embed_texts(
                base_url, model=model, texts=texts, timeout=timeout, transport=transport
            )

        failures: dict[str, str] = {}
        count = len(done)
        for model in models:
            for text in TEXTS:
                if (model, text) in done:
                    continue
                if context.stop_requested:
                    return
                if model in failures:
                    results = [
                        _result(run_id, model, text, rows=0, manual_groups=0, error=failures[model])
                    ]
                else:
                    try:
                        results = measure_combination(run_id, rows, model, text, embed)
                    except LlmError as error:
                        failures[model] = failure_message(error, model)
                        results = [
                            _result(
                                run_id, model, text, rows=0, manual_groups=0, error=failures[model]
                            )
                        ]
                with database.session() as session:
                    session.add_all(results)
                    session.commit()
                count += 1
                context.advance(count)

    return work


# Resumir.


class DiscoveryCutoff(BaseModel):
    cutoff: float
    # Os grupos que o agrupamento formou e os grupos à mão que saíram com as mesmas linhas.
    groups: int
    exact: int
    # Dos pares que o agrupamento formou, os que estão juntos à mão (precisão); dos pares à mão,
    # os que o agrupamento formou (cobertura).
    pair_precision: Rate
    pair_recall: Rate


class DiscoveryCombination(BaseModel):
    model: str
    text: DiscoveryText
    # As linhas que tinham este texto e os grupos à mão entre elas.
    rows: int
    manual_groups: int
    # Por que a combinação não tem cortes: o servidor falhou ou não havia o que agrupar.
    error: str | None
    # O corte que mais reproduz os grupos à mão; nulo sem cortes.
    best_cutoff: float | None
    cutoffs: list[DiscoveryCutoff]


class DiscoveryRunInfo(BaseModel):
    id: int
    created_at: datetime
    csv_path: str
    base_url: str
    models: list[str]
    # As linhas com o grupo à mão e quantos grupos à mão há entre elas.
    rows: int
    manual_groups: int
    status: JobStatus
    # As combinações de modelo e texto já medidas e o total.
    done: int
    total: int


class DiscoveryReport(BaseModel):
    run: DiscoveryRunInfo
    combinations: list[DiscoveryCombination]


class DiscoveryOverview(BaseModel):
    # Quantos grupos o exportar põe no CSV agora.
    exportable: int
    # Os modelos de embedding que a tela sugere: o da configuração ou o primeiro que o servidor
    # lista; vazio quando nenhum.
    default_models: list[str]


def _latest_status(session: Session, run_id: int) -> JobStatus:
    job = session.scalars(
        select(Job)
        .where(Job.kind == "discovery_eval", Job.subject_id == run_id)
        .order_by(Job.id.desc())
    ).first()
    return "stopped" if job is None else cast(JobStatus, job.status)


def run_info(session: Session, run: DiscoveryRun, *, queued: bool = False) -> DiscoveryRunInfo:
    rows = rows_of(run)
    status = _latest_status(session, run.id)
    return DiscoveryRunInfo(
        id=run.id,
        created_at=run.created_at,
        csv_path=run.csv_path,
        base_url=run.base_url,
        models=list(run.models),
        rows=len(rows),
        manual_groups=len({manual_key(row) for row in rows}),
        status="queued" if queued and status != "running" else status,
        done=len(done_combinations(session, run.id)),
        total=len(run.models) * len(TEXTS),
    )


def _comparison_of(result: DiscoveryResult) -> Comparison:
    return Comparison(
        groups=result.groups,
        exact=result.exact,
        predicted_pairs=result.predicted_pairs,
        manual_pairs=result.manual_pairs,
        pair_hits=result.pair_hits,
    )


def report_of(session: Session, run: DiscoveryRun, *, queued: bool = False) -> DiscoveryReport:
    """O resultado de cada modelo e texto já medido, na ordem dos modelos da medição."""
    results = session.scalars(
        select(DiscoveryResult).where(DiscoveryResult.run_id == run.id).order_by(DiscoveryResult.id)
    ).all()
    by_combination: dict[tuple[str, str], list[DiscoveryResult]] = {}
    for result in results:
        by_combination.setdefault((result.model, result.text), []).append(result)
    combinations: list[DiscoveryCombination] = []
    for model in run.models:
        for text in TEXTS:
            lines = by_combination.get((model, text))
            if not lines:
                continue
            measured = [
                (line.cutoff, _comparison_of(line)) for line in lines if line.cutoff is not None
            ]
            combinations.append(
                DiscoveryCombination(
                    model=model,
                    text=text,
                    rows=lines[0].rows,
                    manual_groups=lines[0].manual_groups,
                    error=next((line.error for line in lines if line.error), None),
                    best_cutoff=best_cutoff(measured),
                    cutoffs=[
                        DiscoveryCutoff(
                            cutoff=cutoff,
                            groups=comparison.groups,
                            exact=comparison.exact,
                            pair_precision=Rate(
                                hits=comparison.pair_hits, total=comparison.predicted_pairs
                            ),
                            pair_recall=Rate(
                                hits=comparison.pair_hits, total=comparison.manual_pairs
                            ),
                        )
                        for cutoff, comparison in measured
                    ],
                )
            )
    return DiscoveryReport(run=run_info(session, run, queued=queued), combinations=combinations)


def clean_models(names: Sequence[str]) -> list[str]:
    """Os nomes sem espaço nas pontas, sem vazio e sem repetição, na ordem dada."""
    cleaned: list[str] = []
    for name in names:
        name = name.strip()
        if name and name not in cleaned:
            cleaned.append(name)
    return cleaned
