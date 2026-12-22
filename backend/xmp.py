"""O exiftool e a escrita das tags nos sidecars XMP.

O exiftool fica aberto em `-stay_open`: os argumentos entram pelo stdin em UTF-8, e o fim de cada
comando é a linha `{ready}` na saída e no erro. A escrita só acrescenta tags: cada tag entra nos
seis campos de tag e o que o sidecar já tinha fica como estava."""

import json
import os
import queue
import subprocess
import threading
import xml.etree.ElementTree as ElementTree
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import IO, Protocol
from xml.sax.saxutils import escape

from .tools import find_tool, searched_places

READY = "{ready}"
# O prazo de um comando: um lote de leitura de milhares de sidecars cabe folgado.
COMMAND_TIMEOUT_SECONDS = 120.0
CLOSE_TIMEOUT_SECONDS = 5.0
READ_BATCH_SIZE = 500

ACDSEE_FIELD = "XMP-acdsee:Categories"
TAGS_LIST_FIELD = "XMP-digiKam:TagsList"
HIERARCHICAL_FIELD = "XMP-lr:HierarchicalSubject"


class XmpError(Exception):
    """O exiftool não leu ou não gravou; a mensagem é o motivo que o relatório mostra."""


class ExifToolMissingError(XmpError):
    """O exiftool não está instalado."""


@dataclass(frozen=True)
class ExifToolOutput:
    stdout: str
    stderr: str


class Runner(Protocol):
    """Quem executa um comando do exiftool: os argumentos, sem o nome do programa."""

    def run(self, args: Sequence[str]) -> ExifToolOutput: ...


def _pump(stream: IO[bytes], lines: "queue.Queue[str | None]") -> None:
    for raw in iter(stream.readline, b""):
        lines.put(raw.decode("utf-8", errors="replace"))
    lines.put(None)


@dataclass
class _Process:
    popen: "subprocess.Popen[bytes]"
    stdout: "queue.Queue[str | None]" = field(default_factory=queue.Queue)
    stderr: "queue.Queue[str | None]" = field(default_factory=queue.Queue)


class ExifTool:
    """Um exiftool em `-stay_open`, aberto na primeira chamada e fechado por `close()`. Um
    comando por vez."""

    def __init__(self, locate: Callable[[], str | None] = lambda: find_tool("exiftool")) -> None:
        self._locate = locate
        self._lock = threading.Lock()
        self._process: _Process | None = None

    def executable(self) -> str:
        """O caminho do exiftool; sem ele, `ExifToolMissingError` com o que fazer."""
        found = self._locate()
        if found is None:
            raise ExifToolMissingError(
                f"O exiftool não foi encontrado; procurei {searched_places()}. Instale o ExifTool "
                "(exiftool.org) e confira no Diagnóstico."
            )
        return found

    def _start(self) -> _Process:
        executable = self.executable()
        popen = subprocess.Popen(
            [executable, "-stay_open", "True", "-@", "-"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        process = _Process(popen)
        assert popen.stdout is not None and popen.stderr is not None
        for stream, lines in ((popen.stdout, process.stdout), (popen.stderr, process.stderr)):
            threading.Thread(target=_pump, args=(stream, lines), daemon=True).start()
        return process

    @staticmethod
    def _collect(lines: "queue.Queue[str | None]") -> str:
        collected: list[str] = []
        while True:
            line = lines.get(timeout=COMMAND_TIMEOUT_SECONDS)
            if line is None:
                raise XmpError("O exiftool terminou no meio do comando.")
            if line.strip() == READY:
                return "".join(collected)
            collected.append(line)

    def run(self, args: Sequence[str]) -> ExifToolOutput:
        with self._lock:
            if self._process is None or self._process.popen.poll() is not None:
                self._process = self._start()
            process = self._process
            command = ["-charset", "filename=utf8", *args, "-echo4", READY, "-execute"]
            try:
                assert process.popen.stdin is not None
                process.popen.stdin.write(("\n".join(command) + "\n").encode("utf-8"))
                process.popen.stdin.flush()
                stdout = self._collect(process.stdout)
                stderr = self._collect(process.stderr)
            except (OSError, queue.Empty, XmpError) as error:
                # O processo que não respondeu é descartado: o próximo comando abre outro.
                self._kill(process)
                self._process = None
                if isinstance(error, XmpError):
                    raise
                raise XmpError("O exiftool não respondeu.") from error
            return ExifToolOutput(stdout, stderr)

    @staticmethod
    def _kill(process: _Process) -> None:
        process.popen.kill()
        process.popen.wait()

    def close(self) -> None:
        with self._lock:
            process, self._process = self._process, None
        if process is None or process.popen.poll() is not None:
            return
        try:
            assert process.popen.stdin is not None
            process.popen.stdin.write(b"-stay_open\nFalse\n")
            process.popen.stdin.close()
            process.popen.wait(CLOSE_TIMEOUT_SECONDS)
        except (OSError, subprocess.TimeoutExpired):
            self._kill(process)


# --- os campos de tag ---------------------------------------------------------------------------


def _leaf(path: str) -> str:
    return path.rsplit("/", 1)[-1]


def _pipes(path: str) -> str:
    return path.replace("/", "|")


# O campo e o valor que cada caminho `A/B` leva nele.
TAG_FIELDS: tuple[tuple[str, Callable[[str], str]], ...] = (
    (TAGS_LIST_FIELD, lambda path: path),
    (HIERARCHICAL_FIELD, _pipes),
    ("XMP-mediapro:CatalogSets", _pipes),
    ("XMP-microsoft:LastKeywordXMP", lambda path: path),
    ("XMP-dc:Subject", _leaf),
)


def tag_arguments(paths: Sequence[str]) -> list[str]:
    """Os argumentos que acrescentam os caminhos aos cinco campos de lista: `-TAG-=v -TAG+=v` tira
    o valor se ele existir e o põe de volta, e a lista nunca repete um valor."""
    arguments: list[str] = []
    for path in paths:
        for tag_field, value_of in TAG_FIELDS:
            value = value_of(path)
            arguments += [f"-{tag_field}-={value}", f"-{tag_field}+={value}"]
    return arguments


# Um galho de categorias: o nome, se o nó foi atribuído e os filhos pelo nome.
@dataclass
class _Category:
    assigned: bool = False
    children: dict[str, "_Category"] = field(default_factory=dict)


def _read_category(element: ElementTree.Element, into: dict[str, _Category]) -> None:
    name = (element.text or "").strip()
    node = into.setdefault(name, _Category())
    node.assigned = node.assigned or element.get("Assigned") == "1"
    for child in element.findall("Category"):
        _read_category(child, node.children)


def _write_categories(nodes: dict[str, _Category]) -> str:
    return "".join(
        f'<Category Assigned="{int(node.assigned)}">{escape(name)}'
        f"{_write_categories(node.children)}</Category>"
        for name, node in nodes.items()
    )


def merge_acdsee_categories(existing: str | None, paths: Sequence[str]) -> str:
    """O XML de `XMP-acdsee:Categories` com os caminhos acrescentados ao que já havia: galhos
    iguais se juntam, só a folha de cada caminho é `Assigned="1"` e um nó que já era folha
    atribuída continua sendo. Um XML existente que não se lê levanta `XmpError`."""
    tree: dict[str, _Category] = {}
    if existing is not None and existing.strip():
        try:
            root = ElementTree.fromstring(existing)
        except ElementTree.ParseError as error:
            raise XmpError(
                f"O XMP-acdsee:Categories existente não pôde ser lido: {error}."
            ) from error
        for element in root.findall("Category"):
            _read_category(element, tree)
    for path in paths:
        level = tree
        parts = path.split("/")
        for index, part in enumerate(parts):
            node = level.setdefault(part, _Category())
            if index == len(parts) - 1:
                node.assigned = True
            level = node.children
    return f"<Categories>{_write_categories(tree)}</Categories>"


# --- ler e escrever sidecars -------------------------------------------------------------------


@dataclass(frozen=True)
class SidecarContent:
    """O que o sidecar já tem e a escrita precisa conhecer."""

    # Os caminhos do `XMP-digiKam:TagsList`, o campo de onde o digiKam lê as tags.
    tags: tuple[str, ...]
    # O XML do `XMP-acdsee:Categories`, se existir.
    categories: str | None
    # Os caminhos do `XMP-lr:HierarchicalSubject`, com `/` no lugar de `|`: a fonte de tags de quem
    # não grava o campo do digiKam.
    subjects: tuple[str, ...] = ()


def _failure(output: ExifToolOutput) -> str | None:
    """A primeira linha de erro do exiftool, ou `None` quando o comando correu bem."""
    for line in output.stderr.splitlines():
        if line.startswith("Error:"):
            return line.removeprefix("Error:").strip()
    return None


def _as_text(value: object) -> str:
    return value if isinstance(value, str) else json.dumps(value)


def _text_list(value: object) -> tuple[str, ...]:
    """Um campo de lista do exiftool: a lista, ou o valor único que ele devolve sem lista."""
    return tuple(_as_text(item) for item in (value if isinstance(value, list) else [value]))


def key_of(path: str) -> str:
    """A chave de um caminho nos resultados da leitura: o exiftool devolve o nome como recebeu."""
    return os.path.normcase(os.path.normpath(path))


def read_sidecars(runner: Runner, sidecars: Sequence[str]) -> dict[str, SidecarContent]:
    """O conteúdo relevante de cada sidecar, num lote só por vez; a chave é `key_of(caminho)`. O
    sidecar que o exiftool não lê fica de fora."""
    contents: dict[str, SidecarContent] = {}
    for start in range(0, len(sidecars), READ_BATCH_SIZE):
        batch = sidecars[start : start + READ_BATCH_SIZE]
        output = runner.run(
            ["-j", f"-{TAGS_LIST_FIELD}", f"-{HIERARCHICAL_FIELD}", f"-{ACDSEE_FIELD}", *batch]
        )
        if not output.stdout.strip():
            continue
        # Números e textos que parecem número voltam como o texto original.
        records = json.loads(output.stdout, parse_int=str, parse_float=str)
        for record in records:
            categories = record.get("Categories")
            contents[key_of(record["SourceFile"])] = SidecarContent(
                tags=_text_list(record.get("TagsList", [])),
                categories=None if categories is None else _as_text(categories),
                subjects=tuple(
                    subject.replace("|", "/")
                    for subject in _text_list(record.get("HierarchicalSubject", []))
                ),
            )
    return contents


def create_sidecar(runner: Runner, media: str, sidecar: str) -> None:
    """Cria `sidecar` com o XMP embutido na mídia; a mídia sem XMP embutido gera um sidecar
    vazio, mas válido. A mídia só é lida e um sidecar que já existe nunca é sobrescrito."""
    output = runner.run(["-tagsFromFile", media, "-xmp:all", "-o", sidecar, "-XMP-x:XMPToolkit="])
    reason = _failure(output)
    if reason is not None or not os.path.isfile(sidecar):
        raise XmpError(f"O sidecar não foi criado: {reason or 'o exiftool não gravou o arquivo'}.")


def append_tags(runner: Runner, sidecar: str, paths: Sequence[str]) -> None:
    """Acrescenta os caminhos de tag aos seis campos do sidecar. As categorias do acdsee são
    lidas, mescladas com o que já havia e gravadas inteiras; os outros campos ficam como estão."""
    content = read_sidecars(runner, [sidecar]).get(key_of(sidecar))
    if content is None:
        raise XmpError("O exiftool não conseguiu ler o sidecar.")
    categories = merge_acdsee_categories(content.categories, paths)
    output = runner.run(
        [
            "-overwrite_original",
            *tag_arguments(paths),
            f"-{ACDSEE_FIELD}={categories}",
            sidecar,
        ]
    )
    reason = _failure(output)
    if reason is not None:
        raise XmpError(f"As tags não foram gravadas: {reason}.")
