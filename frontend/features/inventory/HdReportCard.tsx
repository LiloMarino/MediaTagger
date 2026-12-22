import { Link } from 'react-router'

import { useLibraryMode } from '@/shared/api/config'
import type { HdCategory, HdExtensionTotal, HdSummary } from '@/shared/api/hd'
import { SectionHeading } from '@/shared/components/SectionHeading'
import { Alert, AlertDescription } from '@/shared/components/ui/alert'
import { Button } from '@/shared/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/shared/components/ui/card'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/shared/components/ui/table'
import { formatCount, formatDateTime, formatNumber, formatSize } from '@/shared/lib/format'

const CATEGORY_LABELS: Record<HdCategory, string> = {
  photo: 'Fotos',
  video: 'Vídeos',
  document: 'Documentos',
  other: 'Outros arquivos',
}

type ExtensionsTableProps = {
  title: string
  extensions: HdExtensionTotal[]
}

// As extensões de um tipo, da que ocupa mais para a que ocupa menos.
function ExtensionsTable({ title, extensions }: ExtensionsTableProps) {
  return (
    <div className="flex flex-col gap-1">
      <SectionHeading>{title}</SectionHeading>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Extensão</TableHead>
            <TableHead className="text-right">Arquivos</TableHead>
            <TableHead className="text-right">Tamanho</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {extensions.map((item) => (
            <TableRow key={item.extension}>
              <TableCell>{item.extension ? `.${item.extension}` : '(sem extensão)'}</TableCell>
              <TableCell className="text-right tabular-nums">{formatNumber(item.count)}</TableCell>
              <TableCell className="text-right tabular-nums">{formatSize(item.bytes)}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

type HdReportCardProps = {
  summary: HdSummary
}

// O relatório da pasta do HD: quanto há de cada tipo e quanto ocupa, as fotos e os vídeos contra
// a Biblioteca, as extensões e o que não abriu.
export function HdReportCard({ summary }: HdReportCardProps) {
  const mode = useLibraryMode()
  const files = summary.categories.reduce((total, item) => total + item.count, 0)
  const bytes = summary.categories.reduce((total, item) => total + item.bytes, 0)
  const { media } = summary

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          No HD: {formatCount(files, 'arquivo', 'arquivos')}
          {files > 0 && `, ${formatSize(bytes)}`}
        </CardTitle>
        <CardDescription>
          {summary.finished_at
            ? `Último inventário completo desta pasta em ${formatDateTime(summary.finished_at)}.`
            : 'Nenhum inventário completo desta pasta ainda.'}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4 text-sm text-muted-foreground">
        {/* Por tipo */}
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Tipo</TableHead>
              <TableHead className="text-right">Arquivos</TableHead>
              <TableHead className="text-right">Tamanho</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {summary.categories.map((item) => (
              <TableRow key={item.category}>
                <TableCell>{CATEGORY_LABELS[item.category]}</TableCell>
                <TableCell className="text-right tabular-nums">
                  {formatNumber(item.count)}
                </TableCell>
                <TableCell className="text-right tabular-nums">{formatSize(item.bytes)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>

        {/* Fotos e vídeos contra a Biblioteca */}
        {media.total > 0 && (
          <div className="flex flex-col gap-1">
            <SectionHeading>Fotos e vídeos</SectionHeading>
            {media.in_library !== null && media.new !== null && (
              <>
                <p>
                  {formatCount(media.in_library, 'já está', 'já estão')} na Biblioteca como cópia
                  exata.
                </p>
                <p>{formatCount(media.new, 'é nova', 'são novas')}.</p>
              </>
            )}
            {media.failed > 0 && (
              <p>
                {formatCount(media.failed, 'não abriu', 'não abriram')} (lista abaixo) e fica fora
                da comparação.
              </p>
            )}
            {summary.library_compared === false && (
              <Alert>
                <AlertDescription>
                  A comparação com a Biblioteca não aconteceu:{' '}
                  {mode === 'digikam'
                    ? 'o banco do digiKam não está configurado.'
                    : 'a Biblioteca não está configurada.'}
                  <Button variant="link" nativeButton={false} render={<Link to="/config" />}>
                    Abrir a Configuração
                  </Button>
                </AlertDescription>
              </Alert>
            )}
          </div>
        )}

        {/* O que não abriu ao percorrer */}
        {(summary.failed_folders > 0 || summary.failed_entries > 0) && (
          <div className="flex flex-col gap-1">
            {summary.failed_folders > 0 && (
              <p>
                {formatCount(summary.failed_folders, 'pasta não abriu', 'pastas não abriram')} e{' '}
                {summary.failed_folders === 1 ? 'ficou' : 'ficaram'} fora da conta (lista abaixo).
              </p>
            )}
            {summary.failed_entries > 0 && (
              <p>
                {formatCount(summary.failed_entries, 'item não pôde', 'itens não puderam')} ser lido
                ao percorrer (lista abaixo).
              </p>
            )}
          </div>
        )}

        {/* Extensões */}
        {summary.documents.length > 0 && (
          <ExtensionsTable title="Documentos por extensão" extensions={summary.documents} />
        )}
        {summary.others.length > 0 && (
          <ExtensionsTable title="Outros arquivos por extensão" extensions={summary.others} />
        )}
      </CardContent>
    </Card>
  )
}
