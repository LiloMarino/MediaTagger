import tomllib

import pytest

from mediatagger import config
from mediatagger.config import AppConfig, ConfigError, DigikamConfig, ModelConfig, PathsConfig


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
