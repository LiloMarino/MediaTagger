"""A rota do assistente de primeiro uso, sob `/api/setup`: se ele é necessário e o que cada passo
confere."""

from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from .api import effective_config, readable_collection_roots, with_library_suggestion
from .diagnostics import (
    DiagnosticCheck,
    PathRequirement,
    check_digikamrc,
    check_exiftool,
    check_ffmpeg,
    path_requirements,
)
from .mediafiles import iter_source_files

router = APIRouter(prefix="/api/setup", generate_unique_id_function=lambda route: route.name)


class SetupRequirement(BaseModel):
    ok: bool
    # O que falta, em uma frase, quando não está ok.
    message: str | None


class SetupSteps(BaseModel):
    """Os pré-requisitos de configuração: sem eles o assistente abre e o passo não avança."""

    database: SetupRequirement
    inbox: SetupRequirement
    library: SetupRequirement


class SetupStatus(BaseModel):
    # Verdadeiro sem `config.toml` ou com algum pré-requisito de configuração vazio ou fora do
    # disco; o servidor do modelo fora do ar não conta.
    needed: bool
    steps: SetupSteps
    # As raízes da coleção que o banco do digiKam guarda e que se resolvem em pasta.
    collection_roots: list[str]
    # As opções de sidecar do digiKam (D3), lidas do `digikamrc`.
    sidecar: DiagnosticCheck
    # O exiftool e o ffmpeg que não foram encontrados; vazio quando os dois estão.
    missing_tools: list[DiagnosticCheck]


def _requirement(item: PathRequirement) -> SetupRequirement:
    if item.exists:
        return SetupRequirement(ok=True, message=None)
    if not item.value.strip():
        return SetupRequirement(ok=False, message=f"Falta preencher {item.label}.")
    return SetupRequirement(ok=False, message=f"Não existe {item.label} ({item.value}).")


# Sem o digiKam, o banco não é pedido, e o app lê e grava os sidecars sem depender da configuração
# de outro programa.
NOT_NEEDED = SetupRequirement(ok=True, message=None)


def _without_digikam_sidecar() -> DiagnosticCheck:
    return DiagnosticCheck(
        id="digikamrc",
        title="Sidecars",
        status="ok",
        message="Sem o digiKam, o app lê e grava as tags nos sidecars nome.ext.xmp.",
    )


@router.get("")
def get_setup() -> SetupStatus:
    config, saved = effective_config()
    # O que decide abrir o assistente é o que está gravado; a sugestão da Biblioteca, que só
    # preenche a tela, entra depois.
    needed = not (saved and all(item.exists for item in path_requirements(config)))
    shown = with_library_suggestion(config, saved).config
    requirements = {item.key: _requirement(item) for item in path_requirements(shown)}
    requirements.setdefault("database", NOT_NEEDED)
    with_digikam = shown.library.mode == "digikam"
    tools = [check_exiftool(), check_ffmpeg()]
    return SetupStatus(
        needed=needed,
        steps=SetupSteps(**requirements),
        collection_roots=(
            readable_collection_roots(shown.digikam.database) if with_digikam else []
        ),
        sidecar=check_digikamrc() if with_digikam else _without_digikam_sidecar(),
        missing_tools=[tool for tool in tools if tool.status != "ok"],
    )


class InboxCounts(BaseModel):
    photos: int
    videos: int
    others: int


@router.get("/inbox-counts")
def get_inbox_counts() -> InboxCounts | None:
    """As fotos, os vídeos e os outros arquivos que há na pasta de entrada agora, contados pelo
    mesmo percurso do inventário e sem gravar nada; `None` quando a pasta não existe."""
    inbox = effective_config()[0].paths.inbox
    if not Path(inbox).is_dir() or not inbox.strip():
        return None
    kinds = [file.kind for file in iter_source_files(inbox)]
    return InboxCounts(
        photos=kinds.count("photo"), videos=kinds.count("video"), others=kinds.count("other")
    )
