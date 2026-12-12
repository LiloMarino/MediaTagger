import type { CalendarEntry } from '@/shared/api/classification'
import { formatCount } from '@/shared/lib/format'

type CalendarNoteProps = {
  calendar: CalendarEntry[]
}

// As tags de evento que o modelo viu perto deste dia do ano, em outros anos.
export function CalendarNote({ calendar }: CalendarNoteProps) {
  if (calendar.length === 0) return null

  return (
    <p className="text-xs text-muted-foreground">
      Perto deste dia:{' '}
      {calendar
        .map(
          (entry) =>
            `${entry.tag} — ${formatCount(entry.media, 'mídia', 'mídias')} em ${entry.years.join(', ')}`,
        )
        .join('; ')}
    </p>
  )
}
