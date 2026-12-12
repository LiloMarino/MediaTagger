import base64
import json
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
import pytest
from PIL import Image

from backend import llm
from backend.classification.calendar import CalendarEntry
from backend.classification.group_call import (
    NO_THUMBNAIL_REASON,
    VIDEO_MOSAIC_COLUMNS,
    VIDEO_MOSAIC_FRAMES,
    CallOptions,
    GroupAnswer,
    GroupRequest,
    GroupResult,
    ModelSettings,
    TagChoices,
    ask_group,
    group_message,
    group_schema,
    validate_answer,
)
from backend.classification.mosaic import build_mosaic, grid_columns, split_evenly
from backend.llm import NONE_OF_THESE
from helpers import image_bytes

NATAL, PRAIA = "Evento/Natal", "Lugar/Praia"
CHOICES = TagChoices([NATAL, PRAIA], ["Evento", "Lugar"])
MODEL = ModelSettings("http://modelo.test/v1", "um-modelo", 90, 5)


def answer(group_tag: str, outliers=(), new_tag=("", ""), description="Um grupo.") -> str:
    return json.dumps(
        {
            "group_tag": group_tag,
            "new_tag": {"branch": new_tag[0], "name": new_tag[1]},
            "outliers": [{"number": n, "tag": t} for n, t in outliers],
            "description": description,
        },
        ensure_ascii=False,
    )


def completion(content: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def photos(folder: Path, count: int) -> list[Path | None]:
    paths: list[Path | None] = []
    for number in range(count):
        path = folder / f"{number}.jpg"
        path.write_bytes(image_bytes((80, 60)))
        paths.append(path)
    return paths


def request_for(sources, calendar=()) -> GroupRequest:
    return GroupRequest(sources, datetime(2024, 6, 1, 10), datetime(2024, 6, 1, 12), calendar)


# --- o mosaico ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("count", "size", "expected"),
    [
        (1, 9, [1]),
        (9, 9, [9]),
        (10, 9, [5, 5]),
        (19, 9, [7, 6, 6]),
        (5, 4, [3, 2]),
        (8, 4, [4, 4]),
    ],
)
def test_the_group_splits_into_the_fewest_even_mosaics_and_each_media_is_in_exactly_one(
    count: int, size: int, expected: list[int]
) -> None:
    chunks = split_evenly(count, size)

    assert [len(chunk) for chunk in chunks] == expected
    assert [position for chunk in chunks for position in chunk] == list(range(count))


def test_the_grid_is_two_by_two_or_three_by_three() -> None:
    assert (grid_columns(4), grid_columns(9)) == (2, 3)


def test_the_mosaic_has_a_cell_per_media_and_a_gray_cell_for_the_one_that_does_not_open(
    tmp_path: Path,
) -> None:
    sources = [*photos(tmp_path, 3), tmp_path / "sumiu.jpg", None]

    mosaic = build_mosaic(sources, 40, 3)

    assert mosaic is not None
    assert Image.open(BytesIO(mosaic)).size == (120, 80)


def test_a_mosaic_with_no_image_that_opens_is_none(tmp_path: Path) -> None:
    assert build_mosaic([None, tmp_path / "sumiu.jpg"], 40, 3) is None


# --- o pedido e a resposta ------------------------------------------------------------------


def test_the_schema_offers_the_tags_none_of_these_and_new_and_the_cell_numbers() -> None:
    schema: Any = group_schema(CHOICES, 3)
    properties = schema["properties"]

    assert properties["group_tag"]["enum"] == [NATAL, PRAIA, NONE_OF_THESE, "novo"]
    assert properties["new_tag"]["properties"]["branch"]["enum"] == ["Evento", "Lugar", ""]
    outlier = properties["outliers"]["items"]["properties"]
    assert outlier["number"]["enum"] == [1, 2, 3]
    assert outlier["tag"]["enum"] == [NATAL, PRAIA]
    single: Any = group_schema(TagChoices([NATAL], []), 1)
    assert "novo" not in single["properties"]["group_tag"]["enum"]


def test_the_message_has_the_interval_the_calendar_and_the_tags() -> None:
    calendar = [CalendarEntry(tag=NATAL, media=3, years=[2022, 2023])]

    text = group_message(
        CHOICES,
        cells=4,
        starts_at=datetime(2024, 6, 1, 10),
        ends_at=datetime(2024, 6, 1, 12, 30),
        calendar=calendar,
    )

    assert "mosaico de 4 mídias" in text
    assert "01/06/2024, das 10:00 às 12:30" in text
    assert "Evento/Natal: 3 mídias, em 2022, 2023" in text
    assert text.endswith("Ramos para a tag nova:\nEvento\nLugar")


def test_a_valid_answer_carries_the_tag_the_new_tag_and_the_outliers() -> None:
    result = validate_answer(answer(PRAIA, [(2, NATAL), (2, PRAIA)]), CHOICES, 3)

    assert not isinstance(result, llm.Failure)
    assert (result.group_tag, result.description) == (PRAIA, "Um grupo.")
    # O número repetido vale pelo primeiro.
    assert [(o.number, o.tag) for o in result.outliers] == [(2, NATAL)]

    new = validate_answer(answer("novo", new_tag=("Evento", " Aniversário ")), CHOICES, 1)
    assert not isinstance(new, llm.Failure)
    assert new.new_tag is not None
    assert (new.new_tag.branch, new.new_tag.name) == ("Evento", "Aniversário")


@pytest.mark.parametrize(
    "text",
    [
        "não é json",
        json.dumps([1]),
        answer("Tag/Que/Não/Existe"),
        answer(NATAL, [(4, PRAIA)]),
        answer(NATAL, [(1, "Tag/Que/Não/Existe")]),
        answer("novo", new_tag=("Sumiu", "X")),
        answer("novo", new_tag=("Evento", "a/b")),
        answer("novo", new_tag=("Evento", "")),
    ],
)
def test_an_answer_outside_the_schema_is_a_failure_with_the_raw_text(text: str) -> None:
    result = validate_answer(text, CHOICES, 3)

    assert isinstance(result, llm.Failure)
    assert result.raw_text == text


# --- as chamadas do grupo -------------------------------------------------------------------


def ask(sources, handler, **options) -> GroupResult:
    return ask_group(
        request_for(sources),
        CHOICES,
        MODEL,
        CallOptions(**options),
        transport=httpx.MockTransport(handler),
    )


def answered(result: GroupResult) -> GroupAnswer:
    assert result.answer is not None
    return result.answer


def failed(result: GroupResult) -> llm.Failure:
    assert result.failure is not None
    return result.failure


def test_a_group_larger_than_the_mosaic_is_asked_in_even_mosaics_each_media_once(
    tmp_path: Path,
) -> None:
    sizes: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        text = json.loads(request.content)["messages"][0]["content"][0]["text"]
        sizes.append(text.split("mosaico de ")[1].split(" ")[0])
        return completion(answer(NATAL))

    result = ask(photos(tmp_path, 10), handler, mosaic_size=9)

    assert sizes == ["5", "5"]
    assert result.calls == 2
    assert answered(result).tag == NATAL


def test_the_outlier_position_is_in_the_group_not_in_the_mosaic(tmp_path: Path) -> None:
    answers = iter([answer(NATAL), answer(NATAL, [(2, PRAIA), (3, NATAL)])])

    result = ask(photos(tmp_path, 10), lambda request: completion(next(answers)), mosaic_size=9)

    # Segundo mosaico começa na posição 5: o número 2 dele é a posição 6 do grupo; a mídia cuja
    # tag é a do grupo não destoa.
    assert answered(result).content_tags == {6: PRAIA}


def test_the_most_voted_tag_wins_and_a_tie_goes_to_the_first_call(tmp_path: Path) -> None:
    sources = photos(tmp_path, 12)

    majority = iter([answer(PRAIA), answer(NATAL), answer(NATAL)])
    result = ask(sources, lambda request: completion(next(majority)), mosaic_size=4)
    assert result.calls == 3
    assert answered(result).tag == NATAL

    tie = iter([answer(PRAIA), answer(NATAL)])
    result = ask(photos(tmp_path, 10), lambda request: completion(next(tie)), mosaic_size=9)
    assert answered(result).tag == PRAIA


def test_the_group_with_a_new_tag_or_none_of_these_has_no_tag_of_the_list(tmp_path: Path) -> None:
    sources = photos(tmp_path, 2)

    new = ask(sources, lambda r: completion(answer("novo", new_tag=("Evento", "Festa"))))
    assert answered(new).tag is None
    new_tag = answered(new).new_tag
    assert new_tag is not None
    assert new_tag.name == "Festa"

    none = ask(sources, lambda r: completion(answer(NONE_OF_THESE)))
    assert (answered(none).tag, answered(none).new_tag) == (None, None)


def test_a_failing_call_fails_the_group_and_stops_the_next_calls(tmp_path: Path) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append("x")
        return httpx.Response(500, text="falha")

    result = ask(photos(tmp_path, 10), handler)

    assert result.answer is None
    assert failed(result).error_kind == "http"
    assert (result.calls, len(calls)) == (1, 1)


def test_a_group_with_no_image_that_opens_is_a_failure_without_calling_the_model(
    tmp_path: Path,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("o modelo não deveria ser chamado")

    result = ask([tmp_path / "sumiu.jpg"], handler)

    assert failed(result).reason == NO_THUMBNAIL_REASON
    assert result.calls == 0


def test_the_calendar_goes_in_the_request_only_when_the_option_is_on(tmp_path: Path) -> None:
    texts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        texts.append(json.loads(request.content)["messages"][0]["content"][0]["text"])
        return completion(answer(NATAL))

    request = request_for(photos(tmp_path, 1), [CalendarEntry(tag=NATAL, media=2, years=[2023])])
    for use_calendar in (True, False):
        ask_group(
            request,
            CHOICES,
            MODEL,
            CallOptions(use_calendar=use_calendar),
            transport=httpx.MockTransport(handler),
        )

    assert "em 2023" in texts[0]
    assert "em 2023" not in texts[1]


# --- o vídeo sozinho no grupo ---------------------------------------------------------------


def frames(count: int) -> list[bytes | None]:
    return [image_bytes((60, 40)) for _ in range(count)]


def test_a_single_video_goes_in_one_three_by_two_mosaic_and_the_message_says_it_is_one_video() -> (
    None
):
    sent: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return completion(answer(NATAL))

    request = GroupRequest(
        frames(VIDEO_MOSAIC_FRAMES),
        datetime(2024, 6, 1, 10),
        datetime(2024, 6, 1, 10),
        (),
        single_video=True,
    )
    result = ask_group(
        request, CHOICES, MODEL, CallOptions(), transport=httpx.MockTransport(handler)
    )

    assert result.calls == 1 and len(sent) == 1
    content = sent[0]["messages"][0]["content"]
    assert "6 quadros de UM vídeo" in content[0]["text"]
    assert "não mídias diferentes" in content[0]["text"]
    assert "Foi gravado em 01/06/2024 às 10:00" in content[0]["text"]
    url = content[1]["image_url"]["url"]
    mosaic = Image.open(BytesIO(base64.b64decode(url.split(",", 1)[1])))
    # 3 colunas por 2 linhas de células de 30 px (90 px de lado do modelo, em 3 colunas).
    assert mosaic.size == (90, 60)
    assert VIDEO_MOSAIC_COLUMNS == 3
    schema = sent[0]["response_format"]["json_schema"]["schema"]
    assert schema["properties"]["outliers"]["maxItems"] == 0
    assert answered(result).tag == NATAL


def test_a_single_video_has_no_content_tags_even_if_the_model_lists_outliers() -> None:
    result = ask_group(
        GroupRequest(frames(6), None, None, (), single_video=True),
        CHOICES,
        MODEL,
        CallOptions(),
        transport=httpx.MockTransport(lambda r: completion(answer(NATAL, [(2, PRAIA)]))),
    )

    assert answered(result).content_tags == {}


def test_the_video_message_is_the_normal_one_for_a_group_of_media() -> None:
    text = group_message(CHOICES, cells=3, starts_at=None, ends_at=None, calendar=[])

    assert "mosaico de 3 mídias do mesmo grupo" in text
    assert "UM vídeo" not in text


def test_the_mosaic_size_must_be_one_four_or_nine() -> None:
    with pytest.raises(ValueError, match="1, 4, 9"):
        CallOptions(mosaic_size=6)


def test_with_one_media_per_call_each_media_gets_its_own_answer(tmp_path: Path) -> None:
    answers = iter([answer(NATAL), answer(PRAIA), answer(NATAL), answer(NONE_OF_THESE)])

    result = ask(photos(tmp_path, 4), lambda request: completion(next(answers)), mosaic_size=1)

    # O grupo fica com a tag mais votada; a mídia cuja resposta difere leva a dela, e a que não
    # teve tag da lista fica com a do grupo.
    assert result.calls == 4
    assert answered(result).tag == NATAL
    assert answered(result).content_tags == {1: PRAIA}
