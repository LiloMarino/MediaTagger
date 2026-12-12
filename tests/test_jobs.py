import queue
import threading
from collections.abc import Iterator

import pytest
from pydantic import BaseModel

from backend.jobs import (
    PREVIEW_CHANGED_REASON,
    Job,
    JobContext,
    JobInfo,
    JobKind,
    JobRunner,
    NothingToDo,
    Prepared,
    PreviewChanged,
)
from backend.state import StateDatabase, utc_now
from helpers import blocked_until, start_job


@pytest.fixture
def database(app_dirs) -> Iterator[StateDatabase]:
    state = StateDatabase()
    state.open()
    yield state
    state.close()


@pytest.fixture
def runner(database: StateDatabase) -> JobRunner:
    return JobRunner(database)


def job_row(database: StateDatabase, job_id: int | None) -> Job:
    assert job_id is not None
    with database.session() as session:
        job = session.get(Job, job_id)
        assert job is not None
        return job


def test_a_job_runs_to_the_end_and_ends_as_done(runner: JobRunner, database: StateDatabase) -> None:
    def work(context: JobContext) -> None:
        for done in range(1, 4):
            context.advance(done)

    info = start_job(runner, "evaluation", 7, done=0, total=3, work=work)
    runner.wait(5)

    job = job_row(database, info.id)
    assert (job.kind, job.subject_id, job.status) == ("evaluation", 7, "done")
    assert (job.done, job.total) == (3, 3)
    assert job.finished_at is not None
    assert runner.current() is None
    assert not runner.is_running()


class Changed(BaseModel):
    """O corpo da 409 de uma prévia que mudou."""


def hold(runner: JobRunner, kind: JobKind = "evaluation") -> threading.Event:
    """Põe um trabalho a rodar até o teste liberar."""
    release = threading.Event()
    start_job(runner, kind, 1, done=0, total=1, work=blocked_until(release))
    return release


def test_a_second_job_waits_in_the_queue_and_starts_by_itself_when_the_first_ends(
    runner: JobRunner, database: StateDatabase
) -> None:
    order: list[int] = []
    release = hold(runner)

    queued = start_job(
        runner, "classification", 2, done=0, total=5, work=lambda context: order.append(2)
    )
    third = start_job(runner, "inventory", 3, done=0, total=5, work=lambda context: order.append(3))

    assert (queued.status, queued.id, queued.total) == ("queued", None, None)
    assert queued.queue_id is not None and queued.queue_id != third.queue_id
    overview = runner.overview()
    assert overview.running is not None and overview.running.status == "running"
    assert [job.kind for job in overview.queued] == ["classification", "inventory"]
    assert runner.has_work()

    release.set()
    runner.wait(5)

    # Uma por vez, na ordem em que foram pedidas.
    assert order == [2, 3]
    assert not runner.has_work()
    overview = runner.overview()
    assert (overview.running, overview.queued) == (None, [])
    assert [job.status for job in overview.recent] == ["done", "done", "done"]
    assert overview.recent[0].queue_id == third.queue_id
    assert job_row(database, overview.recent[0].id).kind == "inventory"


def test_a_task_taken_out_of_the_queue_never_runs(runner: JobRunner) -> None:
    ran: list[str] = []
    release = hold(runner)
    queued = start_job(
        runner, "classification", None, done=0, total=1, work=lambda context: ran.append("x")
    )

    assert runner.remove_queued(queued.queue_id or 0) is True
    assert runner.remove_queued(queued.queue_id or 0) is False
    release.set()
    runner.wait(5)

    assert ran == []
    assert runner.overview().queued == []


def test_the_plan_is_made_when_the_task_starts_not_when_it_is_asked(runner: JobRunner) -> None:
    release = hold(runner)
    seen: list[str] = []
    state = {"files": 1}

    def prepare() -> Prepared:
        seen.append(f"{state['files']} arquivo(s)")
        return Prepared(total=state["files"], work=lambda context: None)

    runner.submit("inventory", prepare)
    assert seen == []
    state["files"] = 5
    release.set()
    runner.wait(5)

    assert seen == ["5 arquivo(s)"]


def test_a_task_with_nothing_to_do_ends_done_with_the_reason_and_the_next_one_runs(
    runner: JobRunner,
) -> None:
    ran: list[str] = []
    release = hold(runner)

    def nothing() -> Prepared:
        raise NothingToDo("Nenhuma foto espera resposta.")

    runner.submit("classification", nothing)
    start_job(runner, "inventory", None, done=0, total=1, work=lambda context: ran.append("x"))
    release.set()
    runner.wait(5)

    assert ran == ["x"]
    ended = [job for job in runner.overview().recent if job.kind == "classification"]
    assert (ended[0].status, ended[0].stop_reason, ended[0].id) == (
        "done",
        "Nenhuma foto espera resposta.",
        None,
    )


def test_a_queued_task_whose_preview_changed_ends_failed_with_the_reason(
    runner: JobRunner, database: StateDatabase
) -> None:
    release = hold(runner)

    def stale() -> Prepared:
        raise PreviewChanged(Changed())

    runner.submit("apply", stale)
    release.set()
    runner.wait(5)

    ended = runner.overview().recent[0]
    assert (ended.kind, ended.status, ended.error) == ("apply", "failed", PREVIEW_CHANGED_REASON)
    # Sem trabalho, sem registro no banco.
    with database.session() as session:
        assert [job.kind for job in session.query(Job)] == ["evaluation"]


def test_a_refusal_with_the_executor_idle_goes_back_to_the_caller_and_frees_it(
    runner: JobRunner,
) -> None:
    def stale() -> Prepared:
        raise PreviewChanged(Changed())

    with pytest.raises(PreviewChanged):
        runner.submit("apply", stale)

    assert not runner.has_work()
    info = start_job(runner, "evaluation", 1, done=0, total=1, work=lambda context: None)
    assert info.status == "running"
    runner.wait(5)


def test_a_task_that_crashes_when_it_starts_ends_failed_and_the_queue_goes_on(
    runner: JobRunner,
) -> None:
    ran: list[str] = []
    release = hold(runner)

    def broken() -> Prepared:
        raise RuntimeError("o banco do digiKam sumiu")

    runner.submit("classification", broken)
    start_job(runner, "inventory", None, done=0, total=1, work=lambda context: ran.append("x"))
    release.set()
    runner.wait(5)

    assert ran == ["x"]
    failed = [job for job in runner.overview().recent if job.kind == "classification"]
    assert (failed[0].status, failed[0].error) == ("failed", "o banco do digiKam sumiu")


def test_a_task_equal_to_one_waiting_in_the_queue_is_the_same_task(runner: JobRunner) -> None:
    release = hold(runner)
    prepared = Prepared(total=1, work=lambda context: None)

    first = runner.submit("inventory", lambda: prepared, dedupe_key="inventory")
    again = runner.submit("inventory", lambda: prepared, dedupe_key="inventory")
    other_kind = runner.submit("move_duplicates", lambda: prepared, dedupe_key="inventory")

    assert again.queue_id == first.queue_id
    assert other_kind.queue_id != first.queue_id
    assert len(runner.overview().queued) == 2
    release.set()
    runner.wait(5)


def test_the_same_kind_asked_while_it_runs_goes_to_the_queue(runner: JobRunner) -> None:
    release = threading.Event()
    prepared = Prepared(total=1, work=blocked_until(release))
    running = runner.submit("inventory", lambda: prepared, dedupe_key="inventory")

    waiting = runner.submit("inventory", lambda: prepared, dedupe_key="inventory")

    assert (running.status, waiting.status) == ("running", "queued")
    release.set()
    runner.wait(5)


def test_discarding_the_queue_keeps_the_running_task_and_drops_the_waiting_ones(
    runner: JobRunner,
) -> None:
    ran: list[str] = []
    release = hold(runner)
    start_job(runner, "inventory", None, done=0, total=1, work=lambda context: ran.append("x"))

    runner.discard_queue()
    assert runner.request_stop() is True
    release.set()
    runner.wait(5)

    assert ran == []
    assert not runner.has_work()


class Stopwatch:
    """O relógio do teste: só anda quando o teste manda."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_the_time_left_appears_after_three_items_and_is_the_average_times_what_is_left(
    database: StateDatabase,
) -> None:
    watch = Stopwatch()
    runner = JobRunner(database, clock=watch)
    gates: queue.Queue[None] = queue.Queue()
    reported: queue.Queue[int] = queue.Queue()

    def work(context: JobContext) -> None:
        for done in range(1, 6):
            gates.get(timeout=5)
            watch.now += 3.0
            context.advance(done)
            reported.put(done)

    start_job(runner, "classification", None, done=0, total=5, work=work)

    def after_item() -> JobInfo:
        gates.put(None)
        reported.get(timeout=5)
        running = runner.overview().running
        assert running is not None
        return running

    before = [after_item(), after_item()]
    third = after_item()
    fourth = after_item()

    assert [(job.seconds_per_item, job.seconds_remaining) for job in before] == [
        (None, None),
        (None, None),
    ]
    assert (third.seconds_per_item, third.seconds_remaining) == (3.0, 6.0)
    assert (fourth.seconds_per_item, fourth.seconds_remaining) == (3.0, 3.0)
    gates.put(None)
    runner.wait(5)


def test_a_resume_restarts_the_average_from_what_was_already_done(database: StateDatabase) -> None:
    watch = Stopwatch()
    runner = JobRunner(database, clock=watch)
    gates: queue.Queue[None] = queue.Queue()
    reported: queue.Queue[int] = queue.Queue()

    def work(context: JobContext) -> None:
        for done in range(3, 9):
            gates.get(timeout=5)
            # O primeiro item da retomada é lento; só a média desta execução conta.
            watch.now += 10.0 if done == 3 else 1.0
            context.advance(done)
            reported.put(done)

    start_job(runner, "classification", None, done=2, total=8, work=work)
    seen = []
    for _ in range(4):
        gates.put(None)
        reported.get(timeout=5)
        seen.append(runner.overview().running)

    assert [job and job.seconds_remaining for job in seen[:2]] == [None, None]
    third = seen[2]
    assert third is not None
    # Três itens da execução em 12 s: 4 s por item, e faltam 3 de 8.
    assert (third.seconds_per_item, third.seconds_remaining) == (4.0, 12.0)
    for _ in range(2):
        gates.put(None)
    runner.wait(5)


def test_a_new_phase_restarts_the_average(database: StateDatabase) -> None:
    watch = Stopwatch()
    runner = JobRunner(database, clock=watch)
    entered, release = threading.Event(), threading.Event()

    def work(context: JobContext) -> None:
        for done in range(1, 4):
            watch.now += 5.0
            context.advance(done)
        context.begin_phase("Segunda", done=0, total=10)
        watch.now += 5.0
        context.advance(1)
        entered.set()
        release.wait(5)

    start_job(runner, "inventory", None, done=0, total=3, work=work, phase="Primeira")
    assert entered.wait(5)

    running = runner.overview().running
    assert running is not None
    assert (running.seconds_per_item, running.seconds_remaining) == (None, None)
    release.set()
    runner.wait(5)


def test_a_finished_task_has_no_time_left(runner: JobRunner) -> None:
    start_job(runner, "evaluation", 1, done=0, total=1, work=lambda context: context.advance(1))
    runner.wait(5)

    finished = runner.overview().recent[0]
    assert (finished.seconds_per_item, finished.seconds_remaining) == (None, None)


def test_a_new_job_starts_once_the_previous_one_ended(runner: JobRunner) -> None:
    start_job(runner, "evaluation", 1, done=0, total=1, work=lambda context: None)
    runner.wait(5)

    info = start_job(runner, "evaluation", 2, done=0, total=1, work=lambda context: None)

    assert info.subject_id == 2
    runner.wait(5)


def test_stopping_ends_the_job_after_the_unit_in_progress(
    runner: JobRunner, database: StateDatabase
) -> None:
    in_unit = threading.Event()
    release = threading.Event()
    processed: list[int] = []

    def work(context: JobContext) -> None:
        for unit in range(5):
            if context.stop_requested:
                return
            in_unit.set()
            release.wait(5)
            processed.append(unit)
            context.advance(unit + 1)

    info = start_job(runner, "evaluation", 1, done=0, total=5, work=work)
    assert in_unit.wait(5)
    assert runner.request_stop() is True
    release.set()
    runner.wait(5)

    job = job_row(database, info.id)
    # A unidade em curso termina; a seguinte não começa.
    assert processed == [0]
    assert (job.status, job.done) == ("stopped", 1)


def test_requesting_a_stop_without_a_running_job_does_nothing(runner: JobRunner) -> None:
    assert runner.request_stop() is False


def test_a_job_that_raises_ends_as_failed_with_the_error(
    runner: JobRunner, database: StateDatabase
) -> None:
    def work(context: JobContext) -> None:
        raise RuntimeError("o disco sumiu")

    info = start_job(runner, "evaluation", 1, done=0, total=1, work=work)
    runner.wait(5)

    job = job_row(database, info.id)
    assert (job.status, job.error) == ("failed", "o disco sumiu")
    assert not runner.is_running()


def test_a_job_on_the_resume_counts_what_was_already_done(
    runner: JobRunner, database: StateDatabase
) -> None:
    info = start_job(
        runner, "evaluation", 1, done=3, total=5, work=lambda context: context.advance(5)
    )
    runner.wait(5)

    assert (job_row(database, info.id).done, job_row(database, info.id).total) == (5, 5)


def test_the_running_job_becomes_interrupted_when_the_app_opens(
    runner: JobRunner, database: StateDatabase
) -> None:
    with database.session() as session:
        for status in ("running", "done"):
            session.add(
                Job(
                    kind="evaluation",
                    subject_id=1,
                    status=status,
                    done=1,
                    total=2,
                    started_at=utc_now(),
                )
            )
        session.commit()

    runner.mark_interrupted()

    assert (job_row(database, 1).status, job_row(database, 2).status) == ("interrupted", "done")
    assert job_row(database, 1).finished_at is not None
    assert runner.current() is None


def test_a_job_without_phases_has_no_phase_and_a_phase_carries_its_own_counter(
    runner: JobRunner, database: StateDatabase
) -> None:
    def work(context: JobContext) -> None:
        context.begin_phase("Primeira", done=2, total=5)
        context.advance(3)
        context.begin_phase("Segunda", done=0, total=1)

    plain = start_job(runner, "evaluation", 1, done=0, total=1, work=lambda context: None)
    runner.wait(5)
    phased = start_job(runner, "inventory", None, done=0, total=5, work=work, phase="Primeira")
    runner.wait(5)

    assert plain.phase is None
    assert phased.phase == "Primeira"
    job = job_row(database, phased.id)
    assert (job.phase, job.done, job.total) == ("Segunda", 0, 1)


def test_a_job_that_stops_itself_ends_as_stopped_with_the_reason(
    runner: JobRunner, database: StateDatabase
) -> None:
    def work(context: JobContext) -> None:
        context.advance(1)
        context.stop("Chegou no limite.")

    info = start_job(runner, "classification", None, done=0, total=3, work=work)
    runner.wait(5)

    job = job_row(database, info.id)
    assert (job.status, job.done, job.stop_reason) == ("stopped", 1, "Chegou no limite.")


def test_a_job_stopped_by_the_user_has_no_stop_reason(
    runner: JobRunner, database: StateDatabase
) -> None:
    release = threading.Event()

    def work(context: JobContext) -> None:
        release.wait(5)

    info = start_job(runner, "classification", None, done=0, total=3, work=work)
    runner.request_stop()
    release.set()
    runner.wait(5)

    job = job_row(database, info.id)
    assert (job.status, job.stop_reason) == ("stopped", None)
