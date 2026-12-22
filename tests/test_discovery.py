import json
from datetime import datetime
from pathlib import Path

import httpx
import numpy as np
from fastapi.testclient import TestClient

from backend.classification.models import ClassificationGroup
from backend.config import AppConfig, ModelConfig, save_config
from backend.evaluation.discovery import (
    CUTOFFS,
    Comparison,
    ManualRow,
    best_cutoff,
    compare,
    measure_cutoffs,
    normalized,
    read_filled_csv,
    text_of,
)
from backend.state import StateDatabase
from helpers import ORIGIN, fake_model_server

OVERVIEW = "/api/evaluation/discovery"
EXPORT = "/api/evaluation/discovery/export"
RUNS = "/api/evaluation/discovery/runs"
NOW = datetime(2026, 12, 22, 19, 30)
BOM = b"\xef\xbb\xbf"


def database_of(client: TestClient) -> StateDatabase:
    return client.app.state.database  # type: ignore[attr-defined]


def wait_for_job(client: TestClient) -> None:
    client.app.state.jobs.wait(10)  # type: ignore[attr-defined]


def add_group(
    database: StateDatabase,
    outcome: str | None,
    *,
    description: str | None = None,
    ideal_tag: str | None = None,
) -> int:
    with database.session() as session:
        group = ClassificationGroup(
            signature=f"assinatura-{outcome}-{description}-{ideal_tag}",
            media_count=1,
            outcome=outcome,
            description=description,
            ideal_tag=ideal_tag,
        )
        session.add(group)
        session.commit()
        return group.id


def write_csv(path: Path, lines: list[str], *, encoding: str = "utf-8-sig") -> Path:
    path.write_text("\r\n".join(lines) + "\r\n", encoding=encoding)
    return path


# Exportar.


def test_export_writes_only_the_untagged_groups_with_a_text_in_a_csv_for_excel(
    make_client, tmp_path: Path
) -> None:
    client = make_client(clock=lambda: NOW)
    database = database_of(client)
    add_group(database, "tag", description="Uma ceia", ideal_tag="Evento/Natal")
    beach = add_group(database, "none_of_these", description="Gente na praia.", ideal_tag=None)
    coast = add_group(database, "new", description=None, ideal_tag="Lugar/Litoral")
    add_group(database, "none_of_these", description="  ", ideal_tag=None)
    add_group(database, "failure", description="Falhou", ideal_tag="Evento/Natal")
    add_group(database, None)

    assert client.get(OVERVIEW).json()["exportable"] == 2
    response = client.post(EXPORT, json={"folder": str(tmp_path)}, headers=ORIGIN)

    assert response.status_code == 200
    body = response.json()
    path = Path(body["path"])
    assert body["groups"] == 2
    assert path == tmp_path / "descoberta-2026-12-22-1930.csv"
    raw = path.read_bytes()
    assert raw.startswith(BOM)
    assert raw[len(BOM) :].decode("utf-8").splitlines() == [
        "group_id;description;ideal_tag;manual_group",
        f"{beach};Gente na praia.;;",
        f"{coast};;Lugar/Litoral;",
    ]


def test_export_never_overwrites_an_existing_file(make_client, tmp_path: Path) -> None:
    client = make_client(clock=lambda: NOW)
    add_group(database_of(client), "none_of_these", description="Praia")
    existing = tmp_path / "descoberta-2026-12-22-1930.csv"
    existing.write_text("de quem usa", encoding="utf-8")

    first = client.post(EXPORT, json={"folder": str(tmp_path)}, headers=ORIGIN).json()
    second = client.post(EXPORT, json={"folder": str(tmp_path)}, headers=ORIGIN).json()

    assert existing.read_text(encoding="utf-8") == "de quem usa"
    assert Path(first["path"]).name == "descoberta-2026-12-22-1930-2.csv"
    assert Path(second["path"]).name == "descoberta-2026-12-22-1930-3.csv"


def test_export_says_when_there_are_no_groups(make_client, tmp_path: Path) -> None:
    client = make_client()
    add_group(database_of(client), "tag", description="Uma ceia", ideal_tag="Evento/Natal")

    response = client.post(EXPORT, json={"folder": str(tmp_path)}, headers=ORIGIN)

    assert response.status_code == 400
    assert "Ainda não há grupos sem tag" in response.json()["detail"]
    assert list(tmp_path.glob("*.csv")) == []


def test_export_refuses_a_folder_that_does_not_exist(make_client, tmp_path: Path) -> None:
    client = make_client()
    add_group(database_of(client), "none_of_these", description="Praia")

    response = client.post(EXPORT, json={"folder": str(tmp_path / "nada")}, headers=ORIGIN)

    assert response.status_code == 400
    assert "não existe" in response.json()["detail"]


# Ler o CSV preenchido.


def test_the_filled_csv_leaves_out_the_rows_without_a_manual_group(tmp_path: Path) -> None:
    path = write_csv(
        tmp_path / "preenchido.csv",
        [
            "group_id;description;ideal_tag;manual_group",
            "1;Gente na praia.;Lugar/Praia; Praia ",
            "2;Um bolo;Evento/Aniversário;",
            "3;;Lugar/Litoral;praia",
        ],
    )

    rows = read_filled_csv(path)

    assert rows == [
        ManualRow("1", "Gente na praia.", "Lugar/Praia", "Praia"),
        ManualRow("3", "", "Lugar/Litoral", "praia"),
    ]


def test_the_filled_csv_also_reads_what_excel_saves_with_commas_in_windows_1252(
    tmp_path: Path,
) -> None:
    path = write_csv(
        tmp_path / "excel.csv",
        ["group_id,description,ideal_tag,manual_group", "7,Um balão,Evento/Aniversário,Festa"],
        encoding="cp1252",
    )

    assert read_filled_csv(path) == [ManualRow("7", "Um balão", "Evento/Aniversário", "Festa")]


def test_the_texts_of_a_row() -> None:
    row = ManualRow("1", "Gente na praia.", "Lugar/Praia", "Praia")

    assert text_of(row, "description") == "Gente na praia."
    assert text_of(row, "ideal_tag") == "Lugar/Praia"
    assert text_of(row, "both") == "Gente na praia. Lugar/Praia"
    assert text_of(ManualRow("2", "", "Lugar/Praia", "x"), "both") == "Lugar/Praia"
    assert text_of(ManualRow("3", "", "Lugar/Praia", "x"), "description") == ""


# Métricas.


def test_compare_counts_the_identical_groups_and_the_pairs() -> None:
    # À mão: a = {0, 1}, b = {2, 3}, c = {4}. O agrupamento: {0, 1, 2}, {3}, {4}.
    comparison = compare(["a", "a", "b", "b", "c"], [[0, 1, 2], [3], [4]])

    # O c saiu igual, mas grupo de uma linha não conta; dos 3 pares formados ({0,1}, {0,2},
    # {1,2}) só {0,1} está à mão, e dos 2 pares à mão ({0,1}, {2,3}) só {0,1} foi formado.
    assert comparison == Comparison(
        groups=3, exact=0, predicted_pairs=3, manual_pairs=2, pair_hits=1
    )


def test_the_cutoffs_go_from_5_to_60_hundredths() -> None:
    assert CUTOFFS == (0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6)


def test_measure_groups_the_close_texts_from_the_cutoff_that_reaches_them() -> None:
    # Os dois primeiros a 0,02 de distância um do outro; o terceiro, ortogonal.
    second = [0.98, float(np.sqrt(1 - 0.98**2)), 0.0]
    vectors = normalized([[1.0, 0.0, 0.0], second, [0.0, 0.0, 1.0]])

    results = dict(measure_cutoffs(vectors, ["praia", "praia", "festa"], (0.01, 0.05)))

    assert results[0.01] == Comparison(
        groups=3, exact=0, predicted_pairs=0, manual_pairs=1, pair_hits=0
    )
    assert results[0.05] == Comparison(
        groups=2, exact=1, predicted_pairs=1, manual_pairs=1, pair_hits=1
    )


def test_the_best_cutoff_reproduces_more_groups_and_breaks_ties_by_pair_precision() -> None:
    def result(exact: int, predicted: int, hits: int) -> Comparison:
        return Comparison(
            groups=3, exact=exact, predicted_pairs=predicted, manual_pairs=4, pair_hits=hits
        )

    results = [
        (0.1, result(2, 0, 0)),
        (0.2, result(3, 6, 3)),
        (0.3, result(3, 4, 3)),
        (0.4, result(1, 4, 4)),
    ]

    assert best_cutoff(results) == 0.3
    # Tudo igual: fica o menor corte.
    assert best_cutoff([(0.2, result(3, 4, 3)), (0.1, result(3, 4, 3))]) == 0.1
    assert best_cutoff([]) is None


# Medir.

VECTORS = {
    "Gente na praia.": [1.0, 0.0],
    "Areia e mar.": [0.99, 0.1],
    "Um bolo com velas.": [0.0, 1.0],
}


def embeddings_answer(failing: str, calls: list[str]):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append(body["model"])
        if body["model"] == failing:
            return httpx.Response(404, json={"error": "model not found"})
        data = [{"embedding": VECTORS.get(text, [0.5, 0.5])} for text in body["input"]]
        return httpx.Response(200, json={"data": data})

    return handler


def test_measure_runs_every_model_and_text_and_a_failing_model_does_not_stop_the_others(
    make_client, tmp_path: Path
) -> None:
    calls: list[str] = []
    client = make_client(fake_model_server(embeddings=embeddings_answer("ausente", calls)))
    path = write_csv(
        tmp_path / "preenchido.csv",
        [
            "group_id;description;ideal_tag;manual_group",
            "1;Gente na praia.;;Praia",
            "2;Areia e mar.;;praia",
            "3;Um bolo com velas.;;Festa",
            "4;Sem grupo;;",
        ],
    )

    response = client.post(
        RUNS,
        json={"csv_path": str(path), "models": ["ausente", " bom ", "bom", ""]},
        headers=ORIGIN,
    )
    assert response.status_code == 200
    run_id = response.json()["id"]
    wait_for_job(client)

    report = client.get(f"{RUNS}/{run_id}").json()
    assert report["run"]["models"] == ["ausente", "bom"]
    assert (report["run"]["rows"], report["run"]["manual_groups"]) == (3, 2)
    assert (report["run"]["status"], report["run"]["done"], report["run"]["total"]) == (
        "done",
        6,
        6,
    )
    combinations = {(item["model"], item["text"]): item for item in report["combinations"]}
    for text in ("description", "ideal_tag", "both"):
        failed = combinations[("ausente", text)]
        assert "404" in failed["error"] and "ausente" in failed["error"]
        assert failed["cutoffs"] == []
    # O modelo que falhou é pedido uma vez só.
    assert calls.count("ausente") == 1

    description = combinations[("bom", "description")]
    assert description["error"] is None and (description["rows"], description["manual_groups"]) == (
        3,
        1,
    )
    assert [row["cutoff"] for row in description["cutoffs"]] == list(CUTOFFS)
    best = next(row for row in description["cutoffs"] if row["cutoff"] == 0.05)
    assert description["best_cutoff"] == 0.05
    assert best["exact"] == 1 and best["pair_precision"] == {"hits": 1, "total": 1}
    assert best["pair_recall"] == {"hits": 1, "total": 1}
    # Nenhuma linha tem tag ideal: não há o que agrupar.
    assert combinations[("bom", "ideal_tag")]["error"].startswith("Menos de duas linhas")

    runs = client.get(RUNS).json()
    assert [run["id"] for run in runs] == [run_id]


def test_measure_refuses_a_csv_that_does_not_exist(make_client, tmp_path: Path) -> None:
    client = make_client()

    response = client.post(
        RUNS, json={"csv_path": str(tmp_path / "nada.csv"), "models": ["bom"]}, headers=ORIGIN
    )

    assert response.status_code == 400
    assert "não existe" in response.json()["detail"]


def test_measure_refuses_a_csv_without_any_manual_group(make_client, tmp_path: Path) -> None:
    client = make_client()
    path = write_csv(
        tmp_path / "vazio.csv", ["group_id;description;ideal_tag;manual_group", "1;Praia;;"]
    )

    response = client.post(RUNS, json={"csv_path": str(path), "models": ["bom"]}, headers=ORIGIN)

    assert response.status_code == 400
    assert "Nenhuma linha" in response.json()["detail"]


def test_the_configured_embedding_model_is_the_default(make_client, tmp_path: Path) -> None:
    save_config(AppConfig(model=ModelConfig(embedding_name="nomic-embed-text-v1.5")))
    calls: list[str] = []
    client = make_client(fake_model_server(embeddings=embeddings_answer("ausente", calls)))
    path = write_csv(
        tmp_path / "preenchido.csv",
        ["group_id;description;ideal_tag;manual_group", "1;Gente na praia.;;Praia"],
    )

    assert client.get(OVERVIEW).json()["default_models"] == ["nomic-embed-text-v1.5"]
    response = client.post(RUNS, json={"csv_path": str(path), "models": []}, headers=ORIGIN)

    assert response.json()["models"] == ["nomic-embed-text-v1.5"]
    wait_for_job(client)
