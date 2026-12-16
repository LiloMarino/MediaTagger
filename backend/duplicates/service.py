"""A prévia e a execução de tirar as duplicatas que a Entrada marcou: elas vão para a lixeira."""

import hashlib
import json
import os
from collections.abc import Sequence
from datetime import datetime
from typing import Any, Literal, cast

from pydantic import BaseModel
from sqlalchemy import CursorResult, delete, func, select, update
from sqlalchemy.orm import Session, aliased

from ..config import AppConfig
from ..inventory.duplicates import (
    COPY,
    EXACT,
    INBOX,
    LIBRARY,
    NANOSECONDS,
    PROTECTED,
    REFERENCE,
    prune_groups,
    similarity_percent,
)
from ..inventory.models import (
    DuplicateGroup,
    DuplicateMember,
    DuplicateRound,
    InventoryItem,
    KeptDuplicate,
    LibraryHash,
)
from ..inventory.service import mark_moved
from ..jobs import JobContext, Work
from ..journal import SIDECAR_SUFFIX, Journal
from ..mediafiles import MediaKind, media_kind, relative_to_inbox
from ..state import StateDatabase
from ..trash.service import send_to_trash


class DuplicateMoveItem(BaseModel):
    item_id: int
    # O caminho completo na entrada e o relativo a ela (que se repete dentro da lixeira).
    path: str
    relative_path: str
    media_kind: MediaKind
    has_sidecar: bool
    # A referência do grupo, a que fica.
    original_path: str
    original_location: Literal["library", "inbox"]
    # `exact` (mesmo conteúdo) ou `perceptual` (pHash dentro da tolerância) em relação à referência.
    kind: Literal["exact", "perceptual"]
    # A distância de Hamming entre os pHashes; 0 na exata.
    distance: int
    # A semelhança com a referência, em %: a mesma do selo da cópia no grupo.
    similarity: int


class DuplicateMovePreview(BaseModel):
    items: list[DuplicateMoveItem]
    # O SHA-256 do conteúdo da prévia: o servidor confere que o que vai para a lixeira é o que a
    # pessoa viu.
    fingerprint: str


class DuplicatesPreviewChanged(BaseModel):
    """A resposta 409 da execução quando a prévia mudou: a nova vem junto."""

    detail: str
    preview: DuplicateMovePreview


class GroupMemberInfo(BaseModel):
    """Uma mídia do grupo como a tela a mostra."""

    # O item da entrada, por onde a miniatura é pedida; vazio na mídia da Biblioteca, que a pede
    # pelo caminho.
    item_id: int | None
    path: str
    # Na entrada, o caminho a partir dela; na Biblioteca, o caminho inteiro.
    relative_path: str
    location: Literal["library", "inbox"]
    media_kind: MediaKind
    # A duração do vídeo da entrada; vazia na foto e na mídia da Biblioteca.
    duration_seconds: float | None
    # `reference` fica; `copy` pode sair (marcada ou não na tela); `protected` nunca sai por aqui (a
    # da Biblioteca e a cópia que a pessoa decidiu manter).
    role: Literal["reference", "copy", "protected"]
    width: int | None
    height: int | None
    size: int
    taken_at: datetime | None
    has_sidecar: bool
    # Em relação à referência: 100 na idêntica e `100 * (1 - distância / 64)` na parecida; vazio
    # na própria referência.
    similarity: int | None
    match: Literal["identical", "similar"] | None


class DuplicateGroupInfo(BaseModel):
    key: str
    # O grupo tem mídia na Biblioteca: a referência é uma delas e não se troca.
    reference_locked: bool
    # A referência primeiro.
    members: list[GroupMemberInfo]


class KeptMediaInfo(BaseModel):
    """Uma mídia da entrada que a pessoa decidiu manter, fora de qualquer grupo."""

    item_id: int
    path: str
    relative_path: str
    media_kind: MediaKind


class KeptMediaList(BaseModel):
    items: list[KeptMediaInfo]


class DuplicateGroupsPage(BaseModel):
    # Quantos grupos há, em todas as páginas.
    total: int
    # Já houve uma busca completa; antes dela não há grupo nenhum.
    searched: bool
    # A última busca comparou a entrada com a Biblioteca.
    library_compared: bool
    # A faixa da última busca e quando ela terminou; vazios antes da primeira busca e na rodada
    # gravada sem faixa. São as mesmas chaves da configuração (`duplicates.phash_limit` e
    # `duplicates.max_similarity`), para a tela comparar com a faixa de agora.
    searched_phash_limit: int | None
    searched_max_similarity: int | None
    searched_at: datetime | None
    groups: list[DuplicateGroupInfo]


def _fingerprint(items: Sequence[DuplicateMoveItem]) -> str:
    content = [item.model_dump(mode="json") for item in items]
    return hashlib.sha256(
        json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def build_preview(session: Session, config: AppConfig) -> DuplicateMovePreview:
    """Cada cópia marcada e presente na entrada, com a referência do grupo dela."""
    inbox = config.paths.inbox
    prefix = os.path.join(os.path.normpath(inbox), "")
    reference = aliased(DuplicateMember)
    rows = session.execute(
        select(DuplicateMember, InventoryItem, reference)
        .join(InventoryItem, InventoryItem.id == DuplicateMember.item_id)
        .join(
            reference,
            (reference.group_id == DuplicateMember.group_id) & (reference.role == REFERENCE),
        )
        .where(
            DuplicateMember.role == COPY,
            InventoryItem.missing.is_(False),
            InventoryItem.path.startswith(prefix, autoescape=True),
        )
        .order_by(InventoryItem.path)
    )
    items = [
        DuplicateMoveItem(
            item_id=item.id,
            path=item.path,
            relative_path=relative_to_inbox(item.path, inbox),
            media_kind=media_kind(item.path),
            has_sidecar=os.path.isfile(item.path + SIDECAR_SUFFIX),
            original_path=original.path,
            original_location="library" if original.location == LIBRARY else "inbox",
            kind="exact" if member.kind == EXACT else "perceptual",
            distance=member.distance,
            similarity=similarity_percent(member.kind, member.distance),
        )
        for member, item, original in rows
    ]
    return DuplicateMovePreview(items=items, fingerprint=_fingerprint(items))


def list_groups(
    session: Session, config: AppConfig, offset: int, limit: int
) -> DuplicateGroupsPage:
    """Os grupos em ordem de caminho da referência, `limit` por vez a partir de `offset`."""
    inbox = config.paths.inbox
    last_round = session.scalars(select(DuplicateRound)).first()
    reference = aliased(DuplicateMember)
    total = session.scalar(select(func.count()).select_from(DuplicateGroup)) or 0
    page = session.execute(
        select(DuplicateGroup.id, DuplicateGroup.key)
        .join(reference, (reference.group_id == DuplicateGroup.id) & (reference.role == REFERENCE))
        .order_by(reference.path)
        .offset(offset)
        .limit(limit)
    ).all()
    group_ids = [group_id for group_id, _ in page]
    members = session.scalars(
        select(DuplicateMember).where(DuplicateMember.group_id.in_(group_ids))
    ).all()
    items = {
        item.id: item
        for item in session.scalars(
            select(InventoryItem).where(
                InventoryItem.id.in_([m.item_id for m in members if m.item_id is not None])
            )
        )
    }
    library = {
        row.path: row
        for row in session.scalars(
            select(LibraryHash).where(
                LibraryHash.path.in_([m.path for m in members if m.item_id is None])
            )
        )
    }

    def describe(member: DuplicateMember) -> GroupMemberInfo:
        item = items.get(member.item_id) if member.item_id is not None else None
        cached = library.get(member.path)
        is_reference = member.role == REFERENCE
        duration_seconds = None
        if item is not None:
            size, width, height, taken_at = item.size, item.width, item.height, item.taken_at
            duration_seconds = item.duration_seconds
        elif cached is not None:
            size, width, height = cached.size, cached.width, cached.height
            taken_at = datetime.fromtimestamp(cached.mtime_ns / NANOSECONDS)
        else:
            size, width, height, taken_at = 0, None, None, None
        return GroupMemberInfo(
            item_id=member.item_id,
            path=member.path,
            relative_path=relative_to_inbox(member.path, inbox)
            if member.location == INBOX
            else member.path,
            location="library" if member.location == LIBRARY else "inbox",
            media_kind=media_kind(member.path),
            duration_seconds=duration_seconds,
            role=cast(Literal["reference", "copy", "protected"], member.role),
            width=width,
            height=height,
            size=size,
            taken_at=taken_at,
            has_sidecar=member.location == INBOX and os.path.isfile(member.path + SIDECAR_SUFFIX),
            similarity=None if is_reference else similarity_percent(member.kind, member.distance),
            match=None if is_reference else ("identical" if member.kind == EXACT else "similar"),
        )

    by_group: dict[int, list[DuplicateMember]] = {group_id: [] for group_id in group_ids}
    for member in members:
        by_group[member.group_id].append(member)
    groups = []
    for group_id, key in page:
        # A referência primeiro; as outras, em ordem de caminho.
        ordered = sorted(by_group[group_id], key=lambda m: (m.role != REFERENCE, m.path))
        groups.append(
            DuplicateGroupInfo(
                key=key,
                reference_locked=any(m.location == LIBRARY for m in ordered),
                members=[describe(member) for member in ordered],
            )
        )
    return DuplicateGroupsPage(
        total=total,
        searched=last_round is not None,
        library_compared=last_round is not None and last_round.library_compared,
        searched_phash_limit=last_round.phash_limit if last_round else None,
        searched_max_similarity=last_round.max_similarity if last_round else None,
        searched_at=last_round.finished_at if last_round else None,
        groups=groups,
    )


class CopiesChanged(LookupError):
    """Alguma mídia pedida já não é cópia marcada de um grupo."""


class NothingKept(LookupError):
    """Nenhuma das mídias pedidas está mantida."""


def keep_copies(database: StateDatabase, item_ids: Sequence[int]) -> None:
    """Grava a decisão de manter cada cópia, com o hash de conteúdo de agora: ela vira mídia
    protegida no grupo, e o grupo sem cópia que possa sair deixa de existir. É uma decisão no
    banco, sem mexer em arquivo, e entra no diário como uma execução (`keep_duplicates`) que o
    Histórico desfaz inteira."""
    if not item_ids:
        return
    with database.session() as session:
        copies = set(
            session.scalars(
                select(DuplicateMember.item_id).where(
                    DuplicateMember.item_id.in_(item_ids), DuplicateMember.role == COPY
                )
            )
        )
        if copies != set(item_ids):
            raise CopiesChanged
        hashes = {
            item_id: content_hash
            for item_id, content_hash in session.execute(
                select(InventoryItem.id, InventoryItem.content_hash).where(
                    InventoryItem.id.in_(item_ids)
                )
            )
        }
        existing = {
            kept.item_id: kept
            for kept in session.scalars(
                select(KeptDuplicate).where(KeptDuplicate.item_id.in_(item_ids))
            )
        }
        for item_id in item_ids:
            content_hash = hashes.get(item_id)
            if content_hash is None:
                continue
            if item_id in existing:
                existing[item_id].content_hash = content_hash
            else:
                session.add(KeptDuplicate(item_id=item_id, content_hash=content_hash))
        session.execute(
            update(DuplicateMember)
            .where(DuplicateMember.item_id.in_(item_ids), DuplicateMember.role == COPY)
            .values(role=PROTECTED)
        )
        prune_groups(session)
        paths = list(
            session.scalars(
                select(InventoryItem.path)
                .where(InventoryItem.id.in_(item_ids))
                .order_by(InventoryItem.path)
            )
        )
        session.commit()
    journal = Journal(database)
    run_id = journal.begin_run("keep_duplicates")
    for path in paths:
        journal.record_keep(run_id, path)
    journal.finish_run(run_id, "done")


def forget_kept(database: StateDatabase, item_ids: Sequence[int]) -> list[str]:
    """Apaga a decisão de manter e devolve os caminhos das mídias: elas voltam a ser candidatas a
    duplicata."""
    with database.session() as session:
        paths = list(
            session.scalars(
                select(InventoryItem.path)
                .join(KeptDuplicate, KeptDuplicate.item_id == InventoryItem.id)
                .where(KeptDuplicate.item_id.in_(item_ids))
            )
        )
        result = session.execute(delete(KeptDuplicate).where(KeptDuplicate.item_id.in_(item_ids)))
        if not cast(CursorResult[Any], result).rowcount:
            raise NothingKept
        session.commit()
        return paths


def list_kept(session: Session, config: AppConfig) -> KeptMediaList:
    """As mídias da entrada mantidas cuja decisão ainda vale (o conteúdo é o de quando a pessoa
    decidiu), em ordem de caminho. A lista sai do `KeptDuplicate`: o papel `protected` vale também
    para a mídia da Biblioteca."""
    inbox = config.paths.inbox
    prefix = os.path.join(os.path.normpath(inbox), "")
    rows = session.execute(
        select(InventoryItem.id, InventoryItem.path)
        .join(KeptDuplicate, KeptDuplicate.item_id == InventoryItem.id)
        .where(
            InventoryItem.content_hash == KeptDuplicate.content_hash,
            InventoryItem.missing.is_(False),
            InventoryItem.path.startswith(prefix, autoescape=True),
        )
        .order_by(InventoryItem.path)
    )
    return KeptMediaList(
        items=[
            KeptMediaInfo(
                item_id=item_id,
                path=path,
                relative_path=relative_to_inbox(path, inbox),
                media_kind=media_kind(path),
            )
            for item_id, path in rows
        ]
    )


def make_move_work(
    database: StateDatabase,
    run_id: int,
    selected: Sequence[DuplicateMoveItem],
) -> Work:
    """O trabalho da execução: leva cada mídia marcada, com o sidecar, para a lixeira pelo diário.
    A cópia que ficou desmarcada segue como cópia do grupo. A parada vale depois do arquivo em
    curso."""
    journal = Journal(database)

    def work(context: JobContext) -> None:
        done = 0
        try:
            for item in selected:
                if context.stop_requested:
                    journal.finish_run(run_id, "stopped")
                    return
                result = send_to_trash(journal, run_id, item.path, item.relative_path)
                if result.status == "done":
                    mark_moved(database, item.item_id)
                done += 1
                context.advance(done)
            journal.finish_run(run_id, "done")
        except Exception:
            journal.finish_run(run_id, "failed")
            raise

    return work
