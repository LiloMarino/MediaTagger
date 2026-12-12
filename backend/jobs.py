"""Executor de trabalho em segundo plano (D7): um por vez, com o estado no banco."""

import logging
import threading
from collections.abc import Callable
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select, update
from sqlalchemy.orm import Mapped, mapped_column

from .state import Base, StateDatabase, UtcDateTime, utc_now

logger = logging.getLogger(__name__)

JobKind = Literal[
    "classification",
    "evaluation",
    "inventory",
    "move_duplicates",
    "apply",
    "undo",
    "restore",
    "empty_trash",
]
JobStatus = Literal["running", "stopped", "interrupted", "done", "failed"]

KIND_LABELS: dict[str, str] = {
    "classification": "classificação",
    "evaluation": "avaliação",
    "inventory": "inventário",
    "move_duplicates": "mover duplicatas",
    "apply": "aplicar a revisão",
    "undo": "desfazer",
    "restore": "restaurar da lixeira",
    "empty_trash": "esvaziar a lixeira",
}
SHUTDOWN_WAIT_SECONDS = 3.0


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
    started_at: Mapped[datetime] = mapped_column(UtcDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class JobInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: JobKind
    subject_id: int | None
    status: JobStatus
    done: int
    total: int
    phase: str | None
    error: str | None
    stop_reason: str | None
    started_at: datetime
    finished_at: datetime | None


class JobBusyError(Exception):
    """Já há um trabalho rodando; a mensagem é o motivo que a tela mostra."""

    def __init__(self, job: Job) -> None:
        kind = KIND_LABELS.get(job.kind, job.kind)
        super().__init__(
            f"Já há um trabalho em andamento ({kind}, {job.done} de {job.total}). "
            "Espere ele terminar ou pare-o."
        )


class JobContext:
    """O que o trabalho enxerga do executor: o pedido de parada, a fase, o contador de feitos e a
    parada por conta própria."""

    def __init__(self, database: StateDatabase, job_id: int, stop: threading.Event) -> None:
        self._database = database
        self._job_id = job_id
        self._stop = stop

    @property
    def stop_requested(self) -> bool:
        return self._stop.is_set()

    def begin_phase(self, phase: str, *, done: int, total: int) -> None:
        """Começa uma fase: o nome e o contador (`done` de `total`) passam a ser os dela."""
        with self._database.session() as session:
            session.execute(
                update(Job)
                .where(Job.id == self._job_id)
                .values(phase=phase, done=done, total=total)
            )
            session.commit()

    def stop(self, reason: str) -> None:
        """O trabalho para por conta própria, com o motivo que a tela mostra. O trabalho termina
        como `stopped` e sai do laço em seguida."""
        with self._database.session() as session:
            session.execute(update(Job).where(Job.id == self._job_id).values(stop_reason=reason))
            session.commit()
        self._stop.set()

    def advance(self, done: int) -> None:
        """Grava o contador de feitos."""
        with self._database.session() as session:
            session.execute(update(Job).where(Job.id == self._job_id).values(done=done))
            session.commit()


Work = Callable[[JobContext], None]


class JobRunner:
    """Um trabalho por vez, numa thread do servidor. O trabalho confere `stop_requested` entre uma
    unidade e outra e grava cada resultado assim que ele sai: parar e retomar continua de onde
    parou."""

    def __init__(self, database: StateDatabase) -> None:
        self._database = database
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._active = False
        self._stop = threading.Event()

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

    def ensure_idle(self) -> None:
        job = self.current()
        if job is not None:
            raise JobBusyError(job)

    def start(
        self,
        kind: JobKind,
        subject_id: int | None,
        *,
        done: int,
        total: int,
        work: Work,
        phase: str | None = None,
    ) -> JobInfo:
        """Cria o registro e roda `work` numa thread. `done` e `total` contam a unidade inteira,
        inclusive o que já estava feito numa retomada; num trabalho com fases, contam a primeira."""
        with self._lock:
            self.ensure_idle()
            with self._database.session() as session:
                job = Job(
                    kind=kind,
                    subject_id=subject_id,
                    status="running",
                    done=done,
                    total=total,
                    phase=phase,
                    started_at=utc_now(),
                )
                session.add(job)
                session.commit()
                info = JobInfo.model_validate(job)
            self._stop = threading.Event()
            self._active = True
            self._thread = threading.Thread(
                target=self._run, args=(info.id, work, self._stop), daemon=True
            )
            self._thread.start()
        return info

    def _run(self, job_id: int, work: Work, stop: threading.Event) -> None:
        error: str | None = None
        try:
            work(JobContext(self._database, job_id, stop))
        except Exception as exception:
            logger.exception("O trabalho %s falhou", job_id)
            error = str(exception) or type(exception).__name__
        finally:
            self._finish(job_id, stop, error)

    def _finish(self, job_id: int, stop: threading.Event, error: str | None) -> None:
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
                job.finished_at = utc_now()
                session.commit()
        # O trabalho só deixa de estar ativo com o estado final já no banco.
        with self._lock:
            self._active = False

    def is_running(self) -> bool:
        with self._lock:
            return self._active

    def request_stop(self) -> bool:
        """Pede a parada, que vale depois da unidade em curso. `False` sem trabalho rodando."""
        with self._lock:
            if not self._active:
                return False
            self._stop.set()
            return True

    def wait(self, timeout: float | None = None) -> None:
        thread = self._thread
        if thread is not None:
            thread.join(timeout)

    def shutdown(self) -> None:
        """Pede a parada e espera um pouco; o que não terminou fica `running` e vira
        `interrupted` na próxima abertura."""
        if self.request_stop():
            self.wait(SHUTDOWN_WAIT_SECONDS)
