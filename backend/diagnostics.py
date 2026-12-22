"""Diagnóstico: cada pré-requisito do app vira uma linha com estado, mensagem e o que fazer."""

import io
import sqlite3
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import httpx
from PIL import Image
from pydantic import BaseModel

from . import llm
from .config import AppConfig, ConfigError, config_exists, load_config
from .digikam.db import read_library
from .digikam.volumes import DriveSerials
from .digikamrc import WRITING_MODE_SIDECAR_ONLY, read_digikam_settings
from .tools import find_tool, searched_places

DiagnosticStatus = Literal["ok", "warning", "error"]

# O servidor pode estar carregando o modelo na memória: o limite de espera da prova é largo.
MODEL_PROBE_TIMEOUT_SECONDS = 120.0
PROBE_COLORS = ["red", "green", "blue", "yellow"]
PROBE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"color": {"type": "string", "enum": PROBE_COLORS}},
    "required": ["color"],
    "additionalProperties": False,
}


class DiagnosticCheck(BaseModel):
    id: str
    title: str
    status: DiagnosticStatus
    message: str
    # O que fazer quando o estado não é ok.
    action: str | None = None


class DiagnosticsReport(BaseModel):
    checks: list[DiagnosticCheck]
    has_errors: bool


def _ok(check_id: str, title: str, message: str) -> DiagnosticCheck:
    return DiagnosticCheck(id=check_id, title=title, status="ok", message=message)


def _error(check_id: str, title: str, message: str, action: str) -> DiagnosticCheck:
    return DiagnosticCheck(id=check_id, title=title, status="error", message=message, action=action)


# Caminho vazio não existe: `Path("")` seria a pasta atual.
def _is_dir(path: str) -> bool:
    return bool(path.strip()) and Path(path).is_dir()


def _is_file(path: str) -> bool:
    return bool(path.strip()) and Path(path).is_file()


@dataclass(frozen=True)
class PathRequirement:
    """Um caminho que a configuração precisa ter: a chave, o nome para as mensagens, o valor
    salvo e se ele existe no disco (um valor vazio nunca existe)."""

    key: Literal["database", "inbox", "library"]
    label: str
    value: str
    exists: bool


def path_requirements(config: AppConfig) -> list[PathRequirement]:
    """Os caminhos sem os quais o app não roda: o banco do digiKam (só no modo com ele), a entrada
    e a Biblioteca. O Diagnóstico e o assistente de primeiro uso leem a regra daqui."""
    paths = config.paths
    database = config.digikam.database
    folders = [
        PathRequirement("inbox", "a pasta de entrada", paths.inbox, _is_dir(paths.inbox)),
        PathRequirement("library", "a Biblioteca", paths.library, _is_dir(paths.library)),
    ]
    if config.library.mode != "digikam":
        return folders
    return [
        PathRequirement("database", "o banco do digiKam", database, _is_file(database)),
        *folders,
    ]


def check_config(config: AppConfig, config_problem: str | None) -> DiagnosticCheck:
    title = "Configuração"
    action = "Preencha e salve a tela Configuração."
    if config_problem:
        return _error("config", title, config_problem, "Corrija o config.toml ou salve de novo.")
    if not config_exists():
        return _error("config", title, "Ainda não há configuração salva.", action)

    requirements = path_requirements(config)
    missing = [item.label for item in requirements if not item.value.strip()]
    if not config.model.base_url.strip():
        missing.append("o endereço do servidor do modelo")
    if missing:
        return _error("config", title, f"Falta preencher: {', '.join(missing)}.", action)

    not_found = [f"{item.label} ({item.value})" for item in requirements if not item.exists]
    if not_found:
        return _error("config", title, f"Não existe: {', '.join(not_found)}.", action)
    return _ok("config", title, "A configuração está completa e os caminhos existem.")


def check_model_server(config: AppConfig, transport: httpx.BaseTransport | None) -> DiagnosticCheck:
    title = "Servidor do modelo"
    action = (
        "Abra o servidor do modelo (LM Studio, Ollama ou llama-server) "
        "e confira o endereço em Avançado, na Classificação."
    )
    if not config.model.base_url.strip():
        return _error("model_server", title, "O endereço do servidor não está configurado.", action)
    try:
        models = llm.list_models(config.model.base_url, transport=transport)
    except llm.LlmError as error:
        return _error("model_server", title, str(error), action)
    try:
        model = llm.resolve_model(config.model.base_url, config.model.name, transport=transport)
    except llm.LlmError as error:
        return _error("model_server", title, str(error), "Carregue um modelo no servidor.")
    in_use = f"Modelo em uso: {model.name} ({llm.MODEL_SOURCE_LABELS[model.source]})."
    if model.source == "pinned" and model.name not in models:
        return DiagnosticCheck(
            id="model_server",
            title=title,
            status="warning",
            message=f"O servidor responde, mas não lista o modelo {model.name}. {in_use}",
            action="Carregue o modelo no servidor ou escolha outro em Avançado, na Classificação.",
        )
    return _ok(
        "model_server", title, f"O servidor responde e lista {len(models)} modelo(s). {in_use}"
    )


def _probe_image() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), (220, 30, 30)).save(buffer, format="JPEG")
    return buffer.getvalue()


def _fits_probe_schema(value: Any) -> bool:
    return isinstance(value, dict) and set(value) == {"color"} and value["color"] in PROBE_COLORS


def check_model_response(
    config: AppConfig, transport: httpx.BaseTransport | None
) -> DiagnosticCheck:
    title = "Modelo: imagem e JSON Schema"
    if not config.model.base_url.strip():
        return _error(
            "model_response",
            title,
            "O endereço do servidor não está configurado.",
            "Preencha o endereço do servidor do modelo em Avançado, na Classificação.",
        )
    started = time.monotonic()
    try:
        model = llm.resolve_model(config.model.base_url, config.model.name, transport=transport)
        answer = llm.complete_json(
            config.model.base_url,
            model=model.name,
            prompt="Qual é a cor predominante desta imagem?",
            image_jpeg=_probe_image(),
            schema_name="probe",
            schema=PROBE_SCHEMA,
            timeout=MODEL_PROBE_TIMEOUT_SECONDS,
            transport=transport,
        )
    except llm.LlmError as error:
        return _error(
            "model_response",
            title,
            str(error),
            "Carregue um modelo de visão e confira se o servidor aceita imagem e JSON Schema.",
        )
    if not _fits_probe_schema(answer):
        return _error(
            "model_response",
            title,
            "O modelo respondeu, mas a resposta não segue o JSON Schema pedido.",
            "Use um modelo e um servidor que aceitem resposta estruturada (JSON Schema).",
        )
    elapsed = time.monotonic() - started
    return _ok(
        "model_response",
        title,
        f"O modelo recebeu a imagem e respondeu no esquema em {elapsed:.1f} s.",
    )


def check_executable(name: str, title: str, how_to_install: str) -> DiagnosticCheck:
    found = find_tool(name)
    if found:
        return _ok(name, title, f"Encontrado em {found}.")
    return _error(
        name, title, f"O {name} não foi encontrado; procurei {searched_places()}.", how_to_install
    )


def check_exiftool() -> DiagnosticCheck:
    return check_executable(
        "exiftool", "ExifTool", "Instale o ExifTool (exiftool.org) e ponha-o no PATH."
    )


def check_ffmpeg() -> DiagnosticCheck:
    return check_executable("ffmpeg", "FFmpeg", "Instale o FFmpeg (ffmpeg.org) e ponha-o no PATH.")


def check_database(config: AppConfig, drives: DriveSerials | None = None) -> DiagnosticCheck:
    title = "Banco do digiKam"
    path = Path(config.digikam.database) if config.digikam.database.strip() else None
    if path is None or not path.is_file():
        return _error(
            "database",
            title,
            "O banco do digiKam não foi encontrado.",
            "Escolha o digikam4.db na Configuração.",
        )
    action = "Confira se o arquivo é o digikam4.db do digiKam e se o disco está acessível."
    try:
        library = read_library(path, drives=drives, with_items=False)
    except (sqlite3.Error, OSError) as error:
        return _error("database", title, f"Não foi possível ler o banco: {error}.", action)
    if library.schema_version is None:
        return _error("database", title, "A tabela Settings não tem a DBVersion.", action)

    count = len(library.suggestible_tags)
    noun = "tag que o modelo pode sugerir" if count == 1 else "tags que o modelo pode sugerir"
    message = f"Lido por snapshot (esquema {library.schema_version}): {count} {noun}."
    if library.warnings:
        return DiagnosticCheck(
            id="database",
            title=title,
            status="warning",
            message=" ".join([message, *library.warnings]),
            action="Confira a versão do digiKam e se os discos da coleção estão conectados.",
        )
    return _ok("database", title, message)


def check_digikamrc() -> DiagnosticCheck:
    title = "Configuração do digiKam"
    settings = read_digikam_settings()
    if settings is None:
        return _error(
            "digikamrc",
            title,
            "O arquivo digikamrc não foi encontrado em %LOCALAPPDATA%.",
            "Abra o digiKam uma vez, para ele gravar a configuração, e feche-o.",
        )

    errors: list[str] = []
    warnings: list[str] = []
    if settings.database_type is None:
        errors.append("O digikamrc não diz qual é o tipo de banco (Database Type).")
    elif settings.database_type != "QSQLITE":
        errors.append(
            f"O digiKam usa o banco {settings.database_type}; o MediaTagger só suporta SQLite."
        )
    required = [
        ("Use XMP Sidecar For Reading", settings.use_xmp_sidecar_for_reading, "true"),
        ("Use Compatible File Name", settings.use_compatible_file_name, "false"),
    ]
    for key, value, expected in required:
        if value is None:
            errors.append(f"A chave {key} não está no digikamrc (o esperado é {expected}).")
        elif value != expected:
            errors.append(f"{key} está {value}, e o esperado é {expected}.")
    mode = settings.metadata_writing_mode
    if mode != WRITING_MODE_SIDECAR_ONLY:
        found = "não está no digikamrc" if mode is None else f"vale {mode}"
        warnings.append(f"Metadata Writing Mode {found}; o recomendado é 1, gravar só no sidecar.")

    action = (
        "No digiKam, em Configurações > Configurar digiKam > Metadados > Sidecars, "
        "ligue a leitura do sidecar XMP, desligue o nome de arquivo compatível "
        "e, de preferência, grave só no sidecar."
    )
    if errors:
        return _error("digikamrc", title, " ".join(errors + warnings), action)
    if warnings:
        return DiagnosticCheck(
            id="digikamrc", title=title, status="warning", message=" ".join(warnings), action=action
        )
    return _ok("digikamrc", title, "O digiKam lê os sidecars no formato nome.ext.xmp.")


def run_diagnostics(
    transport: httpx.BaseTransport | None = None, *, probe_model: bool = True
) -> DiagnosticsReport:
    """Todas as checagens. Sem `probe_model`, só a prova da imagem no modelo fica de fora."""
    config_problem = None
    try:
        config = load_config()
    except ConfigError as error:
        config, config_problem = AppConfig(), str(error)

    checks: list[Callable[[], DiagnosticCheck]] = [
        lambda: check_config(config, config_problem),
        lambda: check_model_server(config, transport),
        *([lambda: check_model_response(config, transport)] if probe_model else []),
        check_exiftool,
        check_ffmpeg,
        # Sem o digiKam, o banco e a configuração dele não fazem parte do app.
        *(
            [lambda: check_database(config), check_digikamrc]
            if config.library.mode == "digikam"
            else []
        ),
    ]
    # A prova do modelo pode levar minutos: as checagens rodam juntas, e o total é o da mais lenta.
    with ThreadPoolExecutor(max_workers=len(checks)) as pool:
        results = list(pool.map(lambda check: check(), checks))
    return DiagnosticsReport(
        checks=results, has_errors=any(result.status == "error" for result in results)
    )
