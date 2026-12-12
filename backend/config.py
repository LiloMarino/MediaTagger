"""Configuração (`config.toml`, em %APPDATA%) e pasta de estado (%LOCALAPPDATA%)."""

import os
import tomllib
from pathlib import Path
from typing import Any, cast

import tomli_w
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .llm import NONE_OF_THESE

APP_DIR_NAME = "mediatagger"
DEFAULT_MODEL_URL = "http://localhost:1234/v1"
DEFAULT_MAX_SIDE = 1024
# O valor 768, o padrão antigo, vale como o padrão de agora ao carregar.
LEGACY_MAX_SIDE = 768
# Um modelo grande rodando de madrugada pode levar minutos por foto.
DEFAULT_TIMEOUT_SECONDS = 300
# Quantos dos 64 bits do pHash podem diferir para duas fotos contarem como a mesma imagem.
DEFAULT_PHASH_LIMIT = 4
# O limite de nitidez da Limpeza: a variância do laplaciano da miniatura em tons de cinza abaixo
# dele marca a foto como tremida. Calibrado em pares sintéticos (cena com textura e bordas, a
# mesma cena com `GaussianBlur`, miniatura de 320 px): a foto nítida deu de 310 a 556; o desfoque
# de 1,5 px deu de 177 a 304, o de 3 px de 70 a 111, o de 6 px de 25 a 35 e o de 10 px de 10 a 17.
# O 50 fica acima do desfoque forte (6 px ou mais) e abaixo do moderado (3 px), então só a foto
# claramente borrada é marcada.
DEFAULT_BLUR_LIMIT = 50.0
DEFAULT_EVENT_GAP_HOURS = 3
DEFAULT_EVENT_MIN_PHOTOS = 5
DEFAULT_PROMPT = (
    "Você rotula as fotos de um acervo pessoal. "
    "Escolha de 1 a 3 tags da lista abaixo que descrevem o que a foto mostra. "
    f'Se nenhuma tag da lista serve, responda só "{NONE_OF_THESE}". '
    'No campo "descricao", escreva uma frase curta, em português, que descreve a foto.'
)
# O horário de parada do lote, em hora local: "HH:MM".
STOP_AT_PATTERN = r"^([01]\d|2[0-3]):[0-5]\d$"


class ConfigError(Exception):
    """O `config.toml` existe, mas não dá para ler."""


class ConfigModel(BaseModel):
    """Os campos com valor padrão saem como obrigatórios no OpenAPI: a API sempre os devolve. Chave
    desconhecida no `config.toml` é ignorada ao ler e some no próximo salvamento."""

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
    # Vazio é "o modelo que o servidor tem carregado"; um nome preenchido fixa esse modelo.
    name: str = ""
    # Lado maior da imagem que o modelo recebe, em pixels.
    max_side: int = Field(default=DEFAULT_MAX_SIDE, ge=64, le=4096)
    # A lista de tags vai na mensagem, montada pelo app; o prompt é só a instrução.
    prompt: str = DEFAULT_PROMPT
    timeout_seconds: int = Field(default=DEFAULT_TIMEOUT_SECONDS, ge=1)

    @field_validator("max_side")
    @classmethod
    def _replace_legacy_max_side(cls, value: int) -> int:
        return DEFAULT_MAX_SIDE if value == LEGACY_MAX_SIDE else value


class DuplicatesConfig(ConfigModel):
    phash_limit: int = Field(default=DEFAULT_PHASH_LIMIT, ge=0, le=64)


class CleanupConfig(ConfigModel):
    # Abaixo desta nitidez (variância do laplaciano da miniatura) a foto é marcada como tremida.
    blur_limit: float = Field(default=DEFAULT_BLUR_LIMIT, ge=0)


class ClassificationConfig(ConfigModel):
    """Os dois limites opcionais do lote; o último valor usado fica salvo."""

    # Quantas mídias o lote classifica; vazio, sem limite.
    max_items: int | None = Field(default=None, ge=1)
    # O horário local em que o lote para, "HH:MM"; vazio, sem horário.
    stop_at: str | None = Field(default=None, pattern=STOP_AT_PATTERN)


class EventsConfig(ConfigModel):
    """Como as fotos viram eventos e de onde vêm os tipos de evento que o modelo sugere."""

    # O caminho exato da tag do ramo de eventos na árvore do digiKam (`Evento`); os filhos dela
    # são os tipos. Vazio, a fase de eventos não roda.
    branch: str | None = None
    # O maior intervalo, em horas, entre duas fotos seguidas do mesmo evento.
    gap_hours: float = Field(default=DEFAULT_EVENT_GAP_HOURS, gt=0)
    # Um grupo com menos fotos que isto fica como fotos avulsas.
    min_photos: int = Field(default=DEFAULT_EVENT_MIN_PHOTOS, ge=2)


class AppConfig(ConfigModel):
    digikam: DigikamConfig = Field(default_factory=DigikamConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)
    model: ModelConfig = Field(default_factory=ModelConfig)
    duplicates: DuplicatesConfig = Field(default_factory=DuplicatesConfig)
    cleanup: CleanupConfig = Field(default_factory=CleanupConfig)
    classification: ClassificationConfig = Field(default_factory=ClassificationConfig)
    events: EventsConfig = Field(default_factory=EventsConfig)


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


def config_keys() -> frozenset[str]:
    """Toda chave que o `PATCH` aceita, no formato `secao.campo` (`duplicates.phash_limit`)."""
    return frozenset(
        f"{section}.{field}"
        for section, info in AppConfig.model_fields.items()
        for field in cast(type[BaseModel], info.annotation).model_fields
    )


def patch_config(config: AppConfig, key: str, value: Any) -> AppConfig:
    """A configuração com só a chave mudada, validada inteira. `KeyError` para chave que não
    existe; `ValidationError` para valor que a configuração não aceita."""
    if key not in config_keys():
        raise KeyError(key)
    section, field = key.split(".")
    data = config.model_dump()
    data[section][field] = value
    return AppConfig.model_validate(data)


def save_config(config: AppConfig) -> None:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as file:
        # O TOML não tem nulo: o limite vazio some do arquivo e volta como vazio ao ler.
        tomli_w.dump(config.model_dump(exclude_none=True), file)
