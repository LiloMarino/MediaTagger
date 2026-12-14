import logging
import sys
from collections.abc import Iterator

import httpx
import pytest

from backend import app as app_module
from backend.config import log_path
from backend.jobs import JobContext, JobRunner, NothingToDo, Prepared
from backend.logs import LogStream, configure_logging, ensure_output_streams
from backend.state import StateDatabase
from helpers import start_job


@pytest.fixture(autouse=True)
def clean_root_logger() -> Iterator[None]:
    """O logger raiz volta ao que era: o handler do arquivo some e é fechado ao fim do teste."""
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    yield
    for handler in list(root.handlers):
        if handler not in handlers:
            root.removeHandler(handler)
            handler.close()
    root.setLevel(level)


def flush_log() -> str:
    for handler in logging.getLogger().handlers:
        handler.flush()
    return log_path().read_text(encoding="utf-8")


def test_configure_logging_twice_leaves_one_file_handler() -> None:
    configure_logging()
    configure_logging()

    files = [h for h in logging.getLogger().handlers if h.__class__.__name__ == "_AppFileHandler"]
    assert len(files) == 1


def test_info_records_reach_the_log_file() -> None:
    configure_logging()

    logging.getLogger("backend.exemplo").info("uma linha de teste")

    assert "INFO backend.exemplo: uma linha de teste" in flush_log()


def test_the_uvicorn_access_log_stays_out_of_the_file(monkeypatch: pytest.MonkeyPatch) -> None:
    configure_logging()
    monkeypatch.setattr(app_module, "load_window_toolkit", lambda: None)
    seen: list[str] = []

    def wait() -> None:
        seen.append(str(httpx.get(f"{opened[0]}/api/health").status_code))

    opened: list[str] = []
    app_module.run(open_browser=opened.append, wait=wait)

    assert seen == ["200"]
    text = flush_log()
    assert "/api/health" not in text
    assert "GET /" not in text


@pytest.fixture
def database(app_dirs) -> Iterator[StateDatabase]:
    state = StateDatabase()
    state.open()
    yield state
    state.close()


def test_a_job_writes_a_start_and_an_end_line(database: StateDatabase) -> None:
    configure_logging()
    runner = JobRunner(database)

    def work(context: JobContext) -> None:
        context.advance(2)

    start_job(runner, "inventory", None, done=0, total=2, work=work)
    runner.wait(5)

    lines = [line for line in flush_log().splitlines() if "Tarefa" in line]
    assert len(lines) == 2
    assert "INFO backend.jobs: Tarefa 1 (inventory) começou: total 2" in lines[0]
    assert "(inventory) terminou como done: 2 de 2 em" in lines[1]
    assert "erro" not in lines[1]


def test_a_failed_job_logs_its_error_in_the_end_line(database: StateDatabase) -> None:
    configure_logging()
    runner = JobRunner(database)

    def work(context: JobContext) -> None:
        raise RuntimeError("o modelo caiu")

    start_job(runner, "classification", 3, done=0, total=5, work=work)
    runner.wait(5)

    text = flush_log()
    assert "(classification) terminou como failed: 0 de 5" in text
    assert "erro: o modelo caiu" in text


def test_a_job_that_ends_without_starting_logs_only_the_end_line(database: StateDatabase) -> None:
    configure_logging()
    runner = JobRunner(database)

    def prepare() -> Prepared:
        raise NothingToDo("nada a fazer")

    runner.submit("cleanup", prepare)
    runner.wait(5)

    lines = [line for line in flush_log().splitlines() if "Tarefa" in line]
    assert len(lines) == 1
    assert "(cleanup) terminou sem começar: done, nada a fazer" in lines[0]


def test_without_a_console_the_streams_write_to_the_log(monkeypatch: pytest.MonkeyPatch) -> None:
    configure_logging()
    monkeypatch.setattr("sys.stdout", None)
    monkeypatch.setattr("sys.stderr", None)

    ensure_output_streams()
    print("primeira linha")
    print("segunda linha", file=sys.stderr)

    text = flush_log()
    assert "INFO stdout: primeira linha" in text
    assert "ERROR stderr: segunda linha" in text


def test_a_traceback_without_a_console_reaches_the_log(monkeypatch: pytest.MonkeyPatch) -> None:
    configure_logging()
    monkeypatch.setattr("sys.stdout", None)
    monkeypatch.setattr("sys.stderr", None)
    ensure_output_streams()

    try:
        raise ValueError("estourou")
    except ValueError:
        sys.excepthook(*sys.exc_info())  # type: ignore[arg-type]

    text = flush_log()
    assert "ValueError: estourou" in text
    assert "Traceback (most recent call last)" in text


def test_the_streams_that_exist_are_left_alone() -> None:
    stdout, stderr = sys.stdout, sys.stderr

    ensure_output_streams()

    assert (sys.stdout, sys.stderr) == (stdout, stderr)


def test_a_log_stream_does_not_loop_on_its_own_errors() -> None:
    stream = LogStream("stderr", logging.ERROR)

    class Failing(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            stream.write("falha do log\n")

    logger = logging.getLogger("stderr")
    handler = Failing()
    logger.addHandler(handler)
    try:
        stream.write("uma linha\n")
    finally:
        logger.removeHandler(handler)
