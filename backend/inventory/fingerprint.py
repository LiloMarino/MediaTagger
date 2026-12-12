"""A impressão digital de uma mídia: o hash do conteúdo e, na foto, o pHash e o tamanho. A
entrada e a Biblioteca usam esta mesma definição, e é ela que faz os hashes das duas se
encontrarem."""

import hashlib
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import imagehash
from PIL import Image

from ..media import MediaError
from ..mediafiles import MediaKind
from ..tools import find_tool
from .photo import decode_photo

FFMPEG_MISSING_REASON = "O FFmpeg não foi encontrado; o Diagnóstico mostra como instalar."
# O ffmpeg roda sem janela de console, para não piscar uma sobre a janela do app.
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


@dataclass(frozen=True)
class Fingerprint:
    # Foto: SHA-256 dos pixels decodificados. Vídeo: SHA-256 do `streamhash` do ffmpeg.
    content_hash: str
    # Só a foto tem pHash (16 caracteres hex) e tamanho.
    phash: str | None = None
    width: int | None = None
    height: int | None = None


def fingerprint_image(image: Image.Image) -> Fingerprint:
    """O hash cobre modo, tamanho e bytes: imagens de modos diferentes nunca colidem, e o
    metadado do arquivo, que não entra nos pixels, não muda o hash."""
    digest = hashlib.sha256()
    digest.update(f"{image.mode}|{image.width}x{image.height}|".encode())
    palette = image.getpalette() if image.mode == "P" else None
    if palette is not None:
        digest.update(bytes(palette))
    digest.update(image.tobytes())
    return Fingerprint(digest.hexdigest(), str(imagehash.phash(image)), image.width, image.height)


def fingerprint_video(path: Path) -> Fingerprint:
    """O hash dos pacotes de cada stream, sem o contêiner: o mesmo vídeo remuxado com outro
    metadado dá o mesmo hash."""
    ffmpeg = find_tool("ffmpeg")
    if ffmpeg is None:
        raise MediaError(FFMPEG_MISSING_REASON)
    command = [
        ffmpeg,
        "-v",
        "error",
        "-i",
        str(path),
        "-map",
        "0",
        "-c",
        "copy",
        "-f",
        "streamhash",
        "-hash",
        "sha256",
        "-",
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            creationflags=_NO_WINDOW,
            check=False,
        )
    except OSError as error:
        raise MediaError(
            f"Não foi possível executar o FFmpeg: {error.strerror or error}."
        ) from error
    if result.returncode != 0 or not result.stdout:
        detail = result.stderr.decode("utf-8", errors="replace").strip().splitlines()
        reason = detail[-1] if detail else f"código de saída {result.returncode}"
        raise MediaError(f"O FFmpeg não conseguiu ler o vídeo: {reason}")
    return Fingerprint(hashlib.sha256(result.stdout).hexdigest())


def fingerprint_file(path: Path, kind: MediaKind) -> Fingerprint:
    """A impressão digital de uma foto ou vídeo no disco."""
    if kind == "video":
        return fingerprint_video(path)
    return fingerprint_image(decode_photo(path).image)


def describe_failure(error: MediaError | OSError) -> str:
    """O motivo, em português, de uma mídia não ter sido lida por inteiro."""
    if isinstance(error, MediaError):
        return str(error)
    return f"Não foi possível ler o arquivo: {error.strerror or error}."
