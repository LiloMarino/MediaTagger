"""Sobe só o servidor, em modo dev e sem janela: o Vite do `frontend/` fala com ele."""

import os

import uvicorn

from .config import state_dir
from .logs import configure_logging
from .server import create_app

DEV_PORT = 8765


def main() -> None:
    os.environ["MEDIATAGGER_DEV"] = "1"
    state_dir()
    configure_logging(console=True)
    uvicorn.run(
        create_app(DEV_PORT), host="127.0.0.1", port=DEV_PORT, log_config=None, access_log=False
    )


if __name__ == "__main__":
    main()
