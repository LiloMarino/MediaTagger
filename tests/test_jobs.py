import threading
from collections.abc import Iterator

import pytest

from mediatagger.jobs import Job, JobBusyError, JobContext, JobRunner
from mediatagger.state import StateDatabase, utc_now


@pytest.fixture
def database(app_dirs) -> Iterator[StateDatabase]:
    state = StateDatabase()
    state.open()
    yield state
    state.close()


@pytest.fixture
def runner(database: StateDatabase) -> JobRunner:
    return JobRunner(database)


def job_row(database: StateDatabase, job_id: int) -> Job:
    with database.session() as session:
        job = session.get(Job, job_id)
        assert job is not None
        return job


def test_a_job_runs_to_the_end_and_ends_as_done(runner: JobRunner, database: StateDatabase) -> None:
    def work(context: JobContext) -> None:
        for done in range(1, 4):
            context.advance(done)

    info = runner.start("evaluation", 7, done=0, total=3, work=work)
    runner.wait(5)

    job = job_row(database, info.id)
    assert (job.kind, job.subject_id, job.status) == ("evaluation", 7, "done")
    assert (job.done, job.total) == (3, 3)
    assert job.finished_at is not None
    assert runner.current() is None
    assert not runner.is_running()


def test_a_second_job_is_refused_with_the_reason_while_one_runs(
    runner: JobRunner,
) -> None:
    release = threading.Event()

    def wait_for_release(context: JobContext) -> None:
        release.wait(5)

    runner.start("evaluation", 1, done=37, total=200, work=wait_for_release)

    with pytest.raises(JobBusyError) as refused:
        runner.start("evaluation", 2, done=0, total=5, work=lambda context: None)

    assert "37 de 200" in str(refused.value)
    release.set()
    runner.wait(5)


def test_a_new_job_starts_once_the_previous_one_ended(runner: JobRunner) -> None:
    runner.start("evaluation", 1, done=0, total=1, work=lambda context: None)
    runner.wait(5)

    info = runner.start("evaluation", 2, done=0, total=1, work=lambda context: None)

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

    info = runner.start("evaluation", 1, done=0, total=5, work=work)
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

    info = runner.start("evaluation", 1, done=0, total=1, work=work)
    runner.wait(5)

    job = job_row(database, info.id)
    assert (job.status, job.error) == ("failed", "o disco sumiu")
    assert not runner.is_running()


def test_a_job_on_the_resume_counts_what_was_already_done(
    runner: JobRunner, database: StateDatabase
) -> None:
    info = runner.start("evaluation", 1, done=3, total=5, work=lambda context: context.advance(5))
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

    plain = runner.start("evaluation", 1, done=0, total=1, work=lambda context: None)
    runner.wait(5)
    phased = runner.start("inventory", None, done=0, total=5, work=work, phase="Primeira")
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

    info = runner.start("classification", None, done=0, total=3, work=work)
    runner.wait(5)

    job = job_row(database, info.id)
    assert (job.status, job.done, job.stop_reason) == ("stopped", 1, "Chegou no limite.")


def test_a_job_stopped_by_the_user_has_no_stop_reason(
    runner: JobRunner, database: StateDatabase
) -> None:
    release = threading.Event()

    def work(context: JobContext) -> None:
        release.wait(5)

    info = runner.start("classification", None, done=0, total=3, work=work)
    runner.request_stop()
    release.set()
    runner.wait(5)

    job = job_row(database, info.id)
    assert (job.status, job.stop_reason) == ("stopped", None)
