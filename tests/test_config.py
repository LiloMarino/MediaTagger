import tomllib

import pytest

from backend import config
from backend.config import (
    AppConfig,
    ClassificationConfig,
    ConfigError,
    DigikamConfig,
    DuplicatesConfig,
    EventsConfig,
    ModelConfig,
    PathsConfig,
)


def test_default_when_there_is_no_config_toml() -> None:
    assert not config.config_exists()
    loaded = config.load_config()
    assert loaded == AppConfig()
    assert loaded.model.base_url == "http://localhost:1234/v1"


def test_save_and_read_back(app_dirs) -> None:
    saved = AppConfig(
        digikam=DigikamConfig(database="C:/Fotos/Banco/digikam4.db"),
        paths=PathsConfig(inbox="C:/Fotos/Entrada", library="C:/Fotos/Biblioteca"),
        model=ModelConfig(base_url="http://localhost:11434/v1", name="um-modelo"),
    )
    config.save_config(saved)

    assert config.config_exists()
    assert config.load_config() == saved
    path = app_dirs / "appdata" / "mediatagger" / "config.toml"
    assert tomllib.loads(path.read_text(encoding="utf-8"))["model"]["name"] == "um-modelo"


def test_invalid_config_toml_raises_config_error(app_dirs) -> None:
    path = config.config_path()
    path.parent.mkdir(parents=True)
    path.write_text("isto não é toml [", encoding="utf-8")
    with pytest.raises(ConfigError):
        config.load_config()


def test_paths_follow_the_environment_at_call_time(
    app_dirs, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert config.config_dir() == app_dirs / "appdata" / "mediatagger"
    monkeypatch.setenv("APPDATA", str(app_dirs / "outro"))
    assert config.config_dir() == app_dirs / "outro" / "mediatagger"


def test_state_dir_is_created_under_localappdata(app_dirs) -> None:
    folder = config.state_dir()
    assert folder == app_dirs / "localappdata" / "mediatagger"
    assert folder.is_dir()


def test_a_config_toml_without_the_new_model_fields_gets_the_defaults() -> None:
    path = config.config_path()
    path.parent.mkdir(parents=True)
    path.write_text('[model]\nname = "um-modelo"\n', encoding="utf-8")

    model = config.load_config().model

    assert model.name == "um-modelo"
    assert model.max_side == 1024
    assert model.timeout_seconds == 300
    assert model.prompt == config.DEFAULT_PROMPT


def test_the_model_name_is_empty_by_default_which_means_the_loaded_one() -> None:
    assert config.load_config().model.name == ""


@pytest.mark.parametrize(
    ("saved", "expected"),
    [("max_side = 768", 1024), ("max_side = 900", 900), ("max_side = 1024", 1024), ("", 1024)],
)
def test_the_old_default_max_side_becomes_the_new_one_and_other_values_stay(
    saved: str, expected: int
) -> None:
    path = config.config_path()
    path.parent.mkdir(parents=True)
    path.write_text(f"[model]\n{saved}\n", encoding="utf-8")

    assert config.load_config().model.max_side == expected


def test_the_default_prompt_asks_for_none_of_these() -> None:
    assert "nenhuma destas" in config.DEFAULT_PROMPT
    assert "1 a 3 tags" in config.DEFAULT_PROMPT


def test_a_config_toml_without_the_duplicates_section_gets_the_default_phash_limit() -> None:
    path = config.config_path()
    path.parent.mkdir(parents=True)
    path.write_text('[model]\nname = "um-modelo"\n', encoding="utf-8")

    assert config.load_config().duplicates.phash_limit == config.DEFAULT_PHASH_LIMIT


@pytest.mark.parametrize("limit", [0, 64])
def test_the_phash_limit_accepts_the_ends_of_the_range(limit: int) -> None:
    assert DuplicatesConfig(phash_limit=limit).phash_limit == limit


@pytest.mark.parametrize("limit", [-1, 65])
def test_the_phash_limit_outside_0_to_64_is_invalid(limit: int) -> None:
    with pytest.raises(ValueError, match="phash_limit"):
        DuplicatesConfig(phash_limit=limit)


def test_the_classification_limits_default_to_empty_and_survive_a_round_trip() -> None:
    assert config.load_config().classification == ClassificationConfig()

    saved = AppConfig(classification=ClassificationConfig(max_items=30, stop_at="06:00"))
    config.save_config(saved)
    assert config.load_config().classification == saved.classification

    config.save_config(AppConfig())
    assert config.load_config().classification == ClassificationConfig()


@pytest.mark.parametrize("stop_at", ["6:00", "24:00", "06:60", "amanhã", ""])
def test_the_stop_time_must_be_hh_mm(stop_at: str) -> None:
    with pytest.raises(ValueError, match="stop_at"):
        ClassificationConfig(stop_at=stop_at)


def test_the_max_items_limit_must_be_at_least_one() -> None:
    with pytest.raises(ValueError, match="max_items"):
        ClassificationConfig(max_items=0)


def test_the_events_section_defaults_to_no_branch_and_survives_a_round_trip() -> None:
    assert config.load_config().events == EventsConfig(branch=None, gap_hours=3, min_photos=5)

    saved = AppConfig(events=EventsConfig(branch="Evento", gap_hours=1.5, min_photos=8))
    config.save_config(saved)

    assert config.load_config().events == saved.events


@pytest.mark.parametrize(("gap_hours", "min_photos"), [(0, 5), (-1, 5), (3, 1), (3, 0)])
def test_the_events_gap_must_be_positive_and_the_minimum_at_least_two(
    gap_hours: float, min_photos: int
) -> None:
    with pytest.raises(ValueError, match=r"gap_hours|min_photos"):
        EventsConfig(gap_hours=gap_hours, min_photos=min_photos)


def test_an_old_config_toml_with_the_removed_folder_keys_loads_and_drops_them_on_save() -> None:
    path = config.config_path()
    path.parent.mkdir(parents=True)
    path.write_text(
        '[paths]\ninbox = "C:/Entrada"\nduplicates = "C:/Duplicatas"\nrejected = "C:/Rejeitadas"\n',
        encoding="utf-8",
    )

    loaded = config.load_config()

    assert loaded.paths.inbox == "C:/Entrada"
    assert not hasattr(loaded.paths, "duplicates")
    config.save_config(loaded)
    saved = path.read_text(encoding="utf-8")
    assert "Duplicatas" not in saved and "Rejeitadas" not in saved
