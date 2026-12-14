"""O log do app: um arquivo com rotação na pasta de estado, igual no executável e no `pnpm dev`."""

import io
import logging
import sys
import threading
from logging.handlers import RotatingFileHandler

from .config import log_path

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
LOG_MAX_BYTES = 1_000_000
LOG_BACKUPS = 3
# Cada requisição ao modelo local gera uma linha INFO nestas bibliotecas; a tarefa da fila já
# conta o andamento.
QUIET_LOGGERS = ("httpx", "httpcore")


class _AppFileHandler(RotatingFileHandler):
    """O arquivo de log do app: a marca que `configure_logging` reconhece numa segunda chamada."""


def configure_logging(*, console: bool = False) -> None:
    """Põe o log do app no logger raiz: INFO no `mediatagger.log` da pasta de estado e, com
    `console`, também no terminal. Chamar de novo mantém o mesmo handler. O uvicorn sobe com
    `log_config=None`: os loggers dele sobem ao raiz, e o log de acesso fica desligado."""
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for name in QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    formatter = logging.Formatter(LOG_FORMAT)
    if not any(isinstance(handler, _AppFileHandler) for handler in root.handlers):
        file_handler = _AppFileHandler(
            log_path(), maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUPS, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    if console and not any(type(handler) is logging.StreamHandler for handler in root.handlers):
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        root.addHandler(console_handler)


class LogStream(io.TextIOBase):
    """Um `stdout`/`stderr` que escreve no log, uma linha por registro: sem console, o que o
    processo imprime e o traceback de um crash chegam ao mesmo arquivo do resto."""

    def __init__(self, name: str, level: int) -> None:
        self._logger = logging.getLogger(name)
        self._level = level
        self._pending = ""
        self._busy = threading.local()

    def writable(self) -> bool:
        return True

    def write(self, text: str) -> int:
        # Um erro do próprio log, escrito em `sys.stderr`, voltaria a este método.
        if getattr(self._busy, "active", False):
            return len(text)
        self._busy.active = True
        try:
            *lines, self._pending = (self._pending + text).split("\n")
            for line in lines:
                if line.strip():
                    self._logger.log(self._level, "%s", line.rstrip())
        finally:
            self._busy.active = False
        return len(text)

    def flush(self) -> None:
        if self._pending.strip():
            self._logger.log(self._level, "%s", self._pending.rstrip())
        self._pending = ""


def ensure_output_streams() -> None:
    """Sem console (executável com janela, `pythonw`), `sys.stdout` e `sys.stderr` são `None`:
    cada um vira um `LogStream` e o que o processo imprime entra no `mediatagger.log`."""
    if sys.stdout is None:
        sys.stdout = LogStream("stdout", logging.INFO)
    if sys.stderr is None:
        sys.stderr = LogStream("stderr", logging.ERROR)
