import { Navigate, Route, Routes } from 'react-router'

import { useConfig } from '@/api/config'
import { AppLayout } from '@/components/AppLayout'
import { ConfigPage } from '@/pages/config/ConfigPage'
import { DiagnosticsPage } from '@/pages/diagnostics/DiagnosticsPage'
import { TestPage } from '@/pages/test/TestPage'

// Sem config.toml o app abre na Configuração; com ele, no Diagnóstico.
function StartRedirect() {
  const { data } = useConfig()
  if (!data) return null
  return <Navigate to={data.saved ? '/diagnostics' : '/config'} replace />
}

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<StartRedirect />} />
        <Route path="config" element={<ConfigPage />} />
        <Route path="diagnostics" element={<DiagnosticsPage />} />
        <Route path="test" element={<TestPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
