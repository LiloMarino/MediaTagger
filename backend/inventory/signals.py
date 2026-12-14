"""Os sinais da Limpeza e a pré-marcação de descarte que sai deles: print de tela, foto de resolução
baixa e foto tremida.

Os sinais saem uma vez por foto (a nitidez, da miniatura guardada, e o EXIF); a pré-marcação é a
regra aplicada a eles, ao caminho e aos limites de agora (nitidez e lado maior)."""

import io
import re
from pathlib import Path
from typing import Literal

import numpy as np
from PIL import Image

from ..mediafiles import MediaKind

CleanupReason = Literal["print", "low_res", "blurry"]

# `Screenshot_20240131-153000.png`, `Screenshot 2024-01-31.png`, `Captura de tela 2024.png`,
# `Captura_de_tela_2024.png`, `Screen_Recording_20240131.mp4`, `Screenrecorder-2024.mp4`,
# `Gravação de tela 2024.mp4`: o prefixo que celulares e o Windows dão ao print e à gravação de
# tela, sem diferenciar maiúsculas.
_SCREENSHOT_NAME = re.compile(
    r"^(screenshot[_ ]|captura[_ ]de[_ ]tela|screen[_ ]?record|grava[cç][aã]o[_ ]de[_ ]tela)",
    re.IGNORECASE,
)
_SCREENSHOT_FOLDERS = frozenset({"screenshots", "capturas de tela"})
_PNG_EXTENSION = ".png"

# `IMG-20240131-WA0001.jpg`, `VID-20240131-WA0002.mp4`, `WhatsApp Image 2024-01-31 at 15.30.jpg`,
# `telegram_2024.jpg`, `signal-2024-01-31.jpg`: o nome que os aplicativos de mensagem dão ao que
# recebem, sem diferenciar maiúsculas.
_MESSAGING_NAME = re.compile(
    r"(-wa\d+\.|^whatsapp[_ ](image|video)|^telegram|^signal-)", re.IGNORECASE
)


def sharpness_of(thumbnail: bytes | Path) -> float:
    """A variância do laplaciano da miniatura em tons de cinza: quanto mais borrada a foto, menos
    bordas e menor o valor. O laplaciano é o kernel 3x3 `[[0,1,0],[1,-4,1],[0,1,0]]`, aplicado por
    fatias do array."""
    source = io.BytesIO(thumbnail) if isinstance(thumbnail, bytes) else thumbnail
    with Image.open(source) as image:
        gray = np.asarray(image.convert("L"), dtype=np.float32)
    if min(gray.shape) < 3:
        return 0.0
    laplacian = (
        gray[:-2, 1:-1] + gray[2:, 1:-1] + gray[1:-1, :-2] + gray[1:-1, 2:] - 4 * gray[1:-1, 1:-1]
    )
    return float(laplacian.var())


def is_screenshot_by_name(relative_path: str) -> bool:
    """O nome do arquivo começa como o de um print, ou uma pasta de origem tem o nome do álbum de
    prints do celular."""
    *folders, name = re.split(r"[\\/]", relative_path)
    if _SCREENSHOT_NAME.match(name):
        return True
    return any(folder.casefold() in _SCREENSHOT_FOLDERS for folder in folders)


def is_messaging_by_name(relative_path: str) -> bool:
    """O nome do arquivo é o que um aplicativo de mensagem dá ao que baixa."""
    name = re.split(r"[\\/]", relative_path)[-1]
    return _MESSAGING_NAME.search(name) is not None


def premark_reason(
    relative_path: str,
    *,
    kind: MediaKind = "photo",
    width: int | None,
    height: int | None,
    sharpness: float | None,
    has_camera_data: bool | None,
    blur_limit: float,
    min_side: int,
) -> CleanupReason | None:
    """Por que a mídia sai sugerida para descarte, um motivo só, na ordem de prioridade: `print`
    pelo nome ou pela pasta (foto e vídeo), ou por ser PNG sem marca nem modelo de câmera no EXIF;
    `low_res` pelo lado maior abaixo de `min_side`; `blurry` pela nitidez abaixo do limite. Os dois
    últimos valem só para a foto: o borrão de movimento num quadro não diz que o vídeo é ruim, e a
    resolução de um vídeo não é a de uma foto. Um JPEG sem EXIF não conta: a foto que chega por
    mensageiro perde o EXIF. Sinal ainda não calculado e tamanho desconhecido não marcam."""
    if is_screenshot_by_name(relative_path):
        return "print"
    if kind == "video":
        return None
    if relative_path.lower().endswith(_PNG_EXTENSION) and has_camera_data is False:
        return "print"
    if width is not None and height is not None and max(width, height) < min_side:
        return "low_res"
    if sharpness is not None and sharpness < blur_limit:
        return "blurry"
    return None
