# Receita do PyInstaller para o executável do MediaTagger (pasta com o MediaTagger.exe).
# Roda a partir da raiz do repositório: `uv run pyinstaller packaging/mediatagger.spec`.
# O build do `frontend/` vem antes: o spec empacota o que está em `backend/static`.

import shutil
import tomllib
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

PRODUCT_NAME = "MediaTagger"

root = Path(SPECPATH).parent  # noqa: F821  (SPECPATH vem do PyInstaller)
package = root / "backend"
vendor = Path(SPECPATH) / "vendor"  # noqa: F821

if not (package / "static" / "index.html").is_file():
    raise SystemExit(
        "O frontend ainda não foi gerado: rode `pnpm build:frontend` na raiz antes do PyInstaller."
    )


def version_resource() -> VSVersionInfo:
    """O recurso de versão do .exe, com o número do `pyproject.toml`."""
    with (root / "pyproject.toml").open("rb") as file:
        project = tomllib.load(file)["project"]
    version = project["version"]
    numbers = tuple(int(part) for part in version.split(".")[:3])
    numbers = (*numbers, *([0] * (4 - len(numbers))))
    return VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            StringFileInfo(
                [
                    StringTable(
                        "040904B0",
                        [
                            StringStruct("CompanyName", PRODUCT_NAME),
                            StringStruct("FileDescription", PRODUCT_NAME),
                            StringStruct("FileVersion", version),
                            StringStruct("InternalName", PRODUCT_NAME),
                            StringStruct("LegalCopyright", "GPL-3.0-only"),
                            StringStruct("OriginalFilename", f"{PRODUCT_NAME}.exe"),
                            StringStruct("ProductName", PRODUCT_NAME),
                            StringStruct("ProductVersion", version),
                        ],
                    )
                ]
            ),
            VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
        ],
    )


# Os módulos acham estes arquivos por `Path(__file__).parent`: o destino de cada um é a pasta
# `backend/...` dentro do `_internal`.
migration_sources = [
    (str(path), f"backend/{path.parent.relative_to(package).as_posix()}")
    for pattern in ("*.py", "*.mako")
    for path in sorted((package / "migrations").rglob(pattern))
]
datas = [
    (str(package / "static"), "backend/static"),
    (str(package / "assets"), "backend/assets"),
    *migration_sources,
]

# O uvicorn e o alembic escolhem módulos pelo nome em tempo de execução, e as migrações importam
# `alembic.op` sem passar pela análise do PyInstaller. O `alembic.testing` é de quem testa o
# próprio alembic e arrasta o pytest junto.
hiddenimports = [
    *collect_submodules("uvicorn"),
    *collect_submodules("alembic", filter=lambda name: not name.startswith("alembic.testing")),
    *collect_submodules("backend"),
]

# O executável leva só o que o app importa: a interface gráfica do Tk, as ferramentas de
# desenvolvimento e depuração (testes, pytest, pdb, pydoc), o setuptools que o cffi e o PyInstaller
# só tocam em tempo de build, o destacador de sintaxe do Mako, o REPL e o suporte a AVIF do
# Pillow (as mídias do app são as de `mediafiles`).
excludes = [
    "tkinter",
    "_tkinter",
    "PIL.ImageTk",
    "PIL._imagingtk",
    "PIL._avif",
    "unittest",
    "doctest",
    "pdb",
    "pydoc",
    "pydoc_data",
    "numpy.testing",
    "numpy.f2py",
    "pytest",
    "_pytest",
    "pluggy",
    "setuptools",
    "pkg_resources",
    "_distutils_hack",
    "pygments",
    "curses",
    "_pyrepl",
]

analysis = Analysis(  # noqa: F821
    [str(Path(SPECPATH) / "entry.py")],  # noqa: F821
    pathex=[str(root)],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
)
pyz = PYZ(analysis.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name=PRODUCT_NAME,
    console=False,
    icon=str(package / "assets" / "icon.ico"),
    version=version_resource(),
)
collected = COLLECT(  # noqa: F821
    exe,
    analysis.binaries,
    analysis.datas,
    name=PRODUCT_NAME,
)

# Ao lado do .exe: as licenças e, quando `packaging/vendor/` existe, o ExifTool e o FFmpeg com as
# licenças deles.
output = Path(DISTPATH) / PRODUCT_NAME  # noqa: F821
licenses = output / "licenses"
licenses.mkdir(exist_ok=True)
shutil.copy2(root / "LICENSE", licenses / "MediaTagger-LICENSE.txt")
for source, target in ((vendor / "tools", output / "tools"), (vendor / "licenses", licenses)):
    if source.is_dir():
        shutil.copytree(source, target, dirs_exist_ok=True)
