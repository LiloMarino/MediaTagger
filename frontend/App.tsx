import { generatePath, Navigate, Route, Routes, useLocation, useParams } from 'react-router'

import { AppLayout } from '@/layouts/AppLayout'
import { SetupLayout } from '@/layouts/SetupLayout'
import { ApplyPage } from '@/pages/ApplyPage'
import { ClassificationLayout } from '@/pages/ClassificationLayout'
import { ClassificationPage } from '@/pages/ClassificationPage'
import { CleanupPage } from '@/pages/CleanupPage'
import { CleanupReviewPage } from '@/pages/CleanupReviewPage'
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
import { SetupDigikamPage } from '@/pages/SetupDigikamPage'
import { SetupEventsPage } from '@/pages/SetupEventsPage'
import { SetupFirstMediaPage } from '@/pages/SetupFirstMediaPage'
import { SetupFoldersPage } from '@/pages/SetupFoldersPage'
import { SetupModelPage } from '@/pages/SetupModelPage'
import { SetupModePage } from '@/pages/SetupModePage'
import { TagsPage } from '@/pages/TagsPage'
import { TestPage } from '@/pages/TestPage'
import { TrashPage } from '@/pages/TrashPage'
import { useQuickDiagnostics } from '@/shared/api/diagnostics'
import { useSetup } from '@/shared/api/setup'
import { Checking } from '@/shared/components/Checking'

// Com a configuração completa (o `AppLayout` leva ao assistente quando falta), alguma checagem em
// erro leva ao Diagnóstico; senão, a tela Início. Quem conclui o assistente chega direto ao
// Início (`setupDone`): o servidor do modelo fora do ar, que o assistente deixa passar, fica para
// o Diagnóstico e a Classificação.
function StartScreen() {
  const { state } = useLocation()
  const setupDone = state?.setupDone === true
  const { data: setup, error: setupError, isFetching: checkingSetup } = useSetup()
  // A resposta que o assistente deixou no cache vale só depois de lida de novo.
  const setupReady = setup?.needed === false && !checkingSetup
  const { data: diagnostics, error } = useQuickDiagnostics(setupReady && !setupDone)

  if (setupError) return <Navigate to="/diagnostics" replace />
  if (!setup || checkingSetup) return <Checking />
  if (setupDone) return <HomePage />
  if (error || diagnostics?.has_errors) return <Navigate to="/diagnostics" replace />
  if (!diagnostics) return <Checking />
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
      {/* Assistente de primeiro uso */}
      <Route path="setup" element={<SetupLayout />}>
        <Route index element={<Navigate to="model" replace />} />
        <Route path="model" element={<SetupModelPage />} />
        <Route path="mode" element={<SetupModePage />} />
        <Route path="digikam" element={<SetupDigikamPage />} />
        <Route path="events" element={<SetupEventsPage />} />
        <Route path="folders" element={<SetupFoldersPage />} />
        <Route path="first-media" element={<SetupFirstMediaPage />} />
      </Route>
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
        <Route path="cleanup" element={<CleanupPage />} />
        <Route path="cleanup/review" element={<CleanupReviewPage />} />
        <Route path="history" element={<HistoryPage />} />
        <Route path="tags" element={<TagsPage />} />
        <Route path="trash" element={<TrashPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
