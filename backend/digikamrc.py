"""Leitura do `digikamrc`, o arquivo do KConfig em que o digiKam guarda suas opções."""

from dataclasses import dataclass
from pathlib import Path

from .config import local_appdata_dir

METADATA_GROUP = ("Metadata Settings",)
DATABASE_GROUP = ("Database Settings",)
WRITING_MODE_SIDECAR_ONLY = "1"

# O grupo é o caminho do cabeçalho: `[A][B]` é a tupla ('A', 'B').
Groups = dict[tuple[str, ...], dict[str, str]]


def parse_digikamrc(text: str) -> Groups:
    """Devolve caminho do grupo -> chave -> valor."""
    groups: Groups = {}
    current: dict[str, str] | None = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = groups.setdefault(tuple(line[1:-1].split("][")), {})
        elif current is not None and "=" in line:
            key, _, value = line.partition("=")
            current[key.strip()] = value.strip()
    return groups


@dataclass(frozen=True)
class DigikamSettings:
    database_type: str | None
    database_folder: str | None
    use_xmp_sidecar_for_reading: str | None
    use_compatible_file_name: str | None
    metadata_writing_mode: str | None

    @property
    def database_file(self) -> str | None:
        if self.database_type != "QSQLITE" or not self.database_folder:
            return None
        return f"{self.database_folder.rstrip('/')}/digikam4.db"


def settings_from_groups(groups: Groups) -> DigikamSettings:
    database = groups.get(DATABASE_GROUP, {})
    metadata = groups.get(METADATA_GROUP, {})
    return DigikamSettings(
        database_type=database.get("Database Type"),
        database_folder=database.get("Database Name"),
        use_xmp_sidecar_for_reading=metadata.get("Use XMP Sidecar For Reading"),
        use_compatible_file_name=metadata.get("Use Compatible File Name"),
        metadata_writing_mode=metadata.get("Metadata Writing Mode"),
    )


def digikamrc_path() -> Path:
    return local_appdata_dir() / "digikamrc"


def read_digikam_settings() -> DigikamSettings | None:
    """Lê o `digikamrc`; `None` quando o arquivo não existe."""
    path = digikamrc_path()
    if not path.is_file():
        return None
    return settings_from_groups(parse_digikamrc(path.read_text(encoding="utf-8", errors="replace")))


def read_database_file() -> str:
    """O banco que o digiKam declara no `digikamrc`; vazio quando não dá para saber."""
    settings = read_digikam_settings()
    return (settings.database_file if settings else None) or ""
