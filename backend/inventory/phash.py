"""O pHash de uma foto: 64 bits que mudam pouco quando a imagem é reduzida ou recomprimida."""

import numpy as np
from PIL import Image

SIDE = 32
LOW_FREQUENCIES = 8
_HALF_STEP = np.pi * np.arange(SIDE) / (2 * SIDE)
_PHASE = np.exp(-1j * _HALF_STEP)


def _dct(pixels: np.ndarray, axis: int) -> np.ndarray:
    """A DCT-II de 32 pontos ao longo de um eixo, sem normalização (o `dct` do `scipy.fftpack`).
    Passa pela FFT, o mesmo caminho do scipy: imagem com simetria dá zeros exatos, e o hash decide
    por `> mediana`, onde um resíduo de arredondamento viraria o bit."""
    moved = np.moveaxis(pixels, axis, -1)
    # Pares na ordem e ímpares na ordem inversa: a FFT dessa sequência é a DCT, a menos de uma fase.
    sequence = np.concatenate([moved[..., ::2], moved[..., ::-1][..., ::2]], axis=-1)
    transformed = 2 * np.real(np.fft.fft(sequence, axis=-1) * _PHASE)
    return np.moveaxis(transformed, -1, axis)


def phash(image: Image.Image) -> str:
    """16 caracteres hex: o canto 8x8 das baixas frequências da DCT de uma versão 32x32 em tons
    de cinza, cada posição marcada se passa da mediana. O formato e os valores são os do
    `imagehash.phash`, para os hashes já gravados continuarem valendo."""
    gray = image.convert("L").resize((SIDE, SIDE), Image.Resampling.LANCZOS)
    pixels = np.asarray(gray, dtype=np.float64)
    low = _dct(_dct(pixels, 0), 1)[:LOW_FREQUENCIES, :LOW_FREQUENCIES]
    bits = (low > np.median(low)).flatten()
    return f"{int(''.join('1' if bit else '0' for bit in bits), 2):016x}"
