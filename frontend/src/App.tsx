import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { AppLayout } from './components/layout/AppLayout';
import { ProtectedRoute } from './components/rbac/ProtectedRoute';

// Pages
import { LoginPage } from './pages/auth/LoginPage';
import { RegisterPage } from './pages/auth/RegisterPage';
import { DashboardPage } from './pages/dashboard/DashboardPage';
import { DocumentsListPage } from './pages/documents/DocumentsListPage';
import { DocumentUploadPage } from './pages/documents/DocumentUploadPage';
import { DocumentDetailPage } from './pages/documents/DocumentDetailPage';
import { ReviewQueuePage } from './pages/reviews/ReviewQueuePage';
import { ReviewWorkspacePage } from './pages/reviews/ReviewWorkspacePage';
import { ContractsPage } from './pages/contracts/ContractsPage';
import { SearchPage } from './pages/search/SearchPage';
import { DeadlinesPage } from './pages/deadlines/DeadlinesPage';
import { NotificationsPage } from './pages/notifications/NotificationsPage';
import { MonitoringPage } from './pages/monitoring/MonitoringPage';
import { DriftPage } from './pages/monitoring/DriftPage';
import { ModelsPage } from './pages/models/ModelsPage';
import { RetrainingPage } from './pages/models/RetrainingPage';
import { AuditLogsPage } from './pages/audit/AuditLogsPage';
import { UserManagementPage } from './pages/users/UserManagementPage';
import { SettingsPage } from './pages/settings/SettingsPage';
import { APMatchingPage } from './pages/ap/APMatchingPage';
import { AgentWorkspacePage } from './pages/agent/AgentWorkspacePage';
import { MultiAgentCommandCenterPage } from './pages/agent/MultiAgentCommandCenterPage';
import { IntegrationsPage } from './pages/integrations/IntegrationsPage';
import { TenantsPage } from './pages/tenants/TenantsPage';
import { InvestigationCenterPage } from './pages/investigations/InvestigationCenterPage';
import { InvestigationWorkspacePage } from './pages/investigations/InvestigationWorkspacePage';
import { SuppliersPage } from './pages/suppliers/SuppliersPage';
import { AnalyticsPage } from './pages/analytics/AnalyticsPage';
import { FinanceCopilotPage } from './pages/copilot/FinanceCopilotPage';

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          {/* Public Auth Routes */}
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />

          {/* Authenticated Application Shell */}
          <Route element={<ProtectedRoute />}>
            <Route element={<AppLayout />}>
              <Route path="/" element={<Navigate to="/dashboard" replace />} />
              <Route path="/dashboard" element={<DashboardPage />} />
              <Route path="/documents" element={<DocumentsListPage />} />
              <Route path="/documents/:id" element={<DocumentDetailPage />} />
              <Route path="/contracts" element={<ContractsPage />} />
              <Route path="/search" element={<SearchPage />} />
              <Route path="/deadlines" element={<DeadlinesPage />} />
              <Route path="/notifications" element={<NotificationsPage />} />
              <Route path="/accounts-payable" element={<APMatchingPage />} />
              <Route path="/investigations" element={<InvestigationCenterPage />} />
              <Route path="/investigations/:id" element={<InvestigationWorkspacePage />} />
              <Route path="/agents" element={<MultiAgentCommandCenterPage />} />
              <Route path="/multi-agent" element={<MultiAgentCommandCenterPage />} />
              <Route path="/suppliers" element={<SuppliersPage />} />
              <Route path="/analytics" element={<AnalyticsPage />} />
              <Route path="/copilot" element={<FinanceCopilotPage />} />
              <Route path="/agent" element={<AgentWorkspacePage />} />
              <Route path="/settings" element={<SettingsPage />} />

              {/* RBAC Protected: Upload (Admin, Employee) */}
              <Route element={<ProtectedRoute allowedRoles={['ADMIN', 'EMPLOYEE']} />}>
                <Route path="/documents/upload" element={<DocumentUploadPage />} />
              </Route>

              {/* RBAC Protected: Review Queue (Admin, Reviewer) */}
              <Route element={<ProtectedRoute allowedRoles={['ADMIN', 'REVIEWER']} />}>
                <Route path="/reviews" element={<ReviewQueuePage />} />
                <Route path="/reviews/:id" element={<ReviewWorkspacePage />} />
              </Route>

              {/* RBAC Protected: Observability & Drift (Admin, Auditor) */}
              <Route element={<ProtectedRoute allowedRoles={['ADMIN', 'AUDITOR']} />}>
                <Route path="/monitoring" element={<MonitoringPage />} />
                <Route path="/drift" element={<DriftPage />} />
                <Route path="/audit-logs" element={<AuditLogsPage />} />
              </Route>

              {/* RBAC Protected: Admin Only (Models, Retraining, Users) */}
              <Route element={<ProtectedRoute allowedRoles={['ADMIN']} />}>
                <Route path="/models" element={<ModelsPage />} />
                <Route path="/models/retraining" element={<RetrainingPage />} />
                <Route path="/retraining" element={<RetrainingPage />} />
                <Route path="/users" element={<UserManagementPage />} />
                <Route path="/integrations" element={<IntegrationsPage />} />
                <Route path="/tenants" element={<TenantsPage />} />
              </Route>
            </Route>
          </Route>

          {/* Fallback */}
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
};

export default App;
