import { Navigate, Route, Routes } from 'react-router'

import { useConfig } from '@/api/config'
import { useQuickDiagnostics } from '@/api/diagnostics'
import { AppLayout } from '@/components/AppLayout'
import { Spinner } from '@/components/ui/spinner'
import { ApplyPage } from '@/pages/apply/ApplyPage'
import { ClassificationPage } from '@/pages/classification/ClassificationPage'
import { ConfigPage } from '@/pages/config/ConfigPage'
import { DiagnosticsPage } from '@/pages/diagnostics/DiagnosticsPage'
import { DuplicatesPage } from '@/pages/duplicates/DuplicatesPage'
import { ComparePage } from '@/pages/evaluation/ComparePage'
import { EvaluationPage } from '@/pages/evaluation/EvaluationPage'
import { RunReportPage } from '@/pages/evaluation/RunReportPage'
import { HistoryPage } from '@/pages/history/HistoryPage'
import { HomePage } from '@/pages/home/HomePage'
import { InventoryPage } from '@/pages/inventory/InventoryPage'
import { ReviewPage } from '@/pages/review/ReviewPage'
import { TestPage } from '@/pages/test/TestPage'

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
        <Route path="evaluation" element={<EvaluationPage />} />
        <Route path="evaluation/runs/:runId" element={<RunReportPage />} />
        <Route path="evaluation/compare/:firstId/:secondId" element={<ComparePage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
