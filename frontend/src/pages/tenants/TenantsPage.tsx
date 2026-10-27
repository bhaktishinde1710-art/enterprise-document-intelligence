import React, { useState, useEffect } from 'react';
import {
  Building2,
  Users,
  HardDrive,
  FileText,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Plus,
  RefreshCw,
  AlertCircle,
  CheckCircle2,
  Clock,
  Lock,
  PauseCircle,
  PlayCircle,
  Trash2,
  Settings,
  ChevronRight,
  ExternalLink,
  Activity,
  Layers,
} from 'lucide-react';
import { tenantService } from '../../services/tenantService';
import {
  TenantItem,
  TenantUsageMetrics,
  TenantMembershipItem,
  SupportAccessSessionItem,
  TenantCreatePayload,
  SupportAccessRequestPayload,
} from '../../types/tenant';
import { useAuth } from '../../context/AuthContext';

type TabType = 'TENANTS' | 'METRICS' | 'SUPPORT_ACCESS';

export const TenantsPage: React.FC = () => {
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState<TabType>('TENANTS');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Tenants data
  const [tenants, setTenants] = useState<TenantItem[]>([]);
  const [selectedTenant, setSelectedTenant] = useState<TenantItem | null>(null);
  const [tenantMetrics, setTenantMetrics] = useState<TenantUsageMetrics | null>(null);
  const [tenantMembers, setTenantMembers] = useState<TenantMembershipItem[]>([]);
  const [supportSessions, setSupportSessions] = useState<SupportAccessSessionItem[]>([]);

  // Create Tenant Modal
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [createForm, setCreateForm] = useState<TenantCreatePayload>({
    tenant_id: '',
    name: '',
    slug: '',
    deployment_profile: 'SAAS',
    max_users: 50,
    max_documents_per_month: 10000,
    max_storage_bytes: 10737418240, // 10 GB
    data_retention_days: 365,
  });

  // Support Access Request Modal
  const [isSupportModalOpen, setIsSupportModalOpen] = useState(false);
  const [supportForm, setSupportForm] = useState<SupportAccessRequestPayload>({
    reason: '',
    ticket_reference: '',
    duration_minutes: 60,
  });
  const [supportTargetTenantId, setSupportTargetTenantId] = useState<string>('');

  // Suspend Modal
  const [isSuspendModalOpen, setIsSuspendModalOpen] = useState(false);
  const [suspendReason, setSuspendReason] = useState('Administrative review pending.');

  useEffect(() => {
    loadTenants();
  }, []);

  const loadTenants = async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await tenantService.listTenants(true);
      setTenants(data);
      if (data.length > 0 && !selectedTenant) {
        selectTenant(data[0]);
      } else if (selectedTenant) {
        const updated = data.find((t) => t.tenant_id === selectedTenant.tenant_id);
        if (updated) {
          selectTenant(updated);
        }
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to load tenant organizations.');
    } finally {
      setLoading(false);
    }
  };

  const selectTenant = async (tenant: TenantItem) => {
    setSelectedTenant(tenant);
    try {
      const [metrics, members, sessions] = await Promise.all([
        tenantService.getUsageMetrics(tenant.tenant_id).catch(() => null),
        tenantService.listMembers(tenant.tenant_id).catch(() => []),
        tenantService.listSupportSessions(tenant.tenant_id).catch(() => []),
      ]);
      setTenantMetrics(metrics);
      setTenantMembers(members);
      setSupportSessions(sessions);
    } catch (err: any) {
      console.error('Failed to load details for tenant', tenant.tenant_id, err);
    }
  };

  const handleCreateTenant = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!createForm.tenant_id || !createForm.name || !createForm.slug) {
      setError('Please fill in all required tenant identifiers.');
      return;
    }
    try {
      setLoading(true);
      const newTenant = await tenantService.createTenant(createForm);
      setSuccessMsg(`Organization '${newTenant.name}' provisioned successfully.`);
      setIsCreateModalOpen(false);
      setCreateForm({
        tenant_id: '',
        name: '',
        slug: '',
        deployment_profile: 'SAAS',
        max_users: 50,
        max_documents_per_month: 10000,
        max_storage_bytes: 10737418240,
        data_retention_days: 365,
      });
      await loadTenants();
      selectTenant(newTenant);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to create organization.');
    } finally {
      setLoading(false);
    }
  };

  const handleToggleSuspend = async () => {
    if (!selectedTenant) return;
    try {
      setLoading(true);
      if (selectedTenant.is_suspended) {
        await tenantService.unsuspendTenant(selectedTenant.tenant_id);
        setSuccessMsg(`Organization '${selectedTenant.name}' has been reactivated.`);
      } else {
        await tenantService.suspendTenant(selectedTenant.tenant_id, suspendReason);
        setSuccessMsg(`Organization '${selectedTenant.name}' has been suspended.`);
      }
      setIsSuspendModalOpen(false);
      await loadTenants();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to update organization status.');
    } finally {
      setLoading(false);
    }
  };

  const handleRequestSupportAccess = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!supportTargetTenantId || !supportForm.reason) {
      setError('Justification reason is required for audited support access.');
      return;
    }
    try {
      setLoading(true);
      const session = await tenantService.requestSupportAccess(supportTargetTenantId, supportForm);
      setSuccessMsg(`Audited support session established: ${session.session_uuid}`);
      setIsSupportModalOpen(false);
      setSupportForm({ reason: '', ticket_reference: '', duration_minutes: 60 });
      if (selectedTenant) {
        selectTenant(selectedTenant);
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to establish support session.');
    } finally {
      setLoading(false);
    }
  };

  const handleRevokeSupport = async (sessionUuid: string) => {
    if (!selectedTenant) return;
    try {
      await tenantService.revokeSupportSession(selectedTenant.tenant_id, sessionUuid);
      setSuccessMsg('Support access session revoked immediately.');
      selectTenant(selectedTenant);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to revoke support session.');
    }
  };

  const handlePurgeRetention = async (dryRun: boolean = true) => {
    if (!selectedTenant) return;
    try {
      const res = await tenantService.purgeRetention(selectedTenant.tenant_id, dryRun);
      setSuccessMsg(res.message);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to execute retention policy purge.');
    }
  };

  const formatBytes = (bytes: number) => {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
  };

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-6">
      {/* Page Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-gray-200 pb-5">
        <div>
          <div className="flex items-center gap-3">
            <div className="p-2 bg-indigo-50 border border-indigo-100 rounded-lg text-indigo-600">
              <Building2 className="w-6 h-6" />
            </div>
            <div>
              <h1 className="text-2xl font-bold text-gray-900">Organizations & SaaS Tenancy</h1>
              <p className="text-sm text-gray-500">
                Logical data isolation boundaries, resource quotas, and audited Global Admin access controls.
              </p>
            </div>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={loadTenants}
            disabled={loading}
            className="inline-flex items-center gap-2 px-3.5 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 shadow-sm transition-colors"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
          <button
            onClick={() => setIsCreateModalOpen(true)}
            className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 shadow-sm transition-colors"
          >
            <Plus className="w-4 h-4" />
            New Organization
          </button>
        </div>
      </div>

      {/* Notifications */}
      {error && (
        <div className="p-4 bg-red-50 border border-red-200 rounded-lg flex items-start gap-3">
          <AlertCircle className="w-5 h-5 text-red-600 flex-shrink-0 mt-0.5" />
          <div className="flex-1">
            <h4 className="text-sm font-semibold text-red-900">Operational Error</h4>
            <p className="text-sm text-red-700 mt-0.5">{error}</p>
          </div>
          <button onClick={() => setError(null)} className="text-red-500 hover:text-red-700 text-sm">
            Dismiss
          </button>
        </div>
      )}

      {successMsg && (
        <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-lg flex items-start gap-3">
          <CheckCircle2 className="w-5 h-5 text-emerald-600 flex-shrink-0 mt-0.5" />
          <div className="flex-1">
            <p className="text-sm font-medium text-emerald-900">{successMsg}</p>
          </div>
          <button onClick={() => setSuccessMsg(null)} className="text-emerald-500 hover:text-emerald-700 text-sm">
            Dismiss
          </button>
        </div>
      )}

      {/* Deployment Profile Architecture Banner */}
      <div className="p-4 bg-gradient-to-r from-slate-900 via-indigo-950 to-slate-900 rounded-xl text-white shadow-md flex flex-col md:flex-row items-start md:items-center justify-between gap-4 border border-indigo-900/50">
        <div className="flex items-center gap-3">
          <div className="p-2.5 bg-indigo-500/20 rounded-lg border border-indigo-400/30 text-indigo-300">
            <ShieldCheck className="w-6 h-6" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-semibold text-base text-white">Multi-Tenant Logical Isolation Active</span>
              <span className="px-2 py-0.5 text-xs font-semibold rounded bg-indigo-500/30 text-indigo-200 border border-indigo-400/40">
                SaaS + Private Profile Ready
              </span>
            </div>
            <p className="text-xs text-slate-300 mt-0.5">
              Strict server-side tenant scoping with PostgreSQL <code className="text-indigo-200">SET LOCAL app.current_tenant_id</code> defense-in-depth on documents, search, and agent executions.
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 text-xs text-slate-300">
          <span className="inline-block w-2.5 h-2.5 rounded-full bg-emerald-400 animate-pulse"></span>
          Air-Gapped & Offline Profile Compatible
        </div>
      </div>

      {/* Tabs */}
      <div className="flex border-b border-gray-200 space-x-8">
        <button
          onClick={() => setActiveTab('TENANTS')}
          className={`py-3 px-1 border-b-2 font-medium text-sm transition-colors flex items-center gap-2 ${
            activeTab === 'TENANTS'
              ? 'border-indigo-600 text-indigo-600'
              : 'border-transparent text-gray-500 hover:text-gray-700'
          }`}
        >
          <Building2 className="w-4 h-4" />
          Organizations & Quotas ({tenants.length})
        </button>
        <button
          onClick={() => setActiveTab('METRICS')}
          className={`py-3 px-1 border-b-2 font-medium text-sm transition-colors flex items-center gap-2 ${
            activeTab === 'METRICS'
              ? 'border-indigo-600 text-indigo-600'
              : 'border-transparent text-gray-500 hover:text-gray-700'
          }`}
        >
          <Activity className="w-4 h-4" />
          Resource Usage & Metering
        </button>
        <button
          onClick={() => setActiveTab('SUPPORT_ACCESS')}
          className={`py-3 px-1 border-b-2 font-medium text-sm transition-colors flex items-center gap-2 ${
            activeTab === 'SUPPORT_ACCESS'
              ? 'border-indigo-600 text-indigo-600'
              : 'border-transparent text-gray-500 hover:text-gray-700'
          }`}
        >
          <Lock className="w-4 h-4" />
          Audited Support Access ({supportSessions.length})
        </button>
      </div>

      {/* Tab 1: Organizations & Quotas */}
      {activeTab === 'TENANTS' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Organizations List */}
          <div className="lg:col-span-1 bg-white border border-gray-200 rounded-xl shadow-sm overflow-hidden">
            <div className="p-4 bg-gray-50/80 border-b border-gray-200 flex items-center justify-between">
              <span className="text-xs font-semibold text-gray-700 uppercase tracking-wider">Tenant Entities</span>
              <span className="text-xs text-gray-500">{tenants.length} registered</span>
            </div>
            <div className="divide-y divide-gray-100 max-h-[600px] overflow-y-auto">
              {tenants.map((t) => {
                const isSelected = selectedTenant?.tenant_id === t.tenant_id;
                return (
                  <div
                    key={t.tenant_id}
                    onClick={() => selectTenant(t)}
                    className={`p-4 cursor-pointer transition-colors flex items-start justify-between ${
                      isSelected ? 'bg-indigo-50/60 border-l-4 border-indigo-600' : 'hover:bg-gray-50'
                    }`}
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-gray-900 text-sm">{t.name}</span>
                        {t.is_suspended && (
                          <span className="px-1.5 py-0.5 text-[10px] font-bold rounded bg-amber-100 text-amber-800">
                            SUSPENDED
                          </span>
                        )}
                        {!t.is_active && (
                          <span className="px-1.5 py-0.5 text-[10px] font-bold rounded bg-red-100 text-red-800">
                            INACTIVE
                          </span>
                        )}
                      </div>
                      <div className="text-xs font-mono text-gray-500">{t.tenant_id}</div>
                      <div className="flex items-center gap-2 text-xs text-gray-500 pt-1">
                        <span className="px-2 py-0.5 rounded bg-gray-100 text-gray-600 text-[11px] font-medium">
                          {t.deployment_profile}
                        </span>
                        <span>{t.data_retention_days}d retention</span>
                      </div>
                    </div>
                    <ChevronRight className={`w-4 h-4 text-gray-400 mt-1 ${isSelected ? 'text-indigo-600' : ''}`} />
                  </div>
                );
              })}
            </div>
          </div>

          {/* Selected Tenant Detailed Card */}
          <div className="lg:col-span-2 space-y-6">
            {selectedTenant ? (
              <div className="bg-white border border-gray-200 rounded-xl shadow-sm p-6 space-y-6">
                <div className="flex items-start justify-between border-b border-gray-100 pb-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="text-xl font-bold text-gray-900">{selectedTenant.name}</h2>
                      <span className="text-xs font-mono text-gray-500 bg-gray-100 px-2 py-0.5 rounded">
                        {selectedTenant.tenant_id}
                      </span>
                    </div>
                    <p className="text-xs text-gray-500 mt-1">
                      Slug: <code className="text-indigo-600">{selectedTenant.slug}</code> &bull; Created: {new Date(selectedTenant.created_at).toLocaleDateString()}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => setIsSuspendModalOpen(true)}
                      className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg border transition-colors ${
                        selectedTenant.is_suspended
                          ? 'bg-emerald-50 text-emerald-700 border-emerald-300 hover:bg-emerald-100'
                          : 'bg-amber-50 text-amber-700 border-amber-300 hover:bg-amber-100'
                      }`}
                    >
                      {selectedTenant.is_suspended ? (
                        <>
                          <PlayCircle className="w-3.5 h-3.5" /> Unsuspend
                        </>
                      ) : (
                        <>
                          <PauseCircle className="w-3.5 h-3.5" /> Suspend
                        </>
                      )}
                    </button>
                    <button
                      onClick={() => {
                        setSupportTargetTenantId(selectedTenant.tenant_id);
                        setIsSupportModalOpen(true);
                      }}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-indigo-700 bg-indigo-50 border border-indigo-200 rounded-lg hover:bg-indigo-100"
                    >
                      <Lock className="w-3.5 h-3.5" /> Support Access
                    </button>
                  </div>
                </div>

                {/* Quota & Limit Badges */}
                <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                  <div className="p-3 bg-gray-50 rounded-lg border border-gray-100">
                    <div className="text-xs text-gray-500 font-medium">Monthly Ingestion Limit</div>
                    <div className="text-lg font-bold text-gray-900 mt-1">
                      {selectedTenant.max_documents_per_month.toLocaleString()} docs
                    </div>
                  </div>
                  <div className="p-3 bg-gray-50 rounded-lg border border-gray-100">
                    <div className="text-xs text-gray-500 font-medium">Storage Quota</div>
                    <div className="text-lg font-bold text-gray-900 mt-1">
                      {formatBytes(selectedTenant.max_storage_bytes)}
                    </div>
                  </div>
                  <div className="p-3 bg-gray-50 rounded-lg border border-gray-100">
                    <div className="text-xs text-gray-500 font-medium">Max User Seats</div>
                    <div className="text-lg font-bold text-gray-900 mt-1">
                      {selectedTenant.max_users} users
                    </div>
                  </div>
                  <div className="p-3 bg-gray-50 rounded-lg border border-gray-100">
                    <div className="text-xs text-gray-500 font-medium">Data Retention</div>
                    <div className="text-lg font-bold text-gray-900 mt-1">
                      {selectedTenant.data_retention_days} days
                    </div>
                  </div>
                </div>

                {/* Suspension Info Banner if Suspended */}
                {selectedTenant.is_suspended && (
                  <div className="p-4 bg-amber-50 border border-amber-200 rounded-lg flex items-start gap-3">
                    <AlertCircle className="w-5 h-5 text-amber-600 flex-shrink-0 mt-0.5" />
                    <div className="text-xs text-amber-900">
                      <span className="font-bold">Tenant Access Suspended: </span>
                      {selectedTenant.suspension_reason || 'Administrative hold placed on this tenant.'}
                    </div>
                  </div>
                )}

                {/* Retention Policy Actions */}
                <div className="p-4 bg-slate-50 border border-slate-200 rounded-lg space-y-2">
                  <div className="flex items-center justify-between">
                    <div>
                      <h4 className="text-xs font-bold text-slate-900 uppercase tracking-wider">
                        Document Retention Enforcement
                      </h4>
                      <p className="text-xs text-slate-500 mt-0.5">
                        Enforces compliance by purging documents past the {selectedTenant.data_retention_days}-day threshold.
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => handlePurgeRetention(true)}
                        className="px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded hover:bg-slate-100"
                      >
                        Dry Run Check
                      </button>
                      <button
                        onClick={() => handlePurgeRetention(false)}
                        className="px-3 py-1.5 text-xs font-medium text-red-700 bg-red-50 border border-red-200 rounded hover:bg-red-100"
                      >
                        Purge Expired Docs
                      </button>
                    </div>
                  </div>
                </div>

                {/* Organization Members */}
                <div className="space-y-3">
                  <h3 className="text-sm font-bold text-gray-900 flex items-center gap-2">
                    <Users className="w-4 h-4 text-gray-600" />
                    Authorized Members ({tenantMembers.length})
                  </h3>
                  <div className="border border-gray-200 rounded-lg overflow-hidden">
                    <table className="min-w-full divide-y divide-gray-200 text-xs">
                      <thead className="bg-gray-50">
                        <tr>
                          <th className="px-4 py-2.5 text-left font-semibold text-gray-600">User</th>
                          <th className="px-4 py-2.5 text-left font-semibold text-gray-600">Email</th>
                          <th className="px-4 py-2.5 text-left font-semibold text-gray-600">Tenant Role</th>
                          <th className="px-4 py-2.5 text-left font-semibold text-gray-600">Default</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-100 bg-white">
                        {tenantMembers.length === 0 ? (
                          <tr>
                            <td colSpan={4} className="px-4 py-3 text-center text-gray-400">
                              No explicit user memberships assigned.
                            </td>
                          </tr>
                        ) : (
                          tenantMembers.map((m) => (
                            <tr key={m.id} className="hover:bg-gray-50">
                              <td className="px-4 py-2 font-medium text-gray-900">{m.username}</td>
                              <td className="px-4 py-2 text-gray-600">{m.email}</td>
                              <td className="px-4 py-2">
                                <span className="px-2 py-0.5 rounded text-[11px] font-semibold bg-indigo-50 text-indigo-700 border border-indigo-100">
                                  {m.tenant_role}
                                </span>
                              </td>
                              <td className="px-4 py-2 text-gray-500">
                                {m.is_default ? (
                                  <span className="text-emerald-600 font-semibold">&bull; Default</span>
                                ) : (
                                  'Secondary'
                                )}
                              </td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            ) : (
              <div className="bg-white border border-gray-200 rounded-xl p-12 text-center text-gray-500">
                <Building2 className="w-12 h-12 text-gray-300 mx-auto mb-3" />
                <p>Select an organization to view quota parameters and governance details.</p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Tab 2: Resource Usage & Metering */}
      {activeTab === 'METRICS' && (
        <div className="space-y-6">
          {tenantMetrics ? (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              {/* Storage Quota Card */}
              <div className="bg-white border border-gray-200 rounded-xl p-6 shadow-sm space-y-4">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <HardDrive className="w-5 h-5 text-indigo-600" />
                    <h3 className="font-bold text-gray-900 text-sm">Storage Consumption</h3>
                  </div>
                  <span className="text-xs font-bold px-2 py-0.5 rounded bg-indigo-50 text-indigo-700">
                    {tenantMetrics.storage_usage_percent}%
                  </span>
                </div>
                <div className="w-full bg-gray-100 rounded-full h-2.5 overflow-hidden">
                  <div
                    className={`h-2.5 rounded-full ${
                      tenantMetrics.storage_usage_percent > 90
                        ? 'bg-red-500'
                        : tenantMetrics.storage_usage_percent > 75
                        ? 'bg-amber-500'
                        : 'bg-indigo-600'
                    }`}
                    style={{ width: `${Math.min(tenantMetrics.storage_usage_percent, 100)}%` }}
                  ></div>
                </div>
                <div className="flex justify-between text-xs text-gray-500">
                  <span>Used: {formatBytes(tenantMetrics.total_storage_bytes)}</span>
                  <span>Limit: {formatBytes(tenantMetrics.max_storage_bytes)}</span>
                </div>
              </div>

              {/* Monthly Document Quota */}
              <div className="bg-white border border-gray-200 rounded-xl p-6 shadow-sm space-y-4">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <FileText className="w-5 h-5 text-emerald-600" />
                    <h3 className="font-bold text-gray-900 text-sm">Monthly Ingestion Docs</h3>
                  </div>
                  <span className="text-xs font-bold px-2 py-0.5 rounded bg-emerald-50 text-emerald-700">
                    {Math.round((tenantMetrics.monthly_documents_count / Math.max(tenantMetrics.max_documents_per_month, 1)) * 100)}%
                  </span>
                </div>
                <div className="w-full bg-gray-100 rounded-full h-2.5 overflow-hidden">
                  <div
                    className="h-2.5 rounded-full bg-emerald-500"
                    style={{
                      width: `${Math.min(
                        (tenantMetrics.monthly_documents_count / Math.max(tenantMetrics.max_documents_per_month, 1)) * 100,
                        100
                      )}%`,
                    }}
                  ></div>
                </div>
                <div className="flex justify-between text-xs text-gray-500">
                  <span>Processed: {tenantMetrics.monthly_documents_count.toLocaleString()}</span>
                  <span>Quota: {tenantMetrics.max_documents_per_month.toLocaleString()} docs</span>
                </div>
              </div>

              {/* User Seats Quota */}
              <div className="bg-white border border-gray-200 rounded-xl p-6 shadow-sm space-y-4">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Users className="w-5 h-5 text-blue-600" />
                    <h3 className="font-bold text-gray-900 text-sm">Active User Seats</h3>
                  </div>
                  <span className="text-xs font-bold px-2 py-0.5 rounded bg-blue-50 text-blue-700">
                    {Math.round((tenantMetrics.active_users_count / Math.max(tenantMetrics.max_users, 1)) * 100)}%
                  </span>
                </div>
                <div className="w-full bg-gray-100 rounded-full h-2.5 overflow-hidden">
                  <div
                    className="h-2.5 rounded-full bg-blue-500"
                    style={{
                      width: `${Math.min(
                        (tenantMetrics.active_users_count / Math.max(tenantMetrics.max_users, 1)) * 100,
                        100
                      )}%`,
                    }}
                  ></div>
                </div>
                <div className="flex justify-between text-xs text-gray-500">
                  <span>Active: {tenantMetrics.active_users_count} users</span>
                  <span>Seat Limit: {tenantMetrics.max_users} users</span>
                </div>
              </div>
            </div>
          ) : (
            <div className="p-8 bg-white border border-gray-200 rounded-xl text-center text-gray-500">
              Select an organization to load live resource metering metrics.
            </div>
          )}
        </div>
      )}

      {/* Tab 3: Audited Support Access */}
      {activeTab === 'SUPPORT_ACCESS' && (
        <div className="space-y-6">
          <div className="bg-white border border-gray-200 rounded-xl shadow-sm p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-gray-100 pb-4">
              <div>
                <h3 className="text-base font-bold text-gray-900 flex items-center gap-2">
                  <ShieldAlert className="w-5 h-5 text-indigo-600" />
                  Active Audited Support Access Sessions
                </h3>
                <p className="text-xs text-gray-500 mt-0.5">
                  Global administrators must request explicit, time-bounded support sessions with audit justifications to access customer tenant data.
                </p>
              </div>
              <button
                onClick={() => {
                  if (selectedTenant) {
                    setSupportTargetTenantId(selectedTenant.tenant_id);
                  }
                  setIsSupportModalOpen(true);
                }}
                className="inline-flex items-center gap-2 px-3.5 py-2 text-xs font-semibold text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 shadow-sm"
              >
                <Plus className="w-4 h-4" />
                Request Support Access
              </button>
            </div>

            <div className="border border-gray-200 rounded-lg overflow-hidden">
              <table className="min-w-full divide-y divide-gray-200 text-xs">
                <thead className="bg-gray-50">
                  <tr>
                    <th className="px-4 py-2.5 text-left font-semibold text-gray-600">Session UUID</th>
                    <th className="px-4 py-2.5 text-left font-semibold text-gray-600">Admin User</th>
                    <th className="px-4 py-2.5 text-left font-semibold text-gray-600">Justification Reason</th>
                    <th className="px-4 py-2.5 text-left font-semibold text-gray-600">Ticket Ref</th>
                    <th className="px-4 py-2.5 text-left font-semibold text-gray-600">Expires At</th>
                    <th className="px-4 py-2.5 text-right font-semibold text-gray-600">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 bg-white">
                  {supportSessions.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-4 text-center text-gray-400">
                        No active support access sessions. Customer tenant data is completely sealed from Global Admins.
                      </td>
                    </tr>
                  ) : (
                    supportSessions.map((s) => (
                      <tr key={s.session_uuid} className="hover:bg-gray-50">
                        <td className="px-4 py-2.5 font-mono text-gray-900">{s.session_uuid}</td>
                        <td className="px-4 py-2.5 font-medium text-gray-800">{s.admin_username}</td>
                        <td className="px-4 py-2.5 text-gray-600 max-w-xs truncate" title={s.reason}>
                          {s.reason}
                        </td>
                        <td className="px-4 py-2.5 font-mono text-gray-500">
                          {s.ticket_reference || 'N/A'}
                        </td>
                        <td className="px-4 py-2.5 text-gray-600">
                          {new Date(s.expires_at).toLocaleTimeString()} ({new Date(s.expires_at).toLocaleDateString()})
                        </td>
                        <td className="px-4 py-2.5 text-right">
                          <button
                            onClick={() => handleRevokeSupport(s.session_uuid)}
                            className="text-red-600 hover:text-red-800 font-semibold"
                          >
                            Revoke
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* Provision New Organization Modal */}
      {isCreateModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="bg-white rounded-xl shadow-xl max-w-md w-full p-6 space-y-4">
            <div className="flex items-center justify-between border-b pb-3">
              <h3 className="text-lg font-bold text-gray-900">Provision Organization</h3>
              <button onClick={() => setIsCreateModalOpen(false)} className="text-gray-400 hover:text-gray-600">
                &times;
              </button>
            </div>
            <form onSubmit={handleCreateTenant} className="space-y-3 text-xs">
              <div>
                <label className="block font-semibold text-gray-700 mb-1">Organization ID</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. acme_corp"
                  value={createForm.tenant_id}
                  onChange={(e) => setCreateForm({ ...createForm, tenant_id: e.target.value })}
                  className="w-full px-3 py-2 border rounded-lg focus:ring-1 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block font-semibold text-gray-700 mb-1">Organization Name</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Acme Corporation"
                  value={createForm.name}
                  onChange={(e) => setCreateForm({ ...createForm, name: e.target.value })}
                  className="w-full px-3 py-2 border rounded-lg focus:ring-1 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block font-semibold text-gray-700 mb-1">URL Slug</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. acme"
                  value={createForm.slug}
                  onChange={(e) => setCreateForm({ ...createForm, slug: e.target.value })}
                  className="w-full px-3 py-2 border rounded-lg focus:ring-1 focus:ring-indigo-500"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-gray-700 mb-1">Max Users</label>
                  <input
                    type="number"
                    value={createForm.max_users}
                    onChange={(e) => setCreateForm({ ...createForm, max_users: parseInt(e.target.value) || 10 })}
                    className="w-full px-3 py-2 border rounded-lg"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-gray-700 mb-1">Monthly Docs</label>
                  <input
                    type="number"
                    value={createForm.max_documents_per_month}
                    onChange={(e) =>
                      setCreateForm({ ...createForm, max_documents_per_month: parseInt(e.target.value) || 1000 })
                    }
                    className="w-full px-3 py-2 border rounded-lg"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-gray-700 mb-1">Retention Days</label>
                  <input
                    type="number"
                    value={createForm.data_retention_days}
                    onChange={(e) =>
                      setCreateForm({ ...createForm, data_retention_days: parseInt(e.target.value) || 365 })
                    }
                    className="w-full px-3 py-2 border rounded-lg"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-gray-700 mb-1">Profile</label>
                  <select
                    value={createForm.deployment_profile}
                    onChange={(e) => setCreateForm({ ...createForm, deployment_profile: e.target.value })}
                    className="w-full px-3 py-2 border rounded-lg"
                  >
                    <option value="SAAS">SaaS Multi-Tenant</option>
                    <option value="PRIVATE">Private Dedicated</option>
                  </select>
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-3 border-t">
                <button
                  type="button"
                  onClick={() => setIsCreateModalOpen(false)}
                  className="px-4 py-2 text-gray-600 bg-gray-100 rounded-lg hover:bg-gray-200"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="px-4 py-2 text-white bg-indigo-600 rounded-lg hover:bg-indigo-700"
                >
                  Provision
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Support Access Request Modal */}
      {isSupportModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="bg-white rounded-xl shadow-xl max-w-md w-full p-6 space-y-4">
            <div className="flex items-center justify-between border-b pb-3">
              <h3 className="text-lg font-bold text-gray-900 flex items-center gap-2">
                <Lock className="w-5 h-5 text-indigo-600" />
                Audited Support Session Request
              </h3>
              <button onClick={() => setIsSupportModalOpen(false)} className="text-gray-400 hover:text-gray-600">
                &times;
              </button>
            </div>
            <form onSubmit={handleRequestSupportAccess} className="space-y-3 text-xs">
              <div>
                <label className="block font-semibold text-gray-700 mb-1">Target Tenant ID</label>
                <input
                  type="text"
                  required
                  value={supportTargetTenantId}
                  onChange={(e) => setSupportTargetTenantId(e.target.value)}
                  className="w-full px-3 py-2 border rounded-lg bg-gray-50"
                />
              </div>
              <div>
                <label className="block font-semibold text-gray-700 mb-1">Audit Justification Reason</label>
                <textarea
                  required
                  rows={3}
                  placeholder="Provide detailed incident, escalation, or support reason..."
                  value={supportForm.reason}
                  onChange={(e) => setSupportForm({ ...supportForm, reason: e.target.value })}
                  className="w-full px-3 py-2 border rounded-lg focus:ring-1 focus:ring-indigo-500"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-gray-700 mb-1">Ticket Reference</label>
                  <input
                    type="text"
                    placeholder="e.g. INC-89241"
                    value={supportForm.ticket_reference || ''}
                    onChange={(e) => setSupportForm({ ...supportForm, ticket_reference: e.target.value })}
                    className="w-full px-3 py-2 border rounded-lg"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-gray-700 mb-1">Duration (Minutes)</label>
                  <input
                    type="number"
                    value={supportForm.duration_minutes}
                    onChange={(e) =>
                      setSupportForm({ ...supportForm, duration_minutes: parseInt(e.target.value) || 60 })
                    }
                    className="w-full px-3 py-2 border rounded-lg"
                  />
                </div>
              </div>
              <div className="p-3 bg-amber-50 border border-amber-200 rounded text-[11px] text-amber-800">
                Notice: All actions taken during this session will be immutably recorded in the security audit log with your Global Admin identity and reason.
              </div>
              <div className="flex justify-end gap-2 pt-3 border-t">
                <button
                  type="button"
                  onClick={() => setIsSupportModalOpen(false)}
                  className="px-4 py-2 text-gray-600 bg-gray-100 rounded-lg hover:bg-gray-200"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="px-4 py-2 text-white bg-indigo-600 rounded-lg hover:bg-indigo-700"
                >
                  Authorize Session
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Suspend Confirmation Modal */}
      {isSuspendModalOpen && selectedTenant && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="bg-white rounded-xl shadow-xl max-w-md w-full p-6 space-y-4">
            <h3 className="text-base font-bold text-gray-900">
              {selectedTenant.is_suspended ? 'Reactivate Organization' : 'Suspend Organization'}
            </h3>
            <p className="text-xs text-gray-600">
              {selectedTenant.is_suspended
                ? `Reactivating organization '${selectedTenant.name}' will restore document access and uploads for all tenant members.`
                : `Suspending organization '${selectedTenant.name}' will immediately block member logins and document operations.`}
            </p>
            {!selectedTenant.is_suspended && (
              <div>
                <label className="block font-semibold text-xs text-gray-700 mb-1">Suspension Reason</label>
                <input
                  type="text"
                  value={suspendReason}
                  onChange={(e) => setSuspendReason(e.target.value)}
                  className="w-full px-3 py-2 text-xs border rounded-lg"
                />
              </div>
            )}
            <div className="flex justify-end gap-2 pt-3 border-t">
              <button
                onClick={() => setIsSuspendModalOpen(false)}
                className="px-4 py-2 text-xs text-gray-600 bg-gray-100 rounded-lg hover:bg-gray-200"
              >
                Cancel
              </button>
              <button
                onClick={handleToggleSuspend}
                disabled={loading}
                className={`px-4 py-2 text-xs font-semibold text-white rounded-lg ${
                  selectedTenant.is_suspended ? 'bg-emerald-600 hover:bg-emerald-700' : 'bg-amber-600 hover:bg-amber-700'
                }`}
              >
                {selectedTenant.is_suspended ? 'Confirm Reactivation' : 'Confirm Suspension'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default TenantsPage;
