import { Navigate, Route, Routes } from 'react-router'

import { AppLayout } from '@/layouts/AppLayout'
import { ApplyPage } from '@/pages/ApplyPage'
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

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<StartScreen />} />
        <Route path="config" element={<ConfigPage />} />
        <Route path="diagnostics" element={<DiagnosticsPage />} />
        <Route path="test" element={<TestPage />} />
        <Route path="inventory" element={<InventoryPage />} />
        <Route path="classification" element={<ClassificationPage />} />
        <Route path="review" element={<ReviewPage />} />
        <Route path="apply" element={<ApplyPage />} />
        <Route path="duplicates" element={<DuplicatesPage />} />
        <Route path="history" element={<HistoryPage />} />
        <Route path="trash" element={<TrashPage />} />
        <Route path="evaluation" element={<EvaluationPage />} />
        <Route path="evaluation/runs/:runId" element={<RunReportPage />} />
        <Route path="evaluation/compare/:firstId/:secondId" element={<ComparePage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
