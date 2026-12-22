"""O percurso da pasta do HD: só lê, pula o oculto, as pastas de sistema e as excluídas, e
registra o que não abre em vez de parar."""

import os
from dataclasses import dataclass
from typing import Literal

from ..mediafiles import SYNCTHING_TEMP_PREFIX, _is_skipped, media_kind

HdCategory = Literal["photo", "video", "document", "other"]

# Os documentos são só contados por extensão e tamanho, sem abrir.
DOCUMENT_EXTENSIONS = frozenset(
    {
        ".pdf",
        ".doc",
        ".docx",
        ".xls",
        ".xlsx",
        ".ppt",
        ".pptx",
        ".odt",
        ".ods",
        ".odp",
        ".txt",
        ".rtf",
        ".csv",
        ".md",
        ".epub",
    }
)
# As pastas que o sistema cria na raiz de um disco: lixeira do Windows, pontos de restauração, o
# que o fsck recuperou. Comparadas pelo nome, sem diferença de maiúsculas.
SYSTEM_FOLDER_NAMES = frozenset({"$recycle.bin", "system volume information", "lost+found"})
# A lixeira de um disco removível no Linux (`.Trash-1000`).
TRASH_FOLDER_PREFIX = ".trash-"


@dataclass(frozen=True)
class HdSourceFile:
    """Um arquivo visível do HD, com o que a retomada compara."""

    path: str
    size: int
    mtime_ns: int
    category: HdCategory
    # Em minúsculas, sem o ponto; vazia no arquivo sem extensão.
    extension: str


@dataclass(frozen=True)
class WalkFailure:
    """Uma pasta que não abriu, ou um item cujo `stat` falhou, com o motivo."""

    path: str
    is_folder: bool
    reason: str


@dataclass(frozen=True)
class HdWalk:
    files: list[HdSourceFile]
    failures: list[WalkFailure]


def hd_category(name: str) -> HdCategory:
    kind = media_kind(name)
    if kind != "other":
        return kind
    if os.path.splitext(name)[1].lower() in DOCUMENT_EXTENSIONS:
        return "document"
    return "other"


def file_extension(name: str) -> str:
    return os.path.splitext(name)[1].lower().removeprefix(".")


def path_key(path: str) -> str:
    """O caminho na forma de comparar: normalizado e, no Windows, sem diferença de maiúsculas."""
    return os.path.normcase(os.path.normpath(path))


def _is_system_folder(name: str) -> bool:
    lowered = name.lower()
    return lowered in SYSTEM_FOLDER_NAMES or lowered.startswith(TRASH_FOLDER_PREFIX)


def _skipped_by_name(name: str) -> bool:
    """O que se pula sem precisar do `stat`: o nome oculto, o temporário do Syncthing e as pastas
    de sistema (cujo `stat` costuma falhar por permissão, o que não é uma falha de quem usa)."""
    return name.startswith((".", SYNCTHING_TEMP_PREFIX)) or _is_system_folder(name)


def _folder_reason(error: OSError) -> str:
    return f"Não foi possível abrir a pasta: {error.strerror or error}."


def _entry_reason(error: OSError) -> str:
    return f"Não foi possível ler o arquivo: {error.strerror or error}."


def _looks_like_folder(entry: os.DirEntry[str]) -> bool:
    try:
        return entry.is_dir(follow_symlinks=False)
    except OSError:
        return False


def walk_hd(root: str, excluded: list[str]) -> HdWalk:
    """Os arquivos visíveis de `root` e das subpastas, pasta por pasta em ordem de nome, e o que
    não abriu no caminho. Só lê: o HD nunca é alterado. Um atalho para pasta (link simbólico ou
    junção do Windows) não é seguido."""
    excluded_keys = {path_key(path) for path in excluded if path.strip()}
    files: list[HdSourceFile] = []
    failures: list[WalkFailure] = []
    root = os.path.normpath(root)
    if path_key(root) in excluded_keys:
        return HdWalk(files, failures)

    # Pilha explícita: a profundidade das pastas de um HD não esbarra no limite de recursão.
    folders = [root]
    while folders:
        folder = folders.pop()
        try:
            with os.scandir(folder) as scanner:
                entries = sorted(scanner, key=lambda entry: entry.name)
        except OSError as error:
            failures.append(WalkFailure(folder, True, _folder_reason(error)))
            continue
        subfolders: list[str] = []
        for entry in entries:
            # A junção sai antes do `stat`, que olharia o destino dela: as que o Windows cria nas
            # pastas de usuário negam o acesso, e isso não é uma falha do HD.
            if _skipped_by_name(entry.name) or entry.is_junction():
                continue
            try:
                info = entry.stat()
            except OSError as error:
                is_folder = _looks_like_folder(entry)
                reason = _folder_reason(error) if is_folder else _entry_reason(error)
                failures.append(WalkFailure(entry.path, is_folder, reason))
                continue
            if _is_skipped(entry, info):
                continue
            try:
                if entry.is_dir(follow_symlinks=False):
                    if path_key(entry.path) not in excluded_keys:
                        subfolders.append(entry.path)
                elif entry.is_file():
                    files.append(
                        HdSourceFile(
                            entry.path,
                            info.st_size,
                            info.st_mtime_ns,
                            hd_category(entry.name),
                            file_extension(entry.name),
                        )
                    )
            except OSError as error:
                failures.append(WalkFailure(entry.path, False, _entry_reason(error)))
        # A primeira subpasta em ordem de nome sai da pilha primeiro.
        folders.extend(reversed(subfolders))
    return HdWalk(files, failures)
