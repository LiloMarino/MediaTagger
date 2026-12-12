"""A execução do ffmpeg, a única ferramenta de vídeo do app: a impressão digital, a data, a
duração e os quadros saem dela."""

import subprocess
import sys

from ..media import MediaError
from ..tools import find_tool

FFMPEG_MISSING_REASON = "O FFmpeg não foi encontrado; o Diagnóstico mostra como instalar."
# O ffmpeg roda sem janela de console, para não piscar uma sobre a janela do app.
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


def run_ffmpeg(arguments: list[str]) -> subprocess.CompletedProcess[bytes]:
    """Roda o ffmpeg com `arguments` e devolve o resultado, qualquer que seja o código de saída.
    Sem o programa, ou sem poder executá-lo, levanta `MediaError`."""
    ffmpeg = find_tool("ffmpeg")
    if ffmpeg is None:
        raise MediaError(FFMPEG_MISSING_REASON)
    try:
        return subprocess.run(
            [ffmpeg, *arguments],
            capture_output=True,
            stdin=subprocess.DEVNULL,
            creationflags=_NO_WINDOW,
            check=False,
        )
    except OSError as error:
        raise MediaError(
            f"Não foi possível executar o FFmpeg: {error.strerror or error}."
        ) from error


def last_error_line(result: subprocess.CompletedProcess[bytes]) -> str:
    """O motivo de uma execução que falhou: a última linha do stderr, ou o código de saída."""
    detail = result.stderr.decode("utf-8", errors="replace").strip().splitlines()
    return detail[-1] if detail else f"código de saída {result.returncode}"
