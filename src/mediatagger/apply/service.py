"""A prévia e a execução de gravar as tags aprovadas nos sidecars."""

import hashlib
import json
import os
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..jobs import JobContext, Work
from ..journal import SIDECAR_SUFFIX, Journal, copy_atomically
from ..moves import sha256_of
from ..review.service import review_outcome
from ..state import StateDatabase
from ..xmp import Runner, XmpError, append_tags, create_sidecar, key_of, read_sidecars


class SidecarTagCount(BaseModel):
    tag: str
    # Quantas mídias ainda não têm a tag no sidecar e vão recebê-la.
    media_count: int
    # A tag não existe na árvore do digiKam: a gravação a cria no primeiro scan.
    is_new: bool


class SidecarPreview(BaseModel):
    # As fotos aprovadas na revisão.
    approved: int
    # Aprovadas com tag, sem sidecar: o sidecar nasce na gravação.
    to_create: int
    # Aprovadas com tag, com sidecar que ainda não tem todas as tags: o sidecar ganha as que faltam.
    to_update: int
    # Aprovadas com tag, cujo sidecar já tem todas elas: nada é gravado.
    already_complete: int
    # Aprovadas sem nenhuma tag: ficam sem sidecar.
    without_tags: int
    tags: list[SidecarTagCount]
    # O SHA-256 do que a gravação vai fazer: o servidor confere que o que vai ser gravado é o que
    # a pessoa viu.
    fingerprint: str


class SidecarsPreviewChanged(BaseModel):
    """A resposta 409 da execução quando a prévia mudou: a nova vem junto."""

    detail: str
    preview: SidecarPreview


@dataclass(frozen=True)
class PlannedWrite:
    path: str
    sidecar: str
    # As tags que o sidecar ainda não tem, na ordem da revisão.
    tags: tuple[str, ...]
    # O hash do sidecar que existe agora; vazio quando ele não existe.
    sidecar_sha256: str | None


@dataclass(frozen=True)
class SidecarPlan:
    preview: SidecarPreview
    writes: list[PlannedWrite]


def _fingerprint(
    audited: Sequence[tuple[str, tuple[str, ...], str | None]],
    without_tags: Sequence[str],
    new_tags: Sequence[str],
) -> str:
    content = {
        "media": [[path, list(tags), sha] for path, tags, sha in audited],
        "without_tags": list(without_tags),
        "new_tags": list(new_tags),
    }
    return hashlib.sha256(
        json.dumps(content, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def build_plan(session: Session, runner: Runner, library_tags: Sequence[str]) -> SidecarPlan:
    """Para cada foto aprovada com tag, as tags que o sidecar existente ainda não tem. O que o
    sidecar já tem é o `XMP-digiKam:TagsList`, o campo de onde o digiKam lê as tags."""
    outcome = review_outcome(session)
    known = set(library_tags)
    tagged = [photo for photo in outcome.approved if photo.tags]
    without_tags = [photo.path for photo in outcome.approved if not photo.tags]

    sidecars = {photo.path: photo.path + SIDECAR_SUFFIX for photo in tagged}
    existing = [sidecar for sidecar in sidecars.values() if os.path.isfile(sidecar)]
    contents = read_sidecars(runner, existing)

    audited: list[tuple[str, tuple[str, ...], str | None]] = []
    writes: list[PlannedWrite] = []
    counts: dict[str, int] = {}
    to_create = to_update = already_complete = 0
    for photo in tagged:
        sidecar = sidecars[photo.path]
        digest = sha256_of(sidecar) if sidecar in existing else None
        content = contents.get(key_of(sidecar))
        present = set(content.tags) if content is not None else set()
        missing = tuple(dict.fromkeys(tag for tag in photo.tags if tag not in present))
        audited.append((photo.path, missing, digest))
        if not missing:
            already_complete += 1
            continue
        writes.append(PlannedWrite(photo.path, sidecar, missing, digest))
        if digest is None:
            to_create += 1
        else:
            to_update += 1
        for tag in missing:
            counts[tag] = counts.get(tag, 0) + 1

    tags = [
        SidecarTagCount(tag=tag, media_count=count, is_new=tag not in known)
        for tag, count in sorted(counts.items())
    ]
    new_tags = [entry.tag for entry in tags if entry.is_new]
    preview = SidecarPreview(
        approved=len(outcome.approved),
        to_create=to_create,
        to_update=to_update,
        already_complete=already_complete,
        without_tags=len(without_tags),
        tags=tags,
        fingerprint=_fingerprint(audited, without_tags, new_tags),
    )
    return SidecarPlan(preview, writes)


def make_write_work(
    database: StateDatabase, run_id: int, runner: Runner, writes: Sequence[PlannedWrite]
) -> Work:
    """O trabalho da execução: uma mídia por vez, cada resultado no diário assim que sai. A
    parada vale depois da mídia em curso."""
    journal = Journal(database)

    def write_one(planned: PlannedWrite) -> None:
        sidecar = planned.sidecar
        if not os.path.isfile(planned.path):
            journal.record_skip(
                run_id, "sidecar_write", sidecar, sidecar, "A mídia não está mais no lugar."
            )
            return
        current = sha256_of(sidecar) if os.path.isfile(sidecar) else None
        if current != planned.sidecar_sha256:
            journal.record_skip(
                run_id, "sidecar_write", sidecar, sidecar, "O sidecar mudou depois da prévia."
            )
            return

        # A operação está no diário, pendente, antes de qualquer arquivo mudar.
        existed = current is not None
        write = journal.begin_sidecar_write(run_id, sidecar, existed)
        try:
            if write.backup_path is not None:
                copy_atomically(sidecar, write.backup_path)
            else:
                create_sidecar(runner, planned.path, sidecar)
            append_tags(runner, sidecar, planned.tags)
            digest = sha256_of(sidecar)
        except (XmpError, OSError) as error:
            # O sidecar que nasceu nesta operação não sobra pela metade.
            if not existed and os.path.lexists(sidecar):
                os.remove(sidecar)
            journal.resolve(write.operation_id, "failed", str(error))
            return
        verb = "acrescentadas ao sidecar" if existed else "no sidecar novo"
        journal.resolve(write.operation_id, "done", f"{len(planned.tags)} tags {verb}.", digest)

    def work(context: JobContext) -> None:
        done = 0
        try:
            for planned in writes:
                if context.stop_requested:
                    journal.finish_run(run_id, "stopped")
                    return
                write_one(planned)
                done += 1
                context.advance(done)
            journal.finish_run(run_id, "done")
        except Exception:
            journal.finish_run(run_id, "failed")
            raise

    return work
