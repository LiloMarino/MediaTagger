"""Os discos da máquina, pelo número de série do volume (o que a raiz da coleção guarda)."""

import ctypes
import string
from collections.abc import Callable, Mapping

# Número de série em hexadecimal minúsculo, com 8 dígitos, mapeado para a raiz do disco ("C:").
DriveSerials = Callable[[], Mapping[str, str]]


def format_serial(serial: int) -> str:
    return f"{serial:08x}"


def list_drive_serials() -> dict[str, str]:
    """Percorre as letras de disco do Windows e devolve `{número de série: letra}`."""
    windll = getattr(ctypes, "windll", None)
    if windll is None:
        return {}
    kernel32 = windll.kernel32
    letters_mask: int = kernel32.GetLogicalDrives()
    drives: dict[str, str] = {}
    for index, letter in enumerate(string.ascii_uppercase):
        if not letters_mask & (1 << index):
            continue
        serial = ctypes.c_uint32()
        # Disco sem mídia ou sem leitura falha: ele simplesmente não entra no mapa.
        ok = kernel32.GetVolumeInformationW(
            f"{letter}:\\", None, 0, ctypes.byref(serial), None, None, None, 0
        )
        if ok:
            drives[format_serial(serial.value)] = f"{letter}:"
    return drives
