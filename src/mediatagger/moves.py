"""Mover um arquivo (D9): a regra única de quem tira mídia ou sidecar de um lugar e a leva a outro.

Nada é sobrescrito nem apagado sem que o conteúdo já esteja inteiro em outro lugar: no mesmo
volume o arquivo é renomeado; entre volumes é copiado, conferido pelo hash e só então removido
da origem."""

import hashlib
import os
import shutil
from dataclasses import dataclass
from typing import Literal

HASH_CHUNK_BYTES = 1024 * 1024
PART_SUFFIX = ".part"

MoveStatus = Literal["done", "skipped", "failed"]


@dataclass(frozen=True)
class MoveResult:
    status: MoveStatus
    # O motivo, quando o arquivo não foi movido.
    reason: str | None = None
    # O SHA-256 do arquivo que foi (ou ia ser) movido.
    sha256: str | None = None


class _CopyMismatchError(Exception):
    pass


def sha256_of(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        while chunk := file.read(HASH_CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def _existing_ancestor(path: str) -> str:
    """A pasta mais funda de `path` que já existe: o volume do destino é o dela."""
    current = os.path.abspath(path)
    while not os.path.exists(current):
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return current


def same_volume(source: str, destination: str) -> bool:
    """A origem e a pasta do destino ficam no mesmo volume."""
    destination_folder = _existing_ancestor(os.path.dirname(destination))
    return os.stat(source).st_dev == os.stat(destination_folder).st_dev


def _copy_verified_then_remove(source: str, destination: str, digest: str) -> None:
    """A cópia nasce com nome provisório e só ganha o nome final com o hash igual ao da origem:
    um destino com o nome final é sempre um arquivo inteiro. A origem sai por último."""
    part = f"{destination}{PART_SUFFIX}"
    try:
        shutil.copy2(source, part)
        if sha256_of(part) != digest:
            raise _CopyMismatchError
        os.rename(part, destination)
    except BaseException:
        if os.path.lexists(part):
            os.remove(part)
        raise
    os.remove(source)


def move_file(source: str, destination: str) -> MoveResult:
    """Move `source` para `destination`, criando as pastas do destino. Destino que já existe
    nunca é sobrescrito: a operação é pulada com o motivo. A pasta de origem que fica vazia fica
    onde está."""
    if not os.path.lexists(source):
        return MoveResult("failed", "O arquivo de origem não existe.")
    if os.path.lexists(destination):
        return MoveResult("skipped", "O destino já existe; nada foi sobrescrito.")
    digest: str | None = None
    try:
        digest = sha256_of(source)
        os.makedirs(os.path.dirname(destination), exist_ok=True)
        if same_volume(source, destination):
            os.rename(source, destination)
        else:
            _copy_verified_then_remove(source, destination, digest)
    except _CopyMismatchError:
        return MoveResult(
            "failed", "A cópia não confere com o original; a origem foi mantida.", digest
        )
    except OSError as error:
        return MoveResult("failed", str(error), digest)
    return MoveResult("done", None, digest)
