import hashlib
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import numpy as np
import pytest
from PIL import Image
from sqlalchemy import select

from backend.classification.calendar import CalendarEntry
from backend.classification.evidence import (
    STRONG_SHARE,
    Candidate,
    attention_reason,
    build_candidates,
    file_origin,
    query_vectors,
)
from backend.digikam.db import MediaItem
from backend.inventory.signals import is_messaging_by_name
from backend.jobs import JobContext, JobRunner
from backend.similarity.embedder import (
    IMAGE_SIDE,
    EmbeddingError,
    EmbeddingStopped,
    ModelSpec,
    OnnxEmbedderLoader,
    download_model,
    normalize,
    preprocess,
)
from backend.similarity.index import (
    PHASE_INDEX,
    SimilarIndex,
    Votes,
    labeled_photos,
    load_index,
    update_index,
)
from backend.similarity.models import PhotoVector
from backend.similarity.signal import NO_PHOTOS_REASON, missing_note, prepare_signal
from backend.state import StateDatabase
from helpers import FakeEmbedder, FakeEmbedderLoader, start_job

NATAL, PRAIA = "Evento/Natal", "Lugar/Praia"
SUGGESTIBLE = {NATAL, PRAIA}
RED, BLUE = (220, 30, 30), (30, 30, 220)
DAY = datetime(2024, 6, 1, 10, 0)


@pytest.fixture
def database(app_dirs: Path) -> Iterator[StateDatabase]:
    state = StateDatabase()
    state.open()
    yield state
    state.close()


@pytest.fixture
def runner(database: StateDatabase) -> JobRunner:
    return JobRunner(database)


def run_in_job(runner: JobRunner, work) -> None:
    """Roda `work(context)` como um trabalho de verdade e espera o fim."""
    start_job(runner, "classification", 1, done=0, total=1, work=work)
    runner.wait(10)


def photo(
    folder: Path,
    name: str,
    color: tuple[int, int, int],
    *,
    tags: tuple[str, ...] = (NATAL,),
    item_id: int,
    taken_at: datetime | None = DAY,
) -> MediaItem:
    path = folder / name
    Image.new("RGB", (64, 48), color).save(path, format="JPEG")
    return MediaItem(id=item_id, kind="photo", path=path, tags=tags, taken_at=taken_at)


def vector_rows(database: StateDatabase) -> dict[str, PhotoVector]:
    with database.session() as session:
        return {row.path: row for row in session.scalars(select(PhotoVector))}


# --- o pré-processamento --------------------------------------------------------------------


@pytest.mark.parametrize("size", [(640, 480), (480, 640), (224, 224), (100, 300)])
def test_the_preprocessing_gives_one_normalized_224_square_whatever_the_photo_shape(
    size: tuple[int, int],
) -> None:
    tensor = preprocess(Image.new("RGB", size, (255, 255, 255)))

    assert tensor.shape == (1, 3, IMAGE_SIDE, IMAGE_SIDE)
    assert tensor.dtype == np.float32
    # Branco puro: (1 - média) / desvio, canal a canal.
    assert tensor[0, 0, 0, 0] == pytest.approx((1 - 0.48145466) / 0.26862954, rel=1e-4)
    assert tensor[0, 2, 100, 100] == pytest.approx((1 - 0.40821073) / 0.27577711, rel=1e-4)


def test_the_vector_comes_out_with_length_one_and_the_zero_vector_stays_zero() -> None:
    assert float(np.linalg.norm(normalize(np.array([[3.0, 4.0]])))) == pytest.approx(1.0)
    assert not normalize(np.zeros(4)).any()


# --- o download do modelo -------------------------------------------------------------------

PAYLOAD = b"modelo de mentira" * 100
SPEC = ModelSpec(
    name="teste",
    url="http://modelo.test/model.onnx",
    file_name="teste.onnx",
    size=len(PAYLOAD),
    sha256=hashlib.sha256(PAYLOAD).hexdigest(),
)


def serving(payload: bytes, status: int = 200) -> httpx.MockTransport:
    return httpx.MockTransport(lambda request: httpx.Response(status, content=payload))


def test_the_download_keeps_the_file_only_after_size_and_hash_match(tmp_path: Path) -> None:
    target = tmp_path / "models" / SPEC.file_name
    seen: list[int] = []

    download_model(
        SPEC,
        target,
        transport=serving(PAYLOAD),
        progress=lambda done, total: seen.append(done),
        should_stop=lambda: False,
    )

    assert target.read_bytes() == PAYLOAD
    assert seen[-1] == len(PAYLOAD)
    assert not list(target.parent.glob("*.part"))


def test_a_download_with_the_wrong_hash_is_discarded(tmp_path: Path) -> None:
    target = tmp_path / SPEC.file_name
    corrupted = b"x" * len(PAYLOAD)

    with pytest.raises(EmbeddingError, match="não confere"):
        download_model(
            SPEC,
            target,
            transport=serving(corrupted),
            progress=lambda done, total: None,
            should_stop=lambda: False,
        )

    assert not target.exists()
    assert not list(tmp_path.glob("*.part"))


def test_a_download_that_fails_names_the_reason_and_leaves_no_file(tmp_path: Path) -> None:
    target = tmp_path / SPEC.file_name

    with pytest.raises(EmbeddingError, match="erro HTTP 503"):
        download_model(
            SPEC,
            target,
            transport=serving(b"", status=503),
            progress=lambda done, total: None,
            should_stop=lambda: False,
        )

    assert not target.exists()


def test_the_download_stops_when_the_stop_is_requested(tmp_path: Path) -> None:
    target = tmp_path / SPEC.file_name

    with pytest.raises(EmbeddingStopped):
        download_model(
            SPEC,
            target,
            transport=serving(PAYLOAD),
            progress=lambda done, total: None,
            should_stop=lambda: True,
        )

    assert not target.exists()
    assert not list(tmp_path.glob("*.part"))


def test_the_loader_downloads_once_and_reuses_the_file(
    database: StateDatabase, runner: JobRunner
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, content=PAYLOAD)

    opened: list[Path] = []

    def open_model(spec: ModelSpec, path: Path) -> FakeEmbedder:
        opened.append(path)
        return FakeEmbedder()

    loader = OnnxEmbedderLoader(SPEC, transport=httpx.MockTransport(handler), open_model=open_model)

    run_in_job(runner, lambda context: loader.load(context))
    run_in_job(runner, lambda context: loader.load(context))

    assert len(requests) == 1
    assert len(opened) == 2
    assert loader.model_path().read_bytes() == PAYLOAD


# --- o índice incremental -------------------------------------------------------------------


def test_the_index_embeds_the_new_photos_and_only_the_changed_or_new_ones_after(
    tmp_path: Path, database: StateDatabase, runner: JobRunner
) -> None:
    first = photo(tmp_path, "a.jpg", RED, item_id=1)
    second = photo(tmp_path, "b.jpg", BLUE, item_id=2, tags=(PRAIA,))
    embedder = FakeEmbedder()

    def first_pass(context: JobContext) -> None:
        update = update_index(database, context, embedder, [first, second], SUGGESTIBLE)
        assert (update.size, update.computed, update.skipped) == (2, 2, 0)

    run_in_job(runner, first_pass)
    assert len(embedder.embedded) == 2

    # b.jpg muda de conteúdo e tamanho; c.jpg é nova; a.jpg segue igual mas ganha uma tag.
    Image.new("RGB", (80, 60), (30, 220, 30)).save(second.path, format="JPEG")
    third = photo(tmp_path, "c.jpg", RED, item_id=3)
    first_retagged = MediaItem(
        id=1, kind="photo", path=first.path, tags=(NATAL, PRAIA), taken_at=DAY
    )
    embedder.embedded.clear()

    def second_pass(context: JobContext) -> None:
        update = update_index(
            database, context, embedder, [first_retagged, second, third], SUGGESTIBLE
        )
        assert (update.size, update.computed) == (3, 2)

    run_in_job(runner, second_pass)

    assert sorted(Path(str(path)).name for path in embedder.embedded) == ["b.jpg", "c.jpg"]
    rows = vector_rows(database)
    assert rows[str(first.path)].tags == [NATAL, PRAIA]


def test_the_photo_that_left_the_collection_leaves_the_index(
    tmp_path: Path, database: StateDatabase, runner: JobRunner
) -> None:
    kept = photo(tmp_path, "a.jpg", RED, item_id=1)
    gone = photo(tmp_path, "b.jpg", BLUE, item_id=2)
    embedder = FakeEmbedder()

    run_in_job(
        runner, lambda context: update_index(database, context, embedder, [kept, gone], SUGGESTIBLE)
    )
    run_in_job(
        runner, lambda context: update_index(database, context, embedder, [kept], SUGGESTIBLE)
    )

    assert list(vector_rows(database)) == [str(kept.path)]


def test_a_photo_that_does_not_open_is_skipped_and_the_rest_is_indexed(
    tmp_path: Path, database: StateDatabase, runner: JobRunner
) -> None:
    good = photo(tmp_path, "a.jpg", RED, item_id=1)
    broken_path = tmp_path / "quebrada.jpg"
    broken_path.write_bytes(b"isto nao e uma imagem")
    broken = MediaItem(id=2, kind="photo", path=broken_path, tags=(NATAL,), taken_at=DAY)
    results = []

    run_in_job(
        runner,
        lambda context: results.append(
            update_index(database, context, FakeEmbedder(), [good, broken], SUGGESTIBLE)
        ),
    )

    assert (results[0].size, results[0].skipped) == (1, 1)
    assert list(vector_rows(database)) == [str(good.path)]


def test_only_labeled_photos_that_exist_enter_the_universe(tmp_path: Path) -> None:
    labeled = photo(tmp_path, "a.jpg", RED, item_id=1)
    unlabeled = photo(tmp_path, "b.jpg", RED, item_id=2, tags=("Interno/x",))
    missing = MediaItem(id=3, kind="photo", path=tmp_path / "sumiu.jpg", tags=(NATAL,))
    video = MediaItem(id=4, kind="video", path=tmp_path / "v.mp4", tags=(NATAL,))

    assert labeled_photos([video, missing, unlabeled, labeled], SUGGESTIBLE) == [labeled]


# --- o voto das fotos parecidas -------------------------------------------------------------


def unit(*values: float) -> np.ndarray:
    return normalize(np.array(values, dtype=np.float32))


def index_of(*rows: tuple[np.ndarray, tuple[str, ...], datetime | None, str]) -> SimilarIndex:
    return SimilarIndex(
        paths=tuple(row[3] for row in rows),
        vectors=np.stack([row[0] for row in rows]),
        tags=tuple(row[1] for row in rows),
        taken_at=np.array(
            [np.datetime64(row[2], "us") if row[2] else np.datetime64("NaT", "us") for row in rows],
            dtype="datetime64[us]",
        ),
    )


def test_the_neighbors_vote_with_the_weight_of_their_similarity() -> None:
    index = index_of(
        (unit(1, 0), (NATAL,), DAY, "a"),
        (unit(1, 0.1), (NATAL,), DAY, "b"),
        (unit(0, 1), (PRAIA,), DAY, "c"),
    )

    votes = index.vote([unit(1, 0)])

    assert votes.top(2) == [NATAL]
    assert votes.counts == {NATAL: 2}
    assert votes.share(NATAL) == pytest.approx(1.0)
    assert votes.share(PRAIA) == 0


def test_the_event_days_and_the_group_own_photos_are_left_out_of_the_vote() -> None:
    event_day = datetime(2024, 6, 1, 12, 0)
    index = index_of(
        (unit(1, 0), (NATAL,), event_day, "do-grupo"),
        (unit(1, 0), (NATAL,), event_day + timedelta(days=1), "dia-seguinte"),
        (unit(1, 0.2), (PRAIA,), datetime(2023, 6, 1, 12, 0), "outro-ano"),
        (unit(1, 0.3), (PRAIA,), None, "sem-data"),
    )
    span = (event_day, event_day)

    full = index.vote([unit(1, 0)])
    unseen = index.vote(
        [unit(1, 0)],
        exclude_paths={"do-grupo"},
        exclude_span=span,
        window=timedelta(days=2),
    )

    assert set(full.counts) == {NATAL, PRAIA}
    # O evento (as fotos do grupo e as de até 2 dias) sai; ficam as de outro ano e as sem data.
    assert set(unseen.counts) == {PRAIA}
    assert unseen.neighbors == 2


def test_an_empty_index_or_no_query_gives_an_empty_vote() -> None:
    index = index_of((unit(1, 0), (NATAL,), DAY, "a"))

    assert index.vote([]) == Votes()
    only_event = index.vote([unit(1, 0)], exclude_paths={"a"})
    assert only_event == Votes()


def test_the_index_loaded_from_the_state_matches_what_was_written(
    tmp_path: Path, database: StateDatabase, runner: JobRunner
) -> None:
    red = photo(tmp_path, "a.jpg", RED, item_id=1)
    blue = photo(tmp_path, "b.jpg", BLUE, item_id=2, tags=(PRAIA,), taken_at=None)
    embedder = FakeEmbedder()
    run_in_job(
        runner, lambda context: update_index(database, context, embedder, [red, blue], SUGGESTIBLE)
    )

    index = load_index(database, embedder.model_name)
    votes = index.vote(index.vectors_of([str(red.path)]))

    assert index.size == 2
    assert votes.top(1) == [NATAL]
    assert load_index(database, "outro-modelo").size == 0


def test_the_query_of_a_group_uses_the_middle_frame_of_a_single_video_and_skips_what_fails(
    tmp_path: Path,
) -> None:
    sources: list = [photo(tmp_path, f"{n}.jpg", RED, item_id=n).path for n in range(3)]
    sources.append(tmp_path / "nao-abre.jpg")
    (tmp_path / "nao-abre.jpg").write_bytes(b"nada")
    sources.append(None)
    embedder = FakeEmbedder()

    assert len(query_vectors(embedder, sources, single_video=False)) == 3
    embedder.embedded.clear()
    query_vectors(embedder, sources, single_video=True)
    assert embedder.embedded == [sources[len(sources) // 2]]


# --- o sinal e o que falta ------------------------------------------------------------------


def test_the_signal_is_ready_when_the_model_loads_and_the_index_has_photos(
    tmp_path: Path, database: StateDatabase, runner: JobRunner
) -> None:
    items = [photo(tmp_path, "a.jpg", RED, item_id=1)]
    signals = []

    run_in_job(
        runner,
        lambda context: signals.append(
            prepare_signal(context, database, FakeEmbedderLoader(), items, SUGGESTIBLE)
        ),
    )

    (signal,) = signals
    assert signal.note is None and signal.photos == 1 and signal.embedder is not None


def test_an_empty_collection_leaves_the_signal_out_with_the_reason_in_the_job(
    database: StateDatabase, runner: JobRunner
) -> None:
    signals = []

    run_in_job(
        runner,
        lambda context: signals.append(
            prepare_signal(context, database, FakeEmbedderLoader(), [], SUGGESTIBLE)
        ),
    )

    (signal,) = signals
    assert signal.index is None and signal.photos is None
    assert signal.note == missing_note(NO_PHOTOS_REASON)
    with database.session() as session:
        from backend.jobs import Job

        assert session.scalars(select(Job.notice)).one() == signal.note


def test_a_failed_model_load_leaves_the_signal_out_with_the_reason(
    tmp_path: Path, database: StateDatabase, runner: JobRunner
) -> None:
    items = [photo(tmp_path, "a.jpg", RED, item_id=1)]
    signals = []

    run_in_job(
        runner,
        lambda context: signals.append(
            prepare_signal(
                context, database, FakeEmbedderLoader(error="sem conexão"), items, SUGGESTIBLE
            )
        ),
    )

    (signal,) = signals
    assert signal.embedder is None
    assert signal.note == missing_note("sem conexão")


def test_the_collection_where_no_photo_opens_leaves_the_signal_out(
    tmp_path: Path, database: StateDatabase, runner: JobRunner
) -> None:
    path = tmp_path / "quebrada.jpg"
    path.write_bytes(b"nada")
    items = [MediaItem(id=1, kind="photo", path=path, tags=(NATAL,), taken_at=DAY)]
    signals = []

    run_in_job(
        runner,
        lambda context: signals.append(
            prepare_signal(context, database, FakeEmbedderLoader(), items, SUGGESTIBLE)
        ),
    )

    assert signals[0].index is None
    assert signals[0].note == missing_note(NO_PHOTOS_REASON)


def test_the_index_phase_counts_the_photos_to_embed(
    tmp_path: Path, database: StateDatabase, runner: JobRunner
) -> None:
    items = [photo(tmp_path, f"{n}.jpg", RED, item_id=n) for n in range(3)]
    phases: list[str | None] = []

    def work(context: JobContext) -> None:
        prepare_signal(context, database, FakeEmbedderLoader(), items, SUGGESTIBLE)
        current = runner.current()
        phases.append(current.phase if current else None)

    run_in_job(runner, work)

    assert phases == [PHASE_INDEX]


# --- os candidatos e a atenção --------------------------------------------------------------


def votes_for(**weights: float) -> Votes:
    total = sum(weights.values())
    return Votes(
        weights=dict(weights),
        counts={tag: 5 for tag in weights},
        neighbors=10,
        total_weight=total,
    )


def test_a_candidate_gathers_the_reasons_from_the_similar_photos_the_calendar_and_the_usage() -> (
    None
):
    votes = votes_for(**{NATAL: 7.0, PRAIA: 3.0})
    calendar = [CalendarEntry(tag=NATAL, media=3, years=[2022, 2023])]

    candidates = build_candidates(votes, calendar, {NATAL: 40, PRAIA: 1})

    by_tag = {candidate.tag: candidate for candidate in candidates}
    assert by_tag[NATAL].share == pytest.approx(0.7)
    assert by_tag[NATAL].reasons == [
        "5 de 10 fotos parecidas têm esta tag",
        "perto desta data em 2022 e 2023",
        "40 mídias têm esta tag no acervo",
    ]
    assert by_tag[PRAIA].reasons[-1] == "1 mídia tem esta tag no acervo"


def test_the_hidden_tag_and_the_tags_outside_the_list_are_never_candidates() -> None:
    votes = votes_for(**{NATAL: 7.0, PRAIA: 3.0, "Outra/Tag": 1.0})
    calendar = [CalendarEntry(tag=NATAL, media=1, years=[2022])]

    candidates = build_candidates(votes, calendar, {}, allowed={NATAL, PRAIA}, hidden_tag=NATAL)

    assert [candidate.tag for candidate in candidates] == [PRAIA]


def test_without_any_signal_there_are_no_candidates() -> None:
    assert build_candidates(Votes(), [], {}) == []


def attention(
    *,
    kind: str = "existing",
    tag: str | None = NATAL,
    confidence: str = "high",
    missing: str = "",
    note: str = "",
    candidates: list[Candidate] | None = None,
) -> str | None:
    return attention_reason(
        kind=kind,  # type: ignore[arg-type]
        tag=tag,
        confidence=confidence,  # type: ignore[arg-type]
        missing=missing,
        model_note=note,
        candidates=candidates or [],
    )


def test_a_confident_answer_that_agrees_with_the_similar_photos_needs_no_attention() -> None:
    leader = Candidate(tag=NATAL, reasons=["x"], share=0.9)

    assert attention(candidates=[leader]) is None
    assert attention(note="o modelo escreveu algo") is None


def test_low_confidence_complement_and_new_tag_each_ask_for_attention() -> None:
    assert attention(confidence="low") == "O modelo tem pouca confiança"
    assert attention(kind="needs_complement", missing="de quem é") == (
        "Falta um complemento: de quem é"
    )
    assert attention(kind="new", tag=None) == "O modelo propõe uma tag nova"


def test_the_model_contradicting_a_strong_vote_asks_for_attention_and_a_weak_vote_does_not() -> (
    None
):
    strong = Candidate(tag=PRAIA, reasons=["x"], share=STRONG_SHARE)
    weak = Candidate(tag=PRAIA, reasons=["x"], share=STRONG_SHARE - 0.05)

    assert attention(candidates=[strong]) == (
        "As fotos parecidas apontam para Lugar/Praia (60% do voto)"
    )
    assert attention(candidates=[weak]) is None


def test_the_note_of_the_model_follows_the_reasons() -> None:
    text = attention(confidence="low", note="a foto está escura")

    assert text == "O modelo tem pouca confiança; a foto está escura"


# --- a origem dos arquivos ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("IMG-20240101-WA0001.jpg", True),
        ("WhatsApp Image 2024-01-01 at 10.00.00.jpeg", True),
        ("IMG_0001.jpg", False),
    ],
)
def test_the_messaging_names_are_recognised(name: str, expected: bool) -> None:
    assert is_messaging_by_name(name) is expected


def test_the_origin_is_the_one_half_or_more_of_the_group_shares(tmp_path: Path) -> None:
    shots = []
    for number in range(3):
        path = tmp_path / f"Screenshot_{number}.png"
        Image.new("RGB", (8, 8)).save(path)
        shots.append(path)
    plain = tmp_path / "foto.jpg"
    Image.new("RGB", (8, 8)).save(plain)

    assert file_origin(shots) == "screenshot"
    assert file_origin([*shots, plain, plain, plain, plain]) is None
    assert file_origin([]) is None
