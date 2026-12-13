"""O calendário de um grupo: as tags de evento que a Biblioteca, e as mídias aprovadas na Revisão,
deram a mídias perto do mesmo dia do ano, em outros anos."""

from collections import defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Protocol

from pydantic import BaseModel

# Quantos dias para cada lado do dia do grupo a janela alcança.
CALENDAR_WINDOW_DAYS = 7
MAX_CALENDAR_TAGS = 5
# O ano comum de 365 dias é a régua do dia do ano: 29 de fevereiro conta como 28.
DAYS_IN_YEAR = 365
_REFERENCE_YEAR = 2001


class CalendarEntry(BaseModel):
    """Uma tag de evento que a Biblioteca deu a mídias perto deste dia, em outros anos."""

    tag: str
    # Quantas mídias da Biblioteca têm a tag dentro da janela.
    media: int
    # Os anos dessas mídias, em ordem.
    years: list[int]


def day_of_year(day: date) -> int:
    """O dia do ano de 1 a 365, igual em ano bissexto e comum."""
    if day.month == 2 and day.day == 29:
        day = day.replace(day=28)
    return day.replace(year=_REFERENCE_YEAR).timetuple().tm_yday


class DatedTags(Protocol):
    """Uma mídia com a data e as tags: a da Biblioteca ou a aprovada na Revisão."""

    @property
    def taken_at(self) -> datetime | None: ...

    @property
    def tags(self) -> Collection[str]: ...


@dataclass(frozen=True)
class CalendarIndex:
    """As mídias com tag do ramo de eventos, separadas por dia do ano."""

    by_day: dict[int, list[tuple[int, str]]]

    @classmethod
    def build(cls, items: Iterable[DatedTags], branch: str | None) -> "CalendarIndex":
        """Cada mídia com data entra uma vez por tag que ela tem abaixo de `branch`; sem ramo, o
        índice fica vazio."""
        by_day: dict[int, list[tuple[int, str]]] = defaultdict(list)
        if branch:
            prefix = f"{branch}/"
            for item in items:
                if item.taken_at is None:
                    continue
                for tag in item.tags:
                    if tag.startswith(prefix):
                        by_day[day_of_year(item.taken_at.date())].append((item.taken_at.year, tag))
        return cls(dict(by_day))

    def for_span(
        self,
        starts_at: datetime | None,
        ends_at: datetime | None,
        *,
        also: "CalendarIndex | None" = None,
    ) -> list[CalendarEntry]:
        """As tags dadas a mídias a até 7 dias de algum dia entre `starts_at` e `ends_at`, em anos
        fora dos que o grupo cobre: o grupo da própria Biblioteca nunca entra no calendário dele.
        As mídias de `also` contam como as deste calendário. As mais numerosas primeiro, no
        máximo 5."""
        indexes = [index for index in (self, also) if index is not None and index.by_day]
        if starts_at is None or ends_at is None or not indexes:
            return []
        group_years = set(range(starts_at.year, ends_at.year + 1))
        span_days = min((ends_at.date() - starts_at.date()).days, DAYS_IN_YEAR)
        window: set[int] = set()
        for offset in range(span_days + 1):
            center = day_of_year(starts_at.date() + timedelta(days=offset))
            for shift in range(-CALENDAR_WINDOW_DAYS, CALENDAR_WINDOW_DAYS + 1):
                window.add((center - 1 + shift) % DAYS_IN_YEAR + 1)

        years_by_tag: dict[str, list[int]] = defaultdict(list)
        for day in window:
            for index in indexes:
                for year, tag in index.by_day.get(day, ()):
                    if year not in group_years:
                        years_by_tag[tag].append(year)
        entries = [
            CalendarEntry(tag=tag, media=len(years), years=sorted(set(years)))
            for tag, years in years_by_tag.items()
        ]
        entries.sort(key=lambda entry: (-entry.media, entry.tag))
        return entries[:MAX_CALENDAR_TAGS]
