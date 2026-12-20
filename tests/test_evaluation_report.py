import pytest

from backend.evaluation.models import EvalGroup, EvalItem
from backend.evaluation.names import cosine, leaf_name
from backend.evaluation.report import (
    NO_EMBEDDING_MODEL_REASON,
    GroupRows,
    compute_report,
    received_tag,
)

NATAL = "Evento/Natal"
COMIDA = "Conteúdo/Comida"
CEIA = "Evento/Natal/Ceia"
PASCOA = "Evento/Páscoa"
ANIVERSARIO = "Evento/Aniversário"
MARIA = "Evento/Aniversário/Maria"


def media(true_tags: list[str], content_tag: str | None = None) -> EvalItem:
    return EvalItem(
        group_id=1,
        digikam_image_id=1,
        path="foto.jpg",
        true_tags=true_tags,
        content_tag=content_tag,
    )


def group(
    items: list[EvalItem],
    *,
    tag: str | None = None,
    new_tag: dict[str, str] | None = None,
    status: str = "done",
    seconds: float | None = 2.0,
    calls: int | None = 1,
    reason: str | None = None,
    raw_text: str | None = None,
    hidden: str | None = None,
    similarity: float | None = None,
    ideal: str | None = None,
    ideal_similarity: float | None = None,
    attention: str | None = None,
    candidates: list[dict[str, object]] | None = None,
) -> GroupRows:
    return GroupRows(
        EvalGroup(
            run_id=1,
            calendar=[],
            status=status,
            group_tag=tag,
            new_tag=new_tag,
            calls=calls,
            seconds=seconds,
            failure_reason=reason,
            raw_text=raw_text,
            hidden_tag=hidden,
            name_similarity=similarity,
            ideal_tag=ideal,
            ideal_similarity=ideal_similarity,
            attention=attention,
            candidates=candidates,
        ),
        items,
    )


# --- a tag que a mídia receberia --------------------------------------------------------------


def test_the_media_receives_its_content_tag_when_it_deviates_else_the_group_tag() -> None:
    rows = group([media([NATAL]), media([COMIDA], content_tag=COMIDA)], tag=NATAL)

    assert [received_tag(rows.group, item) for item in rows.items] == [NATAL, COMIDA]


def test_the_media_of_a_new_tag_or_none_of_these_group_receives_nothing() -> None:
    rows = group([media([NATAL])], new_tag={"branch": "Evento", "name": "Páscoa"})

    assert received_tag(rows.group, rows.items[0]) is None


# --- o acerto e o teto ------------------------------------------------------------------------


def test_accuracy_and_ceiling_in_a_case_worked_by_hand() -> None:
    # Grupo 1: o modelo dá Natal; as 3 mídias têm Natal. 3 acertos, teto 3.
    first = group([media([NATAL]), media([NATAL]), media([NATAL, COMIDA])], tag=NATAL)
    # Grupo 2: o modelo dá Comida; 2 mídias têm Comida e 1 tem Natal. 2 acertos, teto 2.
    second = group([media([COMIDA]), media([COMIDA]), media([NATAL])], tag=COMIDA)
    # Grupo 3: o modelo dá Comida; as 2 mídias têm Natal. 0 acertos, teto 2.
    third = group([media([NATAL]), media([NATAL])], tag=COMIDA)
    # Grupo 4: o modelo dá Natal e marca a segunda mídia como Comida. 2 acertos, teto 1.
    fourth = group([media([NATAL]), media([COMIDA], content_tag=COMIDA)], tag=NATAL)
    # Grupo 5: nenhuma destas; 0 acertos, teto 1.
    fifth = group([media([NATAL])])

    report = compute_report([first, second, third, fourth, fifth])

    assert (report.levels.exact.hits, report.levels.exact.total) == (7, 11)
    assert (report.ceiling.hits, report.ceiling.total) == (9, 11)
    assert (
        report.groups.total,
        report.groups.tag,
        report.groups.new_tag,
        report.groups.none_of_these,
    ) == (5, 4, 0, 1)
    by_tag = {stat.tag: stat for stat in report.tags}
    assert (by_tag[NATAL].with_tag, by_tag[NATAL].given, by_tag[NATAL].hits) == (8, 4, 4)
    assert (by_tag[COMIDA].with_tag, by_tag[COMIDA].given, by_tag[COMIDA].hits) == (4, 6, 3)
    assert [stat.tag for stat in report.tags] == [COMIDA, NATAL]


def test_the_attention_row_counts_the_flagged_groups_and_splits_the_exact_hit_rate() -> None:
    # Pede atenção e erra; pede atenção e acerta uma de duas; não pede e acerta as 3.
    flagged_wrong = group([media([NATAL])], tag=COMIDA, attention="Pouca confiança")
    flagged_half = group([media([NATAL]), media([COMIDA])], tag=NATAL, attention="Tag nova")
    clean = group([media([NATAL]), media([NATAL]), media([NATAL])], tag=NATAL)
    failed = group([media([NATAL])], status="failed", reason="fora do esquema")

    report = compute_report([flagged_wrong, flagged_half, clean, failed])

    assert (report.attention.groups.hits, report.attention.groups.total) == (2, 3)
    assert (report.attention.flagged_exact.hits, report.attention.flagged_exact.total) == (1, 3)
    assert (report.attention.unflagged_exact.hits, report.attention.unflagged_exact.total) == (3, 3)


def test_the_ceiling_counts_the_most_common_tag_among_the_media_of_the_group() -> None:
    rows = group([media([NATAL, COMIDA]), media([COMIDA]), media([NATAL])], tag=NATAL)

    report = compute_report([rows])

    assert (report.ceiling.hits, report.ceiling.total) == (2, 3)


def test_a_group_of_a_new_tag_counts_media_without_hits() -> None:
    rows = group([media([NATAL])], new_tag={"branch": "Evento", "name": "Páscoa"})

    report = compute_report([rows])

    assert (report.levels.exact.hits, report.levels.exact.total) == (0, 1)
    assert (report.groups.new_tag, report.groups.none_of_these) == (1, 0)


# --- falhas, pendentes e o tempo --------------------------------------------------------------


def test_failed_and_pending_groups_stay_out_of_accuracy_and_ceiling() -> None:
    done = group([media([NATAL])], tag=NATAL)
    failed = group([media([NATAL])], status="failed", reason="erro HTTP 500", raw_text="quebrou")
    waiting = group([media([NATAL])], status="pending", seconds=None, calls=None)

    report = compute_report([done, failed, waiting])

    assert (report.levels.exact.hits, report.levels.exact.total) == (1, 1)
    assert (report.ceiling.hits, report.ceiling.total) == (1, 1)
    assert (report.failures.processed, report.failures.failed) == (2, 1)
    assert [(r.reason, r.count) for r in report.failures.reasons] == [("erro HTTP 500", 1)]
    assert report.pending == 1


def test_the_calls_are_summed_over_the_processed_groups() -> None:
    rows = [
        group([media([NATAL])], tag=NATAL, calls=2),
        group([media([NATAL])], tag=NATAL, calls=3),
    ]

    assert compute_report(rows).calls == 5


def test_the_time_per_media_projects_the_inbox_and_ignores_a_failure_before_the_server() -> None:
    answered = group([media([NATAL]), media([NATAL])], tag=NATAL, seconds=4.0)
    refused = group([media([NATAL])], status="failed", reason="erro HTTP 500", raw_text="x")
    before_server = group([media([NATAL])], status="failed", reason="sem imagem", seconds=0.1)

    report = compute_report([answered, refused, before_server], inbox_photos=3600)

    # 4 s no grupo de 2 mídias e 2 s na falha que o servidor respondeu: 6 s em 3 mídias, 2 s por
    # mídia; 3600 fotos levariam 7200 s, ou 2 horas.
    assert report.timing.answered_groups == 2
    assert report.timing.media == 3
    assert report.timing.seconds_per_media == 2.0
    assert report.timing.inbox_photos == 3600
    assert report.timing.projected_hours == 2.0


def test_an_empty_run_has_no_time_and_no_projection() -> None:
    report = compute_report([group([media([NATAL])], status="pending", seconds=None)])

    assert report.timing.seconds_per_media is None
    assert report.timing.projected_hours is None
    assert (report.levels.exact.hits, report.levels.exact.total) == (0, 0)


# --- o acerto por nível -----------------------------------------------------------------------


def test_each_level_counts_the_exact_tag_the_parent_the_child_and_the_same_branch() -> None:
    # A tag certa de todas as mídias é Evento/Natal, menos a da última, que é Evento/Natal/Ceia.
    rows = [
        group([media([NATAL])], tag=NATAL),
        group([media([NATAL])], tag=CEIA),
        group([media([CEIA])], tag=NATAL),
        group([media([NATAL])], tag=PASCOA),
        group([media([NATAL])], tag=COMIDA),
        group([media([NATAL])]),
    ]

    report = compute_report(rows)

    # Exato: só a primeira. Tipo: a primeira, a filha (2) e a pai (3). Ramo: também a Páscoa (4),
    # que está sob o mesmo primeiro segmento; Comida e a resposta sem tag ficam de fora.
    assert (report.levels.exact.hits, report.levels.exact.total) == (1, 6)
    assert (report.levels.type.hits, report.levels.type.total) == (3, 6)
    assert (report.levels.branch.hits, report.levels.branch.total) == (4, 6)


def test_a_grandparent_is_not_the_same_type_but_is_the_same_branch() -> None:
    rows = [group([media([MARIA])], tag="Evento")]

    report = compute_report(rows)

    assert (report.levels.type.hits, report.levels.branch.hits) == (0, 1)


def test_a_media_with_two_tags_hits_a_level_through_any_of_them() -> None:
    rows = [group([media([COMIDA, NATAL])], tag=CEIA)]

    report = compute_report(rows)

    assert (report.levels.exact.hits, report.levels.type.hits) == (0, 1)


# --- o esforço na Revisão ---------------------------------------------------------------------


def test_the_one_click_groups_are_those_where_every_media_got_one_of_its_tags() -> None:
    rows = [
        group([media([NATAL]), media([NATAL, COMIDA])], tag=NATAL),
        group([media([NATAL]), media([COMIDA])], tag=NATAL),
        group([media([NATAL]), media([COMIDA], content_tag=COMIDA)], tag=NATAL),
        group([media([NATAL])], tag=PASCOA),
        group([media([NATAL])]),
    ]

    report = compute_report(rows)

    # Só o primeiro e o terceiro (a mídia que destoa já tem a tag de conteúdo dela) se aprovam
    # com um clique.
    assert (report.one_click.hits, report.one_click.total) == (2, 5)


# --- o evento inédito -------------------------------------------------------------------------


def test_the_unseen_groups_stay_out_of_the_levels_the_ceiling_and_the_one_click() -> None:
    known = group([media([NATAL])], tag=NATAL)
    unseen = group(
        [media([ANIVERSARIO]), media([ANIVERSARIO])],
        new_tag={"branch": "Evento", "name": "Festa"},
        hidden=ANIVERSARIO,
    )

    report = compute_report([known, unseen], branches=["Evento"])

    assert (report.levels.exact.hits, report.levels.exact.total) == (1, 1)
    assert (report.ceiling.hits, report.ceiling.total) == (1, 1)
    assert (report.one_click.hits, report.one_click.total) == (1, 1)
    assert [stat.tag for stat in report.tags] == [NATAL]
    # O grupo inédito segue nas respostas, nas chamadas e no tempo.
    assert report.groups.total == 2
    assert report.groups.new_tag == 1
    assert report.timing.answered_groups == 2


def test_an_unseen_group_hits_the_branch_and_the_type_by_the_new_tag() -> None:
    rows = [
        # Tag nova no ramo-pai da tag escondida: acerta o ramo e o tipo.
        group([media([MARIA])], new_tag={"branch": ANIVERSARIO, "name": "Maria"}, hidden=MARIA),
        # Tag nova num ramo irmão do mesmo primeiro segmento: acerta o ramo, não o tipo.
        group([media([MARIA])], new_tag={"branch": "Evento", "name": "Maria"}, hidden=MARIA),
        # Tag nova em outro ramo: erra os dois.
        group([media([MARIA])], new_tag={"branch": "Conteúdo", "name": "Maria"}, hidden=MARIA),
        # Tag da lista no lugar de uma nova: erra os dois.
        group([media([MARIA])], tag=ANIVERSARIO, hidden=MARIA),
        # Nenhuma destas.
        group([media([MARIA])], hidden=MARIA),
    ]

    report = compute_report(rows, branches=["Evento", ANIVERSARIO, "Conteúdo"])

    unseen = report.unseen
    assert (unseen.groups, unseen.media) == (5, 5)
    assert (unseen.new_tag, unseen.existing_tag, unseen.none_of_these) == (3, 1, 1)
    assert (unseen.branch.hits, unseen.branch.total) == (2, 5)
    assert (unseen.type.hits, unseen.type.total) == (1, 5)


def test_the_type_counts_only_the_groups_whose_hidden_tag_has_a_parent_among_the_branches() -> None:
    rows = [
        group([media([MARIA])], new_tag={"branch": ANIVERSARIO, "name": "Maria"}, hidden=MARIA),
        group([media([PASCOA])], new_tag={"branch": "Evento", "name": "Páscoa"}, hidden=PASCOA),
    ]

    # Sem o ramo `Evento/Aniversário` na lista, o pai de Maria não era escolha do modelo.
    report = compute_report(rows, branches=["Evento"])

    assert (report.unseen.type.hits, report.unseen.type.total) == (1, 1)


# --- a qualidade do nome novo -----------------------------------------------------------------


def test_the_name_quality_is_the_mean_similarity_of_the_measured_names() -> None:
    rows = [
        group(
            [media([MARIA])],
            new_tag={"branch": "Evento", "name": "A"},
            hidden=MARIA,
            similarity=0.5,
        ),
        group(
            [media([MARIA])],
            new_tag={"branch": "Evento", "name": "B"},
            hidden=MARIA,
            similarity=1.0,
        ),
    ]

    quality = compute_report(rows, embedding_model="embed-1").name_quality

    assert (quality.proposed, quality.measured) == (2, 2)
    assert quality.mean_similarity == 0.75
    assert quality.embedding_model == "embed-1"
    assert quality.reason is None


def test_without_an_embedding_model_the_name_is_not_measured_and_says_why() -> None:
    rows = [group([media([MARIA])], new_tag={"branch": "Evento", "name": "A"}, hidden=MARIA)]

    quality = compute_report(rows).name_quality

    assert (quality.proposed, quality.measured, quality.mean_similarity) == (1, 0, None)
    assert quality.reason == NO_EMBEDDING_MODEL_REASON


def test_a_server_that_gave_no_vector_for_a_name_is_reported_apart_from_a_missing_model() -> None:
    rows = [group([media([MARIA])], new_tag={"branch": "Evento", "name": "A"}, hidden=MARIA)]

    quality = compute_report(rows, embedding_model="embed-1").name_quality

    assert quality.reason == "O servidor não devolveu o embedding de 1 nome."


def test_a_run_with_no_unseen_group_has_nothing_to_measure_and_no_reason() -> None:
    quality = compute_report([group([media([NATAL])], tag=NATAL)]).name_quality

    assert (quality.proposed, quality.measured, quality.reason) == (0, 0, None)


# --- o cosseno entre os nomes -----------------------------------------------------------------


def test_the_cosine_is_1_for_the_same_direction_0_for_a_right_angle_and_negative_when_opposed() -> (
    None
):
    assert cosine([1.0, 1.0], [2.0, 2.0]) == pytest.approx(1.0)
    assert cosine([1.0, 0.0], [0.0, 3.0]) == 0.0
    assert cosine([1.0, 0.0], [-1.0, 0.0]) == pytest.approx(-1.0)
    assert cosine([1.0, 0.0], [1.0, 1.0]) == pytest.approx(0.7071, abs=1e-4)


def test_a_null_vector_or_vectors_of_different_sizes_have_no_cosine() -> None:
    assert cosine([0.0, 0.0], [1.0, 1.0]) is None
    assert cosine([1.0], [1.0, 1.0]) is None


def test_the_leaf_name_is_the_last_segment_of_the_tag_path() -> None:
    assert leaf_name(MARIA) == "Maria"
    assert leaf_name("Evento") == "Evento"


# --- o nível 0 em cada corte ------------------------------------------------------------------


def votes(leader: float, second: float) -> list[dict[str, object]]:
    return [
        {"tag": NATAL, "reasons": [], "share": leader},
        {"tag": PASCOA, "reasons": [], "share": second},
        {"tag": ANIVERSARIO, "reasons": ["perto desta data"]},
    ]


def level_zero_row(report, cutoff: float):
    return next(row for row in report.level_zero if row.cutoff == cutoff)


def test_the_level_zero_table_counts_coverage_and_precision_at_each_cutoff() -> None:
    rows = [
        # Líder 0,9: resolvido desde o corte 0,50 até 0,90; 2 das 3 mídias têm Natal.
        group([media([NATAL]), media([NATAL]), media([PASCOA])], candidates=votes(0.9, 0.1)),
        # Líder 0,7: resolvido até o corte 0,70; a mídia é de Páscoa, então erra.
        group([media([PASCOA])], candidates=votes(0.7, 0.1)),
        # Líder 0,6 contra 0,5: a margem de 0,2 não chega, nunca é resolvido.
        group([media([NATAL])], candidates=votes(0.6, 0.5)),
        # Sem voto das fotos parecidas (só o calendário): nunca é resolvido.
        group([media([NATAL])], candidates=[{"tag": NATAL, "reasons": ["perto"]}]),
    ]

    report = compute_report(rows)

    cutoffs = [row.cutoff for row in report.level_zero]
    assert cutoffs == [0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95]
    low = level_zero_row(report, 0.5)
    assert (low.coverage.hits, low.coverage.total) == (4, 6)
    assert (low.precision.hits, low.precision.total) == (2, 4)
    mid = level_zero_row(report, 0.8)
    assert (mid.coverage.hits, mid.coverage.total) == (3, 6)
    assert (mid.precision.hits, mid.precision.total) == (2, 3)
    top = level_zero_row(report, 0.95)
    assert (top.coverage.hits, top.coverage.total) == (0, 6)
    assert (top.precision.hits, top.precision.total) == (0, 0)


def test_the_level_zero_table_leaves_out_the_unseen_and_the_unfinished_groups() -> None:
    rows = [
        group([media([NATAL])], candidates=votes(0.9, 0.1)),
        group([media([NATAL])], candidates=votes(0.9, 0.1), hidden=NATAL),
        group([media([NATAL])], candidates=votes(0.9, 0.1), status="pending"),
        group([media([NATAL])], candidates=votes(0.9, 0.1), status="failed", reason="x"),
    ]

    report = compute_report(rows)

    row = level_zero_row(report, 0.5)
    assert (row.coverage.hits, row.coverage.total) == (1, 1)


def test_the_default_cutoff_of_the_table_is_the_one_the_classification_applies() -> None:
    sure = [group([media([NATAL])], candidates=votes(0.9, 0.1)) for _ in range(30)]
    wrong = [group([media([PASCOA])], candidates=votes(0.6, 0.1)) for _ in range(10)]

    report = compute_report([*sure, *wrong])

    assert [row.cutoff for row in report.level_zero if row.is_default] == [0.65]
    assert [row.cutoff for row in compute_report(sure[:5]).level_zero if row.is_default] == [0.8]


# --- a tag ideal ------------------------------------------------------------------------------


def test_the_ideal_tag_counts_exact_and_branch_hits_per_media() -> None:
    rows = [
        # A ideal é uma tag verdadeira das 2 mídias.
        group([media([NATAL]), media([NATAL])], tag=NATAL, ideal=NATAL),
        # A ideal erra a tag e acerta o ramo (`Evento`) da mídia.
        group([media([NATAL])], tag=NATAL, ideal=PASCOA),
        # Ramo diferente: erra os dois.
        group([media([NATAL])], tag=NATAL, ideal=COMIDA),
        # Sem ideal (grupo do nível 0 ou respondido antes): conta como erro e aparece à parte.
        group([media([NATAL])], tag=NATAL),
    ]

    ideal = compute_report(rows).ideal

    assert (ideal.exact.hits, ideal.exact.total) == (2, 5)
    assert (ideal.branch.hits, ideal.branch.total) == (3, 5)
    assert ideal.without_ideal == 1


def test_the_ideal_tag_name_is_measured_only_on_the_unseen_events() -> None:
    rows = [
        group(
            [media([MARIA])],
            tag=NATAL,
            hidden=MARIA,
            ideal=MARIA,
            ideal_similarity=1.0,
        ),
        group(
            [media([MARIA])],
            tag=NATAL,
            hidden=MARIA,
            ideal="Evento/Festa",
            ideal_similarity=0.5,
        ),
        # Sem ideal: fica fora da conta do nome.
        group([media([MARIA])], tag=NATAL, hidden=MARIA),
        # Evento conhecido: a similaridade não entra.
        group([media([NATAL])], tag=NATAL, ideal=NATAL, ideal_similarity=0.1),
    ]

    ideal = compute_report(rows, embedding_model="embed-1").ideal

    quality = ideal.unseen_name
    assert (quality.proposed, quality.measured) == (2, 2)
    assert quality.mean_similarity == 0.75
    assert (ideal.exact.hits, ideal.exact.total) == (1, 1)
