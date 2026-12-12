import { generatePath, Navigate, Route, Routes, useParams } from 'react-router'

import { AppLayout } from '@/layouts/AppLayout'
import { ApplyPage } from '@/pages/ApplyPage'
import { ClassificationLayout } from '@/pages/ClassificationLayout'
import { ClassificationPage } from '@/pages/ClassificationPage'
import { ComparePage } from '@/pages/ComparePage'
import { ConfigPage } from '@/pages/ConfigPage'
import { DiagnosticsPage } from '@/pages/DiagnosticsPage'
import { DuplicatesPage } from '@/pages/DuplicatesPage'
import { EvaluationPage } from '@/pages/EvaluationPage'
import { HistoryPage } from '@/pages/HistoryPage'
import { HomePage } from '@/pages/HomePage'
import { InventoryPage } from '@/pages/InventoryPage'
import { ReviewPage } from '@/pages/ReviewPage'
import { RunReportPage } from '@/pages/RunReportPage'
import { TestPage } from '@/pages/TestPage'
import { TrashPage } from '@/pages/TrashPage'
import { useConfig } from '@/shared/api/config'
import { useQuickDiagnostics } from '@/shared/api/diagnostics'
import { Spinner } from '@/shared/components/ui/spinner'

// Sem config.toml o app abre na Configuração; com alguma checagem em erro, no Diagnóstico;
// senão, na tela Início.
function StartScreen() {
  const { data: config } = useConfig()
  const { data: diagnostics, error } = useQuickDiagnostics(config?.saved === true)

  if (!config) return null
  if (!config.saved) return <Navigate to="/config" replace />
  if (error || diagnostics?.has_errors) return <Navigate to="/diagnostics" replace />
  if (!diagnostics) {
    return (
      <p className="flex items-center gap-2 text-sm text-muted-foreground">
        <Spinner />
        Verificando o ambiente.
      </p>
    )
  }
  return <HomePage />
}

// Os endereços antigos de Testar e Avaliação levam à aba nova, com os parâmetros da rota.
function RedirectTo({ to }: { to: string }) {
  const params = useParams()
  return <Navigate to={generatePath(to, params)} replace />
}

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<StartScreen />} />
        <Route path="config" element={<ConfigPage />} />
        <Route path="diagnostics" element={<DiagnosticsPage />} />
        <Route path="inventory" element={<InventoryPage />} />
        <Route path="classification" element={<ClassificationLayout />}>
          <Route index element={<ClassificationPage />} />
          <Route path="test" element={<TestPage />} />
          <Route path="evaluation" element={<EvaluationPage />} />
          <Route path="evaluation/runs/:runId" element={<RunReportPage />} />
          <Route path="evaluation/compare/:firstId/:secondId" element={<ComparePage />} />
        </Route>
        <Route path="test" element={<RedirectTo to="/classification/test" />} />
        <Route path="evaluation" element={<RedirectTo to="/classification/evaluation" />} />
        <Route
          path="evaluation/runs/:runId"
          element={<RedirectTo to="/classification/evaluation/runs/:runId" />}
        />
        <Route
          path="evaluation/compare/:firstId/:secondId"
          element={<RedirectTo to="/classification/evaluation/compare/:firstId/:secondId" />}
        />
        <Route path="review" element={<ReviewPage />} />
        <Route path="apply" element={<ApplyPage />} />
        <Route path="duplicates" element={<DuplicatesPage />} />
        <Route path="history" element={<HistoryPage />} />
        <Route path="trash" element={<TrashPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
