"""O diário (D9): o registro de cada operação em arquivo e o desfazer de uma execução inteira.

A operação entra no diário como pendente antes de acontecer e ganha o estado final depois: o
diário sozinho diz o que uma execução interrompida chegou a fazer. O desfazer parte só dele."""

import hashlib
import json
import os
import shutil
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from sqlalchemy import ForeignKey, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

from .config import state_dir
from .jobs import JobContext, Work
from .moves import COLLISION_REASONS, PART_SUFFIX, MoveResult, collision_of, move_file, sha256_of
from .state import Base, StateDatabase, UtcDateTime, utc_now

# `restore` devolve mídias da lixeira ao lugar de origem; `empty_trash` apaga o que está nela;
# `keep_duplicates` é a decisão de manter cópias, que não move arquivo.
RunKind = Literal[
    "move_duplicates", "keep_duplicates", "cleanup", "apply", "undo", "restore", "empty_trash"
]
RunStatus = Literal["running", "done", "stopped", "failed", "interrupted"]
OperationStatus = Literal["pending", "done", "skipped", "failed"]
# `sidecar_write` é a gravação de tags num sidecar: a origem e o destino são o próprio sidecar.
# `purge` é o apagamento de um arquivo da lixeira: a origem e o destino são o próprio arquivo, e
# `reverts_id` aponta a operação que o levou para lá. `keep` é a decisão de manter a cópia no
# caminho `source` (igual a `destination`): só o banco muda, e o arquivo fica onde está.
OperationRole = Literal["media", "sidecar", "sidecar_write", "purge", "keep"]
# O que o desfazer faz com uma operação, conforme o que o disco mostra agora.
UndoAction = Literal[
    "restore",
    "remove_copy",
    "conflict",
    "already_back",
    "lost",
    "restore_sidecar",
    "remove_sidecar",
    "sidecar_changed",
    "backup_missing",
    "unkeep",
]

SIDECAR_SUFFIX = ".xmp"

UNDO_MESSAGES: dict[UndoAction, str] = {
    "restore": "Volta para o lugar de origem.",
    "remove_copy": "A origem já tem o mesmo conteúdo: só a cópia do destino é removida.",
    "conflict": "A origem está ocupada por outro arquivo: nada é tocado.",
    "already_back": "O arquivo já está na origem.",
    "lost": "O arquivo não está na origem nem no destino.",
    "restore_sidecar": "O sidecar volta ao conteúdo que tinha antes da gravação.",
    "remove_sidecar": "O sidecar nasceu na gravação: ele é removido.",
    "sidecar_changed": "O sidecar mudou depois da gravação: nada é tocado.",
    "backup_missing": "A cópia de segurança do sidecar não existe mais: nada é tocado.",
    "unkeep": "A cópia deixa de ser mantida e volta ao grupo de duplicatas.",
}


class JournalRun(Base):
    """Uma execução: o conjunto de operações de uma ação confirmada."""

    __tablename__ = "journal_run"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str]
    status: Mapped[str]
    # Numa execução do tipo desfazer, a execução que ela desfaz.
    undoes_run_id: Mapped[int | None] = mapped_column(ForeignKey("journal_run.id"))
    started_at: Mapped[datetime] = mapped_column(UtcDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class JournalOperation(Base):
    """Um arquivo movido (ou que ia ser). A ordem do `id` é a ordem em que aconteceram."""

    __tablename__ = "journal_operation"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("journal_run.id"), index=True)
    role: Mapped[str]
    source: Mapped[str]
    destination: Mapped[str]
    # O SHA-256 do arquivo movido.
    sha256: Mapped[str | None]
    status: Mapped[str]
    reason: Mapped[str | None]
    # A operação que esta desfaz (no desfazer e na volta do sidecar quando a mídia não foi).
    reverts_id: Mapped[int | None] = mapped_column(ForeignKey("journal_operation.id"))
    # Na gravação de tags: a cópia do sidecar de antes. Vazio quando o sidecar nasceu na gravação.
    backup_path: Mapped[str | None]


class UndoError(Exception):
    """A execução não pode ser desfeita; a mensagem é o motivo que a tela mostra."""


class RunNotFoundError(LookupError):
    pass


@dataclass(frozen=True)
class UndoStep:
    """Uma operação a desfazer, com a ação que o disco pede agora."""

    operation_id: int
    role: OperationRole
    # A origem da operação original (para onde o arquivo volta) e o destino dela (onde está).
    source: str
    destination: str
    # `pending` ou `done`.
    status: str
    action: UndoAction
    # Na gravação de tags: o hash do sidecar gravado e a cópia de segurança do sidecar de antes.
    sha256: str | None = None
    backup_path: str | None = None


@dataclass(frozen=True)
class SidecarWrite:
    """A operação aberta para gravar tags num sidecar e a cópia de segurança dele, se houver."""

    operation_id: int
    backup_path: str | None


def backup_dir(run_id: int) -> Path:
    return state_dir() / "backups" / str(run_id)


def copy_atomically(source: str, destination: str) -> None:
    """Copia `source` para `destination`: o destino só ganha o nome final com o conteúdo inteiro
    e igual ao da origem."""
    part = f"{destination}{PART_SUFFIX}"
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    try:
        shutil.copyfile(source, part)
        if sha256_of(part) != sha256_of(source):
            raise OSError("A cópia não ficou igual à origem.")
        os.replace(part, destination)
    finally:
        if os.path.lexists(part):
            os.remove(part)


class Journal:
    """Grava as operações e as execuções no estado, cada uma numa transação própria."""

    def __init__(self, database: StateDatabase) -> None:
        self._database = database

    def begin_run(self, kind: RunKind, *, undoes_run_id: int | None = None) -> int:
        with self._database.session() as session:
            run = JournalRun(
                kind=kind, status="running", undoes_run_id=undoes_run_id, started_at=utc_now()
            )
            session.add(run)
            session.commit()
            return run.id

    def finish_run(self, run_id: int, status: RunStatus) -> None:
        with self._database.session() as session:
            session.execute(
                update(JournalRun)
                .where(JournalRun.id == run_id)
                .values(status=status, finished_at=utc_now())
            )
            session.commit()

    def _open(
        self,
        run_id: int,
        role: OperationRole,
        source: str,
        destination: str,
        *,
        status: OperationStatus = "pending",
        reason: str | None = None,
        reverts_id: int | None = None,
    ) -> int:
        with self._database.session() as session:
            operation = JournalOperation(
                run_id=run_id,
                role=role,
                source=source,
                destination=destination,
                status=status,
                reason=reason,
                reverts_id=reverts_id,
            )
            session.add(operation)
            session.commit()
            return operation.id

    def resolve(
        self,
        operation_id: int,
        status: OperationStatus,
        reason: str | None = None,
        sha256: str | None = None,
    ) -> None:
        """Dá o estado final à operação; o hash só substitui um valor já gravado se vier."""
        values: dict[str, str | None] = {"status": status, "reason": reason}
        if sha256 is not None:
            values["sha256"] = sha256
        with self._database.session() as session:
            session.execute(
                update(JournalOperation).where(JournalOperation.id == operation_id).values(values)
            )
            session.commit()

    def record_skip(
        self,
        run_id: int,
        role: OperationRole,
        source: str,
        destination: str,
        reason: str,
        *,
        reverts_id: int | None = None,
    ) -> None:
        """Registra a operação que já nasce pulada: nada aconteceu, então não há pendente."""
        self._open(
            run_id,
            role,
            source,
            destination,
            status="skipped",
            reason=reason,
            reverts_id=reverts_id,
        )

    def record_keep(self, run_id: int, path: str, *, reverts_id: int | None = None) -> None:
        """Registra a decisão de manter (ou de voltar atrás dela, com `reverts_id`) a cópia em
        `path`. Nenhum arquivo muda: a operação já nasce feita."""
        self._open(run_id, "keep", path, path, status="done", reverts_id=reverts_id)

    def _move_recorded(
        self,
        run_id: int,
        role: OperationRole,
        source: str,
        destination: str,
        reverts_id: int | None,
    ) -> tuple[int, MoveResult]:
        # A operação está no diário, pendente, antes de o arquivo sair do lugar.
        operation_id = self._open(run_id, role, source, destination, reverts_id=reverts_id)
        result = move_file(source, destination)
        self.resolve(operation_id, result.status, result.reason, result.sha256)
        return operation_id, result

    def move(
        self,
        run_id: int,
        source: str,
        destination: str,
        role: OperationRole = "media",
        *,
        reverts_id: int | None = None,
    ) -> MoveResult:
        """Move um arquivo com as regras de `move_file`, registrando a operação."""
        return self._move_recorded(run_id, role, source, destination, reverts_id)[1]

    def move_with_sidecar(self, run_id: int, source: str, destination: str) -> MoveResult:
        """Move a mídia e, se existir, o sidecar `nome.ext.xmp` ao lado dela. O sidecar chega ao
        destino antes da mídia, e cada um é uma operação do diário. A mídia só sai quando o
        sidecar já chegou: um scan do digiKam no meio da mudança encontra a mídia com as tags."""
        sidecar_source = source + SIDECAR_SUFFIX
        sidecar_destination = destination + SIDECAR_SUFFIX
        has_sidecar = os.path.isfile(sidecar_source)

        collision = collision_of(source, destination)
        occupied = None if collision is None else COLLISION_REASONS[collision]
        if occupied is None and has_sidecar and os.path.lexists(sidecar_destination):
            occupied = "O sidecar já existe no destino; nada foi sobrescrito."
        if occupied is not None:
            self.record_skip(run_id, "media", source, destination, occupied)
            return MoveResult("skipped", occupied, collision=collision)

        sidecar_id: int | None = None
        if has_sidecar:
            sidecar_id, sidecar = self._move_recorded(
                run_id, "sidecar", sidecar_source, sidecar_destination, None
            )
            if sidecar.status != "done":
                reason = f"O sidecar não foi movido: {sidecar.reason}"
                self.record_skip(run_id, "media", source, destination, reason)
                return MoveResult("skipped", reason)

        _, media = self._move_recorded(run_id, "media", source, destination, None)
        if media.status != "done" and sidecar_id is not None:
            # A mídia ficou onde estava: o sidecar volta para junto dela.
            self.move(run_id, sidecar_destination, sidecar_source, "sidecar", reverts_id=sidecar_id)
        return media

    def begin_sidecar_write(self, run_id: int, sidecar: str, existed: bool) -> SidecarWrite:
        """Abre, pendente, a operação que grava tags em `sidecar`. O sidecar que já existia tem a
        cópia de segurança em `backups/<execução>/<operação>.xmp`, e o caminho dela entra no
        diário junto com a operação, antes de a cópia ser feita."""
        with self._database.session() as session:
            operation = JournalOperation(
                run_id=run_id,
                role="sidecar_write",
                source=sidecar,
                destination=sidecar,
                status="pending",
            )
            session.add(operation)
            session.flush()
            if existed:
                operation.backup_path = str(backup_dir(run_id) / f"{operation.id}{SIDECAR_SUFFIX}")
            session.commit()
            return SidecarWrite(operation.id, operation.backup_path)

    def restore_sidecar(self, run_id: int, step: UndoStep) -> MoveResult:
        """Devolve ao sidecar o conteúdo da cópia de segurança, que segue guardada."""
        assert step.backup_path is not None
        operation_id = self._open(
            run_id, "sidecar_write", step.destination, step.source, reverts_id=step.operation_id
        )
        try:
            copy_atomically(step.backup_path, step.destination)
            digest = sha256_of(step.destination)
        except OSError as error:
            self.resolve(operation_id, "failed", str(error))
            return MoveResult("failed", str(error))
        reason = "Sidecar devolvido ao conteúdo de antes da gravação."
        self.resolve(operation_id, "done", reason, digest)
        return MoveResult("done", reason, digest)

    def remove_sidecar(self, run_id: int, step: UndoStep) -> MoveResult:
        """Remove o sidecar que nasceu na gravação: o conteúdo dele eram só as tags gravadas."""
        operation_id = self._open(
            run_id, "sidecar_write", step.destination, step.source, reverts_id=step.operation_id
        )
        try:
            digest = sha256_of(step.destination)
            os.remove(step.destination)
        except OSError as error:
            self.resolve(operation_id, "failed", str(error))
            return MoveResult("failed", str(error))
        reason = "Sidecar removido: ele nasceu na gravação."
        self.resolve(operation_id, "done", reason, digest)
        return MoveResult("done", reason, digest)

    def purge(self, run_id: int, path: str, *, reverts_id: int) -> MoveResult:
        """Apaga de vez o arquivo `path` da lixeira. A operação entra no diário antes, e o
        apagamento encerra o desfazer da execução que mandou o arquivo para lá."""
        operation_id = self._open(run_id, "purge", path, path, reverts_id=reverts_id)
        try:
            os.remove(path)
        except OSError as error:
            self.resolve(operation_id, "failed", str(error))
            return MoveResult("failed", str(error))
        reason = "Apagado ao esvaziar a lixeira."
        self.resolve(operation_id, "done", reason)
        return MoveResult("done", reason)

    def remove_copy(
        self, run_id: int, copy: str, kept: str, role: OperationRole, *, reverts_id: int
    ) -> MoveResult:
        """Remove `copy`, que tem o mesmo conteúdo do arquivo `kept`: o conteúdo segue existindo."""
        operation_id = self._open(run_id, role, copy, kept, reverts_id=reverts_id)
        reason = "Cópia removida: a origem já tinha o mesmo conteúdo."
        try:
            digest = sha256_of(copy)
            os.remove(copy)
        except OSError as error:
            self.resolve(operation_id, "failed", str(error))
            return MoveResult("failed", str(error))
        self.resolve(operation_id, "done", reason, digest)
        return MoveResult("done", reason, digest)


def mark_interrupted(database: StateDatabase) -> None:
    """A execução que estava `running` quando o app morreu vira `interrupted`; as operações
    pendentes dela seguem como estão, e o desfazer as resolve pelo disco."""
    with database.session() as session:
        session.execute(
            update(JournalRun)
            .where(JournalRun.status == "running")
            .values(status="interrupted", finished_at=utc_now())
        )
        session.commit()


def classify_undo(destination: str, source: str) -> UndoAction:
    """A ação do desfazer para um arquivo que saiu de `source` e foi para `destination`, pelo
    estado do disco agora."""
    at_destination = os.path.lexists(destination)
    at_source = os.path.lexists(source)
    if at_destination and not at_source:
        return "restore"
    if at_destination and at_source:
        # Origem ocupada com o mesmo conteúdo: a mudança entre discos parou depois da cópia.
        return "remove_copy" if sha256_of(source) == sha256_of(destination) else "conflict"
    return "already_back" if at_source else "lost"


def classify_sidecar_undo(
    sidecar: str, status: str, sha256: str | None, backup_path: str | None
) -> UndoAction:
    """A ação do desfazer para a gravação de tags em `sidecar`, pelo hash que o sidecar tem agora.
    Só um sidecar igual ao que a gravação deixou, ou ainda igual à cópia de segurança quando a
    gravação nem chegou a acontecer, volta ao que era."""
    exists = os.path.isfile(sidecar)
    backup_exists = backup_path is not None and os.path.isfile(backup_path)
    if status == "pending":
        # Sem hash gravado: a gravação não terminou, e a cópia de segurança nasce antes dela.
        if backup_path is None:
            return "sidecar_changed" if exists else "already_back"
        if not backup_exists:
            return "already_back"
        untouched = exists and sha256_of(sidecar) == sha256_of(backup_path)
        return "already_back" if untouched else "sidecar_changed"
    if not exists:
        return "already_back" if backup_path is None else "sidecar_changed"
    if sha256_of(sidecar) != sha256:
        return "sidecar_changed"
    if backup_path is None:
        return "remove_sidecar"
    return "restore_sidecar" if backup_exists else "backup_missing"


def classify_operation(
    operation: JournalOperation, moved_sidecars: Mapping[str, str] | None = None
) -> UndoAction:
    """`moved_sidecars` diz onde está agora o sidecar que a mesma execução levou para outra pasta
    (origem -> destino): a gravação de tags nele é conferida lá, de onde o desfazer o traz de
    volta antes de restaurá-lo."""
    if operation.role == "sidecar_write":
        location = operation.destination
        if not os.path.lexists(location) and location in (moved_sidecars or {}):
            location = (moved_sidecars or {})[location]
        return classify_sidecar_undo(
            location, operation.status, operation.sha256, operation.backup_path
        )
    if operation.role == "keep":
        return "unkeep"
    return classify_undo(operation.destination, operation.source)


def classify_step(step: UndoStep) -> UndoAction:
    if step.role == "sidecar_write":
        return classify_sidecar_undo(step.destination, step.status, step.sha256, step.backup_path)
    if step.role == "keep":
        return "unkeep"
    return classify_undo(step.destination, step.source)


def undoable_operations(session: Session, run_id: int) -> list[JournalOperation]:
    """As operações da execução que ainda podem ser desfeitas: feitas ou pendentes, que não são
    elas mesmas uma volta e que nenhuma volta concluída já desfez."""
    reverted = select(JournalOperation.reverts_id).where(
        JournalOperation.reverts_id.is_not(None), JournalOperation.status == "done"
    )
    return list(
        session.scalars(
            select(JournalOperation)
            .where(
                JournalOperation.run_id == run_id,
                JournalOperation.reverts_id.is_(None),
                JournalOperation.status.in_(("done", "pending")),
                JournalOperation.id.not_in(reverted),
            )
            .order_by(JournalOperation.id)
        )
    )


def trash_emptied_at(session: Session, run_id: int) -> datetime | None:
    """Quando a lixeira foi esvaziada por último levando arquivos desta execução; `None` se nenhum
    arquivo dela foi apagado."""
    own_operations = select(JournalOperation.id).where(JournalOperation.run_id == run_id)
    return session.scalars(
        select(JournalRun.started_at)
        .join(JournalOperation, JournalOperation.run_id == JournalRun.id)
        .where(
            JournalOperation.role == "purge",
            JournalOperation.status == "done",
            JournalOperation.reverts_id.in_(own_operations),
        )
        .order_by(JournalRun.id.desc())
    ).first()


def plan_undo(session: Session, run_id: int) -> list[UndoStep]:
    """O que desfazer uma execução faria agora, lido só do diário e do disco."""
    run = session.get(JournalRun, run_id)
    if run is None:
        raise RunNotFoundError(run_id)
    if run.kind == "undo":
        raise UndoError("Uma execução de desfazer não se desfaz.")
    if run.kind in ("restore", "empty_trash"):
        raise UndoError("Esta execução não se desfaz: ela mexeu só na lixeira.")
    if run.status == "running":
        raise UndoError("Esta execução ainda está rodando.")
    emptied_at = trash_emptied_at(session, run_id)
    if emptied_at is not None:
        day = f"{emptied_at.astimezone():%d/%m/%Y}"
        raise UndoError(f"Os arquivos foram apagados ao esvaziar a lixeira em {day}.")
    already_undone = session.scalars(
        select(JournalRun.id).where(JournalRun.undoes_run_id == run_id, JournalRun.status == "done")
    ).first()
    if already_undone is not None:
        raise UndoError("Esta execução já foi desfeita.")
    operations = undoable_operations(session, run_id)
    if not operations:
        raise UndoError("Não há nada a desfazer nesta execução.")
    moved_sidecars = {
        operation.source: operation.destination
        for operation in operations
        if operation.role == "sidecar" and operation.status == "done"
    }
    return [
        UndoStep(
            operation.id,
            operation.role,  # type: ignore[arg-type]
            operation.source,
            operation.destination,
            operation.status,
            classify_operation(operation, moved_sidecars),
            operation.sha256,
            operation.backup_path,
        )
        for operation in operations
    ]


def undo_fingerprint(run_id: int, steps: Sequence[UndoStep]) -> str:
    """A impressão digital da prévia do desfazer: a execução e a ação de cada operação."""
    content = [run_id, [[step.operation_id, step.action] for step in steps]]
    return hashlib.sha256(json.dumps(content, separators=(",", ":")).encode()).hexdigest()


def undo_order(steps: Sequence[UndoStep]) -> list[UndoStep]:
    """A ordem inversa do diário; o sidecar de uma mídia volta antes dela, como na ida."""
    ordered = list(reversed(steps))
    for index in range(len(ordered) - 1):
        media, sidecar = ordered[index], ordered[index + 1]
        if (
            media.role == "media"
            and sidecar.role == "sidecar"
            and sidecar.source == media.source + SIDECAR_SUFFIX
        ):
            ordered[index], ordered[index + 1] = sidecar, media
    return ordered


def make_undo_work(
    database: StateDatabase,
    run_id: int,
    steps: Sequence[UndoStep],
    on_restored: Callable[[str], None],
    on_unkept: Callable[[str], bool] | None = None,
    on_finished: Callable[[Sequence[str]], None] | None = None,
) -> Work:
    """O trabalho do desfazer: cada passo é um arquivo que volta do destino para a origem, com as
    regras de mover. `on_restored` recebe o caminho de origem das mídias que voltaram. `on_unkept`
    desfaz a decisão de manter a cópia no caminho e diz se havia decisão. `on_finished` recebe uma
    vez, ao fim (também numa parada ou falha), os caminhos de tudo o que voltou ao fluxo."""
    journal = Journal(database)
    ordered = undo_order(steps)
    back: list[str] = []

    def undo_step(step: UndoStep) -> None:
        # O disco de agora manda: a ação é reclassificada no momento de agir.
        action = classify_step(step)
        if action == "unkeep":
            if on_unkept is not None and on_unkept(step.source):
                journal.record_keep(run_id, step.source, reverts_id=step.operation_id)
                back.append(step.source)
            else:
                journal.record_skip(
                    run_id,
                    "keep",
                    step.source,
                    step.source,
                    "A cópia já não estava mantida.",
                    reverts_id=step.operation_id,
                )
            return
        if action in ("restore_sidecar", "remove_sidecar"):
            if action == "restore_sidecar":
                journal.restore_sidecar(run_id, step)
            else:
                journal.remove_sidecar(run_id, step)
            return
        if action in ("restore", "remove_copy"):
            if step.status == "pending":
                journal.resolve(step.operation_id, "done", "Confirmada pelo disco no desfazer.")
            if action == "restore":
                result = journal.move(
                    run_id, step.destination, step.source, step.role, reverts_id=step.operation_id
                )
            else:
                result = journal.remove_copy(
                    run_id, step.destination, step.source, step.role, reverts_id=step.operation_id
                )
            if result.status == "done" and step.role == "media":
                on_restored(step.source)
                back.append(step.source)
            return
        if action == "already_back" and step.status == "pending":
            journal.resolve(step.operation_id, "skipped", "Interrompida antes de acontecer.")
        journal.record_skip(
            run_id,
            step.role,
            step.destination,
            step.source,
            UNDO_MESSAGES[action],
            reverts_id=step.operation_id,
        )

    def work(context: JobContext) -> None:
        done = 0
        try:
            for step in ordered:
                if context.stop_requested:
                    journal.finish_run(run_id, "stopped")
                    return
                undo_step(step)
                done += 1
                context.advance(done)
            journal.finish_run(run_id, "done")
        except Exception:
            journal.finish_run(run_id, "failed")
            raise
        finally:
            if on_finished is not None and back:
                on_finished(back)

    return work
