"""O embedding de imagem das fotos parecidas (D13): o CLIP ViT-B/32, só a parte de visão, em ONNX,
rodando no app pela CPU. O arquivo do modelo é baixado no primeiro uso para a pasta de dados do
app e só vale depois de conferido o hash."""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any, Protocol

import httpx
import numpy as np
from PIL import Image, UnidentifiedImageError

from ..config import state_dir
from ..inventory.photo import decode_photo
from ..jobs import JobContext
from ..media import MediaError

MODELS_DIR_NAME = "models"
DOWNLOAD_CHUNK_BYTES = 1 << 20
DOWNLOAD_TIMEOUT = httpx.Timeout(30.0, read=60.0)
BYTES_PER_MEGABYTE = 1 << 20

PHASE_DOWNLOAD = "Baixando o modelo de fotos parecidas (MB)"

# O pré-processamento do CLIPImageProcessor: o lado menor em 224, o corte central de 224 por 224,
# valores de 0 a 1 e a média e o desvio do CLIP por canal.
IMAGE_SIDE = 224
CLIP_MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
CLIP_STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)


@dataclass(frozen=True)
class ModelSpec:
    """O arquivo do modelo de embedding: de onde vem, o nome em disco e o que o confere."""

    name: str
    url: str
    file_name: str
    size: int
    sha256: str


CLIP_VISION = ModelSpec(
    name="clip-vit-b-32-vision",
    url=(
        "https://huggingface.co/Qdrant/clip-ViT-B-32-vision/resolve/"
        "e0c24ed0fa57fa3e4f97f30de74c51d944036ace/model.onnx"
    ),
    file_name="clip-vit-b-32-vision.onnx",
    size=351686194,
    sha256="c68d3d9a200ddd2a8c8a5510b576d4c94d1ae383bf8b36dd8c084f94e1fb4d63",
)

# O modelo dos vetores que o app lê: o vetor guardado de outro modelo conta como ausente.
EMBEDDING_MODEL = CLIP_VISION.name


class EmbeddingError(Exception):
    """O embedding de imagem não está disponível; a mensagem é o motivo que a tela mostra."""


class EmbeddingStopped(Exception):
    """A parada foi pedida durante o download: o arquivo parcial foi descartado."""


class ImageEmbedder(Protocol):
    """Quem transforma uma imagem num vetor normalizado (norma 1): o cosseno entre dois vetores é
    o produto interno deles."""

    @property
    def model_name(self) -> str: ...

    def embed(self, source: Path | bytes) -> np.ndarray:
        """O vetor da foto (um arquivo) ou do quadro de vídeo (JPEG em bytes). `MediaError` quando a
        imagem não abre."""
        ...


class EmbedderLoader(Protocol):
    """Deixa o embedder pronto: baixa o modelo se falta e o abre. `EmbeddingError` com o motivo
    quando não dá, `EmbeddingStopped` na parada durante o download."""

    def load(self, context: JobContext) -> ImageEmbedder: ...


def preprocess(image: Image.Image) -> np.ndarray:
    """A imagem como o CLIP a lê: RGB, lado menor em 224 (BICUBIC), corte central, divisão por 255
    e normalização por canal, no layout NCHW (1, 3, 224, 224) em float32."""
    rgb = image.convert("RGB")
    width, height = rgb.size
    short, long = min(width, height), max(width, height)
    new_long = int(IMAGE_SIDE * long / short)
    size = (IMAGE_SIDE, new_long) if width <= height else (new_long, IMAGE_SIDE)
    resized = rgb.resize(size, Image.Resampling.BICUBIC)
    left = (size[0] - IMAGE_SIDE) // 2
    top = (size[1] - IMAGE_SIDE) // 2
    cropped = resized.crop((left, top, left + IMAGE_SIDE, top + IMAGE_SIDE))
    pixels = np.asarray(cropped, dtype=np.float32) / 255.0
    normalized = (pixels - CLIP_MEAN) / CLIP_STD
    return normalized.transpose(2, 0, 1)[np.newaxis].astype(np.float32)


def normalize(vector: np.ndarray) -> np.ndarray:
    flat = np.asarray(vector, dtype=np.float32).reshape(-1)
    norm = float(np.linalg.norm(flat))
    return flat if norm == 0 else (flat / norm).astype(np.float32)


def open_image(source: Path | bytes) -> Image.Image:
    """A foto na orientação do EXIF, ou o quadro de vídeo já na orientação certa."""
    if isinstance(source, Path):
        return decode_photo(source).image
    try:
        with Image.open(BytesIO(source)) as frame:
            frame.load()
            return frame.copy()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as error:
        raise MediaError("Não foi possível abrir o quadro como imagem.") from error


class OnnxImageEmbedder:
    """O CLIP de visão aberto no `onnxruntime`, na CPU."""

    def __init__(self, spec: ModelSpec, path: Path) -> None:
        import onnxruntime

        self._spec = spec
        try:
            self._session: Any = onnxruntime.InferenceSession(
                str(path), providers=["CPUExecutionProvider"]
            )
        except Exception as error:
            raise EmbeddingError(f"O modelo de fotos parecidas não abriu: {error}") from error
        self._input = self._session.get_inputs()[0].name

    @property
    def model_name(self) -> str:
        return self._spec.name

    def embed(self, source: Path | bytes) -> np.ndarray:
        pixels = preprocess(open_image(source))
        try:
            outputs = self._session.run(None, {self._input: pixels})
        except Exception as error:
            raise EmbeddingError(f"O modelo de fotos parecidas falhou: {error}") from error
        return normalize(outputs[0])


ProgressCallback = Callable[[int, int], None]


def _failure_reason(error: httpx.HTTPError) -> str:
    if isinstance(error, httpx.HTTPStatusError):
        return f"erro HTTP {error.response.status_code}"
    if isinstance(error, httpx.TimeoutException):
        return "tempo esgotado"
    return "sem conexão"


def download_model(
    spec: ModelSpec,
    target: Path,
    *,
    transport: httpx.BaseTransport | None,
    progress: ProgressCallback,
    should_stop: Callable[[], bool],
) -> None:
    """Baixa o arquivo para um temporário ao lado de `target` e o renomeia só depois de conferir o
    tamanho e o SHA-256; o que não confere é descartado."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(target.suffix + ".part")
    digest = hashlib.sha256()
    received = 0
    try:
        with (
            httpx.Client(
                transport=transport, timeout=DOWNLOAD_TIMEOUT, follow_redirects=True
            ) as client,
            client.stream("GET", spec.url) as response,
            partial.open("wb") as file,
        ):
            response.raise_for_status()
            for chunk in response.iter_bytes(DOWNLOAD_CHUNK_BYTES):
                if should_stop():
                    raise EmbeddingStopped
                file.write(chunk)
                digest.update(chunk)
                received += len(chunk)
                progress(received, spec.size)
        if received != spec.size or digest.hexdigest() != spec.sha256:
            raise EmbeddingError(
                "O modelo de fotos parecidas baixado não confere com o esperado e foi descartado."
            )
        partial.replace(target)
    except httpx.HTTPError as error:
        raise EmbeddingError(
            f"Não foi possível baixar o modelo de fotos parecidas: {_failure_reason(error)}."
        ) from error
    except OSError as error:
        raise EmbeddingError(
            f"Não foi possível gravar o modelo de fotos parecidas: {error}."
        ) from error
    finally:
        partial.unlink(missing_ok=True)


class OnnxEmbedderLoader:
    """O carregador de produção: o modelo mora em `<dados do app>/models`, é baixado uma vez e
    nunca entra no executável."""

    def __init__(
        self,
        spec: ModelSpec = CLIP_VISION,
        *,
        transport: httpx.BaseTransport | None = None,
        open_model: Callable[[ModelSpec, Path], ImageEmbedder] = OnnxImageEmbedder,
    ) -> None:
        self._spec = spec
        self._transport = transport
        self._open_model = open_model

    def model_path(self) -> Path:
        return state_dir() / MODELS_DIR_NAME / self._spec.file_name

    def load(self, context: JobContext) -> ImageEmbedder:
        path = self.model_path()
        if not path.is_file() or path.stat().st_size != self._spec.size:
            total_mb = max(-(-self._spec.size // BYTES_PER_MEGABYTE), 1)
            context.begin_phase(PHASE_DOWNLOAD, done=0, total=total_mb)
            download_model(
                self._spec,
                path,
                transport=self._transport,
                progress=lambda done, _total: context.advance(done // BYTES_PER_MEGABYTE),
                should_stop=lambda: context.stop_requested,
            )
        try:
            return self._open_model(self._spec, path)
        except EmbeddingError:
            # O arquivo que não abre sai: a próxima rodada baixa de novo.
            path.unlink(missing_ok=True)
            raise
