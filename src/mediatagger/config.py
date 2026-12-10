"""Configuração (`config.toml`, em %APPDATA%) e pasta de estado (%LOCALAPPDATA%)."""

import os
import tomllib
from pathlib import Path

import tomli_w
from pydantic import BaseModel, ConfigDict, Field, ValidationError

APP_DIR_NAME = "mediatagger"
DEFAULT_MODEL_URL = "http://localhost:1234/v1"


class ConfigError(Exception):
    """O `config.toml` existe, mas não dá para ler."""


class ConfigModel(BaseModel):
    """Os campos com valor padrão saem como obrigatórios no OpenAPI: a API sempre os devolve."""

    model_config = ConfigDict(
        json_schema_mode_override="serialization", json_schema_serialization_defaults_required=True
    )


class DigikamConfig(ConfigModel):
    database: str = ""


class PathsConfig(ConfigModel):
    inbox: str = ""
    library: str = ""


class ModelConfig(ConfigModel):
    base_url: str = DEFAULT_MODEL_URL
    name: str = ""


class AppConfig(ConfigModel):
    digikam: DigikamConfig = Field(default_factory=DigikamConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)
    model: ModelConfig = Field(default_factory=ModelConfig)


def _env_dir(variable: str) -> Path:
    value = os.environ.get(variable)
    if not value:
        raise RuntimeError(f"A variável de ambiente {variable} não está definida.")
    return Path(value)


# Os caminhos saem do ambiente a cada chamada: quem troca APPDATA/LOCALAPPDATA é seguido.
def config_dir() -> Path:
    return _env_dir("APPDATA") / APP_DIR_NAME


def config_path() -> Path:
    return config_dir() / "config.toml"


def local_appdata_dir() -> Path:
    return _env_dir("LOCALAPPDATA")


def state_dir() -> Path:
    path = local_appdata_dir() / APP_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_exists() -> bool:
    return config_path().is_file()


def load_config() -> AppConfig:
    path = config_path()
    if not path.is_file():
        return AppConfig()
    try:
        with path.open("rb") as file:
            return AppConfig.model_validate(tomllib.load(file))
    except (tomllib.TOMLDecodeError, ValidationError) as error:
        raise ConfigError(f"O config.toml é inválido: {error}") from error


def save_config(config: AppConfig) -> None:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as file:
        tomli_w.dump(config.model_dump(), file)
