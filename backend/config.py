"""Configuração (`config.toml`, em %APPDATA%) e pasta de estado (%LOCALAPPDATA%)."""

import os
import tomllib
from pathlib import Path
from typing import Any, Literal, cast

import tomli_w
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

APP_DIR_NAME = "mediatagger"
LOG_FILE_NAME = "mediatagger.log"
DEFAULT_MODEL_URL = "http://localhost:1234/v1"
DEFAULT_MAX_SIDE = 1024
# O valor 768, o padrão antigo, vale como o padrão de agora ao carregar.
LEGACY_MAX_SIDE = 768
# Um modelo grande rodando de madrugada pode levar minutos por foto.
DEFAULT_TIMEOUT_SECONDS = 300
# O modelo maior responde só os grupos que o principal não resolveu e demora mais por imagem.
DEFAULT_HEAVY_TIMEOUT_SECONDS = 1800
# Quantos dos 64 bits do pHash podem diferir para duas fotos contarem como a mesma imagem.
DEFAULT_PHASH_LIMIT = 4
# Sem corte: toda cópia, até a idêntica (100%), entra no grupo.
DEFAULT_MAX_SIMILARITY = 100
MAX_PHASH_LIMIT = 16
# O limite de nitidez da Limpeza: a variância do laplaciano da miniatura em tons de cinza abaixo
# dele marca a foto como tremida. Calibrado em pares sintéticos (cena com textura e bordas, a
# mesma cena com `GaussianBlur`, miniatura de 320 px): a foto nítida deu de 310 a 556; o desfoque
# de 1,5 px deu de 177 a 304, o de 3 px de 70 a 111, o de 6 px de 25 a 35 e o de 10 px de 10 a 17.
# O 50 fica acima do desfoque forte (6 px ou mais) e abaixo do moderado (3 px), então só a foto
# claramente borrada é marcada.
DEFAULT_BLUR_LIMIT = 50.0
# O lado maior mínimo da Limpeza, em pixels: a foto abaixo dele é marcada como de resolução baixa.
DEFAULT_MIN_SIDE = 800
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


# `digikam`: o digiKam é dono da árvore de tags e do acervo, e o app só sugere. `folders`: sem o
# digiKam, o app cuida da lista de tags e organiza a Biblioteca por pastas.
LibraryMode = Literal["digikam", "folders"]


class DigikamConfig(ConfigModel):
    database: str = ""


class LibraryConfig(ConfigModel):
    # O padrão mantém quem já usava o app com o digiKam como estava.
    mode: LibraryMode = "digikam"


class PathsConfig(ConfigModel):
    inbox: str = ""
    library: str = ""


class ModelConfig(ConfigModel):
    base_url: str = DEFAULT_MODEL_URL
    # Vazio é "o modelo que o servidor tem carregado"; um nome preenchido fixa esse modelo.
    name: str = ""
    # Lado maior da imagem que o modelo recebe, em pixels.
    max_side: int = Field(default=DEFAULT_MAX_SIDE, ge=64, le=4096)
    timeout_seconds: int = Field(default=DEFAULT_TIMEOUT_SECONDS, ge=1)
    # O modelo de embedding de texto no mesmo servidor; vazio é o primeiro que o servidor lista.
    embedding_name: str = ""

    @field_validator("max_side")
    @classmethod
    def _replace_legacy_max_side(cls, value: int) -> int:
        return DEFAULT_MAX_SIDE if value == LEGACY_MAX_SIDE else value


class DuplicatesConfig(ConfigModel):
    phash_limit: int = Field(default=DEFAULT_PHASH_LIMIT, ge=0, le=MAX_PHASH_LIMIT)
    # A semelhança máxima, em %: a cópia mais parecida com a referência que isto sai do grupo (com
    # 99, as idênticas saem e ficam só as parecidas). O piso é o da escala da tela.
    max_similarity: int = Field(default=DEFAULT_MAX_SIMILARITY, ge=75, le=100)

    # Acima de 16 bits (75%) duas fotos sem relação já se ligam; o limite maior vira 16.
    @field_validator("phash_limit", mode="before")
    @classmethod
    def _cap_phash_limit(cls, value: Any) -> Any:
        if isinstance(value, int) and not isinstance(value, bool):
            return min(value, MAX_PHASH_LIMIT)
        return value


class CleanupConfig(ConfigModel):
    # Abaixo desta nitidez (variância do laplaciano da miniatura) a foto é marcada como tremida.
    blur_limit: float = Field(default=DEFAULT_BLUR_LIMIT, ge=0)
    # Abaixo deste lado maior (em pixels) a foto é marcada como de resolução baixa.
    min_side: int = Field(default=DEFAULT_MIN_SIDE, ge=1)


class ClassificationConfig(ConfigModel):
    """Os dois limites opcionais do lote, que ficam salvos com o último valor usado, o ramo de
    eventos que quem usa confirmou no primeiro uso e a chave das fotos parecidas."""

    # Quantas mídias o lote classifica; vazio, sem limite.
    max_items: int | None = Field(default=None, ge=1)
    # O horário local em que o lote para, "HH:MM"; vazio, sem horário.
    stop_at: str | None = Field(default=None, pattern=STOP_AT_PATTERN)
    # O caminho exato da tag do ramo de eventos na árvore do digiKam (`Evento`); vazio, vale o ramo
    # deduzido da Biblioteca.
    events_branch: str | None = None
    # O pedido leva as tags das fotos parecidas do acervo como candidatas (D13): o modelo de
    # embedding de imagem é baixado uma vez e o índice se atualiza a cada lote.
    similar_photos: bool = True
    # O modelo maior (nível 2) que responde os grupos que o principal não resolveu, no mesmo
    # servidor do modelo principal; vazio, sem nível 2.
    heavy_model: str = ""
    # Quanto o servidor tem para responder um grupo ao modelo maior, em segundos.
    heavy_timeout_seconds: int = Field(default=DEFAULT_HEAVY_TIMEOUT_SECONDS, ge=1)


class HdConfig(ConfigModel):
    """O HD como origem própria, separada da pasta de entrada: só lido, para o relatório."""

    # A pasta do HD; vazio, sem HD.
    source: str = ""
    # As pastas que o inventário do HD não percorre, em caminho absoluto.
    excluded: list[str] = Field(default_factory=list)

    # O caminho vazio sai da lista, e o repetido fica uma vez só, na primeira posição.
    @field_validator("excluded")
    @classmethod
    def _clean_excluded(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for path in value:
            path = path.strip()
            if path and path not in cleaned:
                cleaned.append(path)
        return cleaned


class AppConfig(ConfigModel):
    library: LibraryConfig = Field(default_factory=LibraryConfig)
    digikam: DigikamConfig = Field(default_factory=DigikamConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)
    model: ModelConfig = Field(default_factory=ModelConfig)
    duplicates: DuplicatesConfig = Field(default_factory=DuplicatesConfig)
    cleanup: CleanupConfig = Field(default_factory=CleanupConfig)
    classification: ClassificationConfig = Field(default_factory=ClassificationConfig)
    hd: HdConfig = Field(default_factory=HdConfig)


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


def log_path() -> Path:
    return state_dir() / LOG_FILE_NAME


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
