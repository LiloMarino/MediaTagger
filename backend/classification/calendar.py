"""O calendário de um grupo: as tags de evento que a Biblioteca deu a mídias perto do mesmo dia do
ano, em outros anos."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from pydantic import BaseModel

from ..digikam.db import MediaItem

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


@dataclass(frozen=True)
class CalendarIndex:
    """As mídias da Biblioteca com tag do ramo de eventos, separadas por dia do ano."""

    by_day: dict[int, list[tuple[int, str]]]

    @classmethod
    def build(cls, items: Iterable[MediaItem], branch: str | None) -> "CalendarIndex":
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

    def for_span(self, starts_at: datetime | None, ends_at: datetime | None) -> list[CalendarEntry]:
        """As tags dadas a mídias a até 7 dias de algum dia entre `starts_at` e `ends_at`, em anos
        fora dos que o grupo cobre: o grupo da própria Biblioteca nunca entra no calendário dele.
        As mais numerosas primeiro, no máximo 5."""
        if starts_at is None or ends_at is None or not self.by_day:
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
            for year, tag in self.by_day.get(day, ()):
                if year not in group_years:
                    years_by_tag[tag].append(year)
        entries = [
            CalendarEntry(tag=tag, media=len(years), years=sorted(set(years)))
            for tag, years in years_by_tag.items()
        ]
        entries.sort(key=lambda entry: (-entry.media, entry.tag))
        return entries[:MAX_CALENDAR_TAGS]
