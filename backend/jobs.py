"""Executor de trabalho em segundo plano (D7): um por vez, numa fila em memória, com o estado de
cada trabalho no banco."""

import logging
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, cast

from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.orm import Mapped, mapped_column

from .state import Base, StateDatabase, UtcDateTime, utc_now

logger = logging.getLogger(__name__)

JobKind = Literal[
    "classification",
    "level_zero",
    "level_two",
    "level_zero_tag",
    "evaluation",
    "discovery_eval",
    "inventory",
    "hd_inventory",
    "find_duplicates",
    "move_duplicates",
    "cleanup_signals",
    "cleanup",
    "apply",
    "undo",
    "restore",
    "empty_trash",
]
JobStatus = Literal["queued", "running", "stopped", "interrupted", "done", "failed"]

SHUTDOWN_WAIT_SECONDS = 3.0
# O tempo restante só aparece depois deste tanto de itens feitos na execução atual.
MIN_ITEMS_FOR_ESTIMATE = 3
# Quantas tarefas terminadas a lista da sessão guarda.
RECENT_LIMIT = 20
PREVIEW_CHANGED_REASON = "A prévia mudou: abra a tela e confirme de novo."


class Job(Base):
    __tablename__ = "job"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str]
    # O registro a que o trabalho se refere (a rodada da avaliação, a execução do diário); o
    # inventário não tem um.
    subject_id: Mapped[int | None]
    status: Mapped[str]
    done: Mapped[int]
    total: Mapped[int]
    # A fase em curso, nos trabalhos que têm mais de uma; `done` e `total` contam a fase.
    phase: Mapped[str | None]
    error: Mapped[str | None]
    # Por que o trabalho parou sozinho (um limite, um horário); vazio quando a pessoa o parou.
    stop_reason: Mapped[str | None]
    # O que o trabalho avisa e não o impede de terminar (um sinal que ficou de fora).
    notice: Mapped[str | None]
    started_at: Mapped[datetime] = mapped_column(UtcDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class JobInfo(BaseModel):
    # O id do registro no banco; vazio na tarefa que espera na fila e na que terminou sem começar.
    id: int | None
    # O id da tarefa no executor, único enquanto o app está aberto: é por ele que a fila e a
    # lista da sessão identificam cada tarefa. Vazio nas leituras direto do banco.
    queue_id: int | None
    kind: JobKind
    subject_id: int | None
    status: JobStatus
    done: int
    # Vazio enquanto a tarefa espera na fila: o total só se conhece quando ela começa.
    total: int | None
    phase: str | None
    # Por que a tarefa falhou ou não pôde começar.
    error: str | None
    # Por que a tarefa parou sozinha (um limite, um horário) ou terminou sem ter o que fazer.
    stop_reason: str | None
    # O aviso de um sinal que ficou de fora e não impediu a tarefa de terminar.
    notice: str | None
    # Na fila, o momento do pedido.
    started_at: datetime
    finished_at: datetime | None
    # A média por item da execução atual e o que falta ao ritmo dela; vazios até o terceiro item.
    seconds_per_item: float | None
    seconds_remaining: float | None


class JobsOverview(BaseModel):
    """A visão de todas as tarefas: a que roda, a fila na ordem e as últimas que terminaram."""

    running: JobInfo | None
    queued: list[JobInfo]
    recent: list[JobInfo]


class JobNotStarted(Exception):
    """A tarefa não começa e termina com o motivo, que o painel mostra."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class NothingToDo(JobNotStarted):
    """Quando a tarefa começa, já não há o que fazer: ela termina concluída com o motivo."""


class PreviewChanged(JobNotStarted):
    """A prévia que a pessoa confirmou já não vale. `response` é o corpo da 409 que a chamada
    direta devolve, com a prévia nova."""

    def __init__(self, response: BaseModel) -> None:
        super().__init__(PREVIEW_CHANGED_REASON)
        self.response = response


class Pace:
    """O ritmo da execução atual: quando ela começou e quantos itens já estavam feitos. Uma
    retomada e uma fase nova recomeçam a média."""

    def __init__(self, clock: Callable[[], float], done: int) -> None:
        self._clock = clock
        self._baseline = (done, clock())

    def reset(self, done: int) -> None:
        self._baseline = (done, self._clock())

    def estimate(self, done: int, total: int) -> tuple[float | None, float | None]:
        """(segundos por item, segundos que faltam): a média dos itens feitos nesta execução vezes o
        que falta."""
        start_done, start_time = self._baseline
        items = done - start_done
        if items < MIN_ITEMS_FOR_ESTIMATE:
            return None, None
        per_item = (self._clock() - start_time) / items
        return per_item, per_item * max(total - done, 0)


def info_of(job: Job, *, queue_id: int | None = None, pace: Pace | None = None) -> JobInfo:
    """O estado de um registro do banco; com o `Pace`, o trabalho em curso leva o tempo restante."""
    per_item, remaining = (None, None)
    if pace is not None and job.status == "running":
        per_item, remaining = pace.estimate(job.done, job.total)
    return JobInfo(
        id=job.id,
        queue_id=queue_id,
        kind=cast(JobKind, job.kind),
        subject_id=job.subject_id,
        status=cast(JobStatus, job.status),
        done=job.done,
        total=job.total,
        phase=job.phase,
        error=job.error,
        stop_reason=job.stop_reason,
        notice=job.notice,
        started_at=job.started_at,
        finished_at=job.finished_at,
        seconds_per_item=per_item,
        seconds_remaining=remaining,
    )


class JobContext:
    """O que o trabalho enxerga do executor: o pedido de parada, a fase, o contador de feitos e a
    parada por conta própria."""

    def __init__(
        self, database: StateDatabase, job_id: int, stop: threading.Event, pace: Pace
    ) -> None:
        self._database = database
        self._job_id = job_id
        self._stop = stop
        self._pace = pace

    @property
    def stop_requested(self) -> bool:
        return self._stop.is_set()

    def begin_phase(self, phase: str, *, done: int, total: int) -> None:
        """Começa uma fase: o nome e o contador (`done` de `total`) passam a ser os dela, e a média
        de tempo por item recomeça."""
        with self._database.session() as session:
            session.execute(
                update(Job)
                .where(Job.id == self._job_id)
                .values(phase=phase, done=done, total=total)
            )
            session.commit()
        self._pace.reset(done)

    def stop(self, reason: str) -> None:
        """O trabalho para por conta própria, com o motivo que a tela mostra. O trabalho termina
        como `stopped` e sai do laço em seguida."""
        with self._database.session() as session:
            session.execute(update(Job).where(Job.id == self._job_id).values(stop_reason=reason))
            session.commit()
        self._stop.set()

    def note(self, notice: str) -> None:
        """Grava o aviso da tarefa: o que ficou de fora sem impedir que ela termine."""
        with self._database.session() as session:
            session.execute(update(Job).where(Job.id == self._job_id).values(notice=notice))
            session.commit()

    def advance(self, done: int) -> None:
        """Grava o contador de feitos."""
        with self._database.session() as session:
            session.execute(update(Job).where(Job.id == self._job_id).values(done=done))
            session.commit()


Work = Callable[[JobContext], None]


@dataclass(frozen=True)
class Prepared:
    """O que a tarefa decide quando chega a sua vez: o total da unidade inteira (inclusive o que já
    estava feito numa retomada; com fases, o da primeira), o trabalho e o registro a que ele se
    refere."""

    total: int
    work: Work
    subject_id: int | None = None
    done: int = 0
    phase: str | None = None


# Roda quando a tarefa chega à frente da fila: lê o estado de então, confere a prévia e devolve o
# trabalho. `NothingToDo` e `PreviewChanged` terminam a tarefa sem trabalho nenhum.
Prepare = Callable[[], Prepared]


@dataclass(frozen=True)
class _Entry:
    queue_id: int
    kind: JobKind
    prepare: Prepare
    subject_id: int | None
    dedupe_key: str | None
    requested_at: datetime


def _message(error: Exception) -> str:
    """O texto de uma falha; o `detail` de uma HTTPException é o motivo que a rota daria."""
    return str(getattr(error, "detail", None) or error) or type(error).__name__


class JobRunner:
    """Um trabalho por vez, numa thread do servidor, e uma fila em memória para os que chegam com
    outro em andamento. O trabalho confere `stop_requested` entre uma unidade e outra e grava cada
    resultado assim que ele sai: parar e retomar continua de onde parou."""

    def __init__(self, database: StateDatabase, *, clock: Callable[[], float] = time.monotonic):
        self._database = database
        self._clock = clock
        self._lock = threading.Lock()
        self._idle = threading.Condition(self._lock)
        self._thread: threading.Thread | None = None
        # Há uma tarefa preparando ou rodando; só `_advance` a desliga, com a fila vazia.
        self._busy = False
        # A thread de um trabalho está viva.
        self._active = False
        self._stop = threading.Event()
        self._pace: Pace | None = None
        # O (id no banco, id na fila) do trabalho que roda.
        self._running: tuple[int, int] | None = None
        self._queue: deque[_Entry] = deque()
        self._recent: deque[JobInfo] = deque(maxlen=RECENT_LIMIT)
        self._next_queue_id = 1

    def mark_interrupted(self) -> None:
        """O trabalho que estava `running` quando o app morreu vira `interrupted`."""
        with self._database.session() as session:
            session.execute(
                update(Job)
                .where(Job.status == "running")
                .values(status="interrupted", finished_at=utc_now())
            )
            session.commit()

    def current(self) -> Job | None:
        with self._database.session() as session:
            return session.scalars(select(Job).where(Job.status == "running")).first()

    def describe(self, job: Job) -> JobInfo:
        """O estado de um registro do banco, com o tempo restante quando ele é o que roda."""
        with self._lock:
            running = self._running
            pace = self._pace
        if running is None or running[0] != job.id:
            return info_of(job)
        return info_of(job, queue_id=running[1], pace=pace)

    def overview(self) -> JobsOverview:
        with self._lock:
            queued = [self._queued_info(entry) for entry in self._queue]
            recent = list(self._recent)
            running = self._running
            pace = self._pace
        info: JobInfo | None = None
        if running is not None:
            with self._database.session() as session:
                job = session.get(Job, running[0])
                if job is not None and job.status == "running":
                    info = info_of(job, queue_id=running[1], pace=pace)
        return JobsOverview(running=info, queued=queued, recent=recent)

    def is_queued(self, kind: JobKind, subject_id: int) -> bool:
        """Há na fila uma tarefa deste tipo sobre este assunto, ainda sem começar."""
        with self._lock:
            return any(
                entry.kind == kind and entry.subject_id == subject_id for entry in self._queue
            )

    def submit(
        self,
        kind: JobKind,
        prepare: Prepare,
        *,
        subject_id: int | None = None,
        dedupe_key: str | None = None,
    ) -> JobInfo:
        """Pede um trabalho. Sem nada à frente ele começa já, e o que `prepare` recusar volta a quem
        pediu; com outro em andamento, a tarefa entra na fila e `prepare` roda na vez dela. Com
        `dedupe_key`, uma tarefa igual que ainda espera na fila é a que volta."""
        with self._lock:
            if dedupe_key is not None:
                for waiting in self._queue:
                    if waiting.kind == kind and waiting.dedupe_key == dedupe_key:
                        return self._queued_info(waiting)
            entry = _Entry(self._next_queue_id, kind, prepare, subject_id, dedupe_key, utc_now())
            self._next_queue_id += 1
            if self._busy:
                self._queue.append(entry)
                return self._queued_info(entry)
            self._busy = True
        try:
            prepared = prepare()
        except NothingToDo as nothing:
            info = self._ended(entry, "done", stop_reason=nothing.reason)
            self._advance()
            return info
        except Exception:
            self._advance()
            raise
        return self._launch(entry, prepared)

    def remove_queued(self, queue_id: int) -> bool:
        """Tira uma tarefa da fila. `False` quando ela já não está lá (começou ou saiu)."""
        with self._lock:
            for entry in self._queue:
                if entry.queue_id == queue_id:
                    self._queue.remove(entry)
                    return True
        return False

    def discard_queue(self) -> None:
        with self._lock:
            self._queue.clear()

    def _queued_info(self, entry: _Entry) -> JobInfo:
        return JobInfo(
            id=None,
            queue_id=entry.queue_id,
            kind=entry.kind,
            subject_id=entry.subject_id,
            status="queued",
            done=0,
            total=None,
            phase=None,
            error=None,
            stop_reason=None,
            notice=None,
            started_at=entry.requested_at,
            finished_at=None,
            seconds_per_item=None,
            seconds_remaining=None,
        )

    def _ended(
        self,
        entry: _Entry,
        status: JobStatus,
        *,
        error: str | None = None,
        stop_reason: str | None = None,
    ) -> JobInfo:
        """Registra na lista da sessão a tarefa que terminou sem ter começado."""
        info = self._queued_info(entry).model_copy(
            update={
                "status": status,
                "error": error,
                "stop_reason": stop_reason,
                "finished_at": utc_now(),
            }
        )
        with self._lock:
            self._recent.appendleft(info)
        logger.info(
            "Tarefa %s (%s) terminou sem começar: %s%s",
            entry.queue_id,
            entry.kind,
            status,
            f", {error or stop_reason}" if error or stop_reason else "",
        )
        return info

    def _launch(self, entry: _Entry, prepared: Prepared) -> JobInfo:
        """Cria o registro e roda o trabalho numa thread."""
        with self._database.session() as session:
            job = Job(
                kind=entry.kind,
                subject_id=prepared.subject_id,
                status="running",
                done=prepared.done,
                total=prepared.total,
                phase=prepared.phase,
                started_at=utc_now(),
            )
            session.add(job)
            session.commit()
            job_id = job.id
            info = info_of(job, queue_id=entry.queue_id)
        logger.info(
            "Tarefa %s (%s) começou: total %s, já feitos %s",
            entry.queue_id,
            entry.kind,
            prepared.total,
            prepared.done,
        )
        stop = threading.Event()
        pace = Pace(self._clock, prepared.done)
        thread = threading.Thread(
            target=self._run, args=(job_id, entry, prepared.work, stop, pace), daemon=True
        )
        with self._lock:
            self._stop = stop
            self._pace = pace
            self._running = (job_id, entry.queue_id)
            self._active = True
            self._thread = thread
        thread.start()
        return info

    def _advance(self) -> None:
        """Passa a vez: começa a próxima tarefa da fila e, sem ela, deixa o executor ocioso. A que
        não pode começar termina com o motivo e a seguinte tem a vez."""
        while True:
            with self._lock:
                if not self._queue:
                    self._busy = False
                    self._idle.notify_all()
                    return
                entry = self._queue.popleft()
            try:
                prepared = entry.prepare()
            except NothingToDo as nothing:
                self._ended(entry, "done", stop_reason=nothing.reason)
            except JobNotStarted as refused:
                self._ended(entry, "failed", error=refused.reason)
            except Exception as error:
                logger.exception("A tarefa %s não pôde começar", entry.queue_id)
                self._ended(entry, "failed", error=_message(error))
            else:
                try:
                    self._launch(entry, prepared)
                except Exception as error:
                    logger.exception("A tarefa %s não pôde começar", entry.queue_id)
                    self._ended(entry, "failed", error=_message(error))
                else:
                    return

    def _run(
        self, job_id: int, entry: _Entry, work: Work, stop: threading.Event, pace: Pace
    ) -> None:
        error: str | None = None
        try:
            work(JobContext(self._database, job_id, stop, pace))
        except Exception as exception:
            logger.exception("O trabalho %s falhou", job_id)
            error = str(exception) or type(exception).__name__
        finally:
            self._finish(job_id, entry, stop, error)
            self._advance()

    def _finish(self, job_id: int, entry: _Entry, stop: threading.Event, error: str | None) -> None:
        info: JobInfo | None = None
        with self._database.session() as session:
            job = session.get(Job, job_id)
            if job is not None:
                if error is not None:
                    job.status = "failed"
                    job.error = error
                elif job.stop_reason is not None or (stop.is_set() and job.done < job.total):
                    job.status = "stopped"
                else:
                    job.status = "done"
                finished_at = job.finished_at = utc_now()
                session.commit()
                info = info_of(job, queue_id=entry.queue_id)
                seconds = (finished_at - job.started_at).total_seconds()
                logger.info(
                    "Tarefa %s (%s) terminou como %s: %s de %s em %.1f s%s",
                    entry.queue_id,
                    job.kind,
                    job.status,
                    job.done,
                    job.total,
                    seconds,
                    f", erro: {job.error}" if job.error else "",
                )
        # O trabalho só deixa de estar ativo com o estado final já no banco.
        with self._lock:
            self._active = False
            self._running = None
            self._pace = None
            if info is not None:
                self._recent.appendleft(info)

    def is_running(self) -> bool:
        with self._lock:
            return self._active

    def has_work(self) -> bool:
        """Há tarefa rodando ou esperando na fila."""
        with self._lock:
            return self._busy

    def request_stop(self) -> bool:
        """Pede a parada, que vale depois da unidade em curso. `False` sem trabalho rodando."""
        with self._lock:
            if not self._active:
                return False
            self._stop.set()
            return True

    def wait(self, timeout: float | None = None) -> None:
        """Espera o executor ficar ocioso: o trabalho em curso e a fila terminaram."""
        with self._idle:
            self._idle.wait_for(lambda: not self._busy, timeout)

    def shutdown(self) -> None:
        """Descarta a fila, pede a parada e espera um pouco; o que não terminou fica `running` e
        vira `interrupted` na próxima abertura."""
        self.discard_queue()
        if self.request_stop():
            self.wait(SHUTDOWN_WAIT_SECONDS)
