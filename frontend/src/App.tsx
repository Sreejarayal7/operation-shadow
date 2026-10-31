import { QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import AppLayout from './components/layout/AppLayout'
import { ToastProvider } from './components/ui/Toast'
import AuditPage from './features/audit/AuditPage'
import { AuthProvider } from './features/auth/AuthContext'
import AuthPage from './features/auth/AuthPage'
import { ProtectedRoute, PublicOnlyRoute } from './features/auth/RouteGuards'
import CaseDetailPage from './features/cases/CaseDetailPage'
import CasePickerPage from './features/cases/CasePickerPage'
import CasesPage from './features/cases/CasesPage'
import ComponentTestPage from './features/dashboard/ComponentTestPage'
import DashboardPage from './features/dashboard/DashboardPage'
import DatasetsPage from './features/datasets/DatasetsPage'
import EntitiesPage from './features/entities/EntitiesPage'
import EntityDetailPage from './features/entities/EntityDetailPage'
import EvidenceDetailPage from './features/evidence/EvidenceDetailPage'
import EvidencePage from './features/evidence/EvidencePage'
import GraphPage from './features/graph/GraphPage'
import ReviewPage from './features/review/ReviewPage'
import SettingsPage from './features/settings/SettingsPage'
import TimelinePage from './features/timeline/TimelinePage'
import { queryClient } from './lib/queryClient'

const caseSectionPages = [
  { path: 'evidence', title: 'Evidence' },
  { path: 'entities', title: 'Entities' },
  { path: 'graph', title: 'Relationship Graph' },
  { path: 'review', title: 'Review Center' },
  { path: 'timeline', title: 'Timeline' },
]

export default function App() {
  return (
    <ToastProvider>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <BrowserRouter>
            <Routes>
              <Route element={<PublicOnlyRoute />}>
                <Route path="/login" element={<AuthPage />} />
              </Route>
              <Route element={<ProtectedRoute />}>
                <Route element={<AppLayout />}>
                  <Route index element={<DashboardPage />} />
                  <Route path="cases" element={<CasesPage />} />
                  <Route path="cases/:caseId" element={<CaseDetailPage />} />
                  <Route path="cases/:caseId/evidence" element={<EvidencePage />} />
                  <Route path="cases/:caseId/evidence/:evidenceId" element={<EvidenceDetailPage />} />
                  <Route path="cases/:caseId/entities" element={<EntitiesPage />} />
                  <Route path="cases/:caseId/entities/:entityId" element={<EntityDetailPage />} />
                  <Route path="cases/:caseId/review" element={<ReviewPage />} />
                  <Route path="cases/:caseId/graph" element={<GraphPage />} />
                  <Route path="cases/:caseId/timeline" element={<TimelinePage />} />
                  <Route path="audit" element={<AuditPage />} />
                  <Route path="settings" element={<SettingsPage />} />
                  <Route path="datasets" element={<DatasetsPage />} />
                  <Route path="test" element={<ComponentTestPage />} />
                  {caseSectionPages.map(({ path, title }) => (
                    <Route key={path} path={path} element={<CasePickerPage section={path} title={title} />} />
                  ))}
                </Route>
              </Route>
            </Routes>
          </BrowserRouter>
        </AuthProvider>
      </QueryClientProvider>
    </ToastProvider>
  )
}