import React, { useState, useEffect } from 'react';
import {
  Webhook,
  Key,
  Database,
  Plus,
  RefreshCw,
  CheckCircle2,
  AlertCircle,
  Clock,
  Shield,
  Trash2,
  Copy,
  Check,
  ExternalLink,
  Send,
  Lock,
  Layers,
  ArrowRight,
} from 'lucide-react';
import { integrationService } from '../../services/integrationService';
import {
  APIKeyItem,
  APIKeyCreatedResponse,
  WebhookSubscriptionItem,
  WebhookDeliveryAttemptItem,
  ERPConnectorItem,
  IntegrationStatus,
} from '../../types/integration';
import { useAuth } from '../../context/AuthContext';

type TabType = 'WEBHOOKS' | 'API_KEYS' | 'CONNECTORS';

export const IntegrationsPage: React.FC = () => {
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState<TabType>('WEBHOOKS');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Status & Telemetry
  const [statusInfo, setStatusInfo] = useState<IntegrationStatus | null>(null);

  // Webhooks State
  const [webhooks, setWebhooks] = useState<WebhookSubscriptionItem[]>([]);
  const [isCreateWebhookOpen, setIsCreateWebhookOpen] = useState(false);
  const [newWebhookUrl, setNewWebhookUrl] = useState('');
  const [newWebhookDesc, setNewWebhookDesc] = useState('');
  const [selectedEvents, setSelectedEvents] = useState<string[]>(['document.uploaded', 'approval.requested']);
  const [selectedSubForDeliveries, setSelectedSubForDeliveries] = useState<WebhookSubscriptionItem | null>(null);
  const [deliveryLogs, setDeliveryLogs] = useState<WebhookDeliveryAttemptItem[]>([]);
  const [isDeliveryLogsLoading, setIsDeliveryLogsLoading] = useState(false);

  // API Keys State
  const [apiKeys, setApiKeys] = useState<APIKeyItem[]>([]);
  const [isCreateKeyOpen, setIsCreateKeyOpen] = useState(false);
  const [newKeyName, setNewKeyName] = useState('');
  const [newKeyRole, setNewKeyRole] = useState('SERVICE');
  const [newKeyScopes, setNewKeyScopes] = useState<string[]>(['document:read', 'document:upload']);
  const [newKeyExpiresDays, setNewKeyExpiresDays] = useState<number>(30);
  const [createdKeySecret, setCreatedKeySecret] = useState<APIKeyCreatedResponse | null>(null);
  const [copiedKey, setCopiedKey] = useState(false);

  // ERP Connectors State
  const [connectors, setConnectors] = useState<ERPConnectorItem[]>([]);
  const [isSyncing, setIsSyncing] = useState(false);
  const [syncResult, setSyncResult] = useState<any | null>(null);

  const availableEvents = [
    { id: 'document.uploaded', label: 'document.uploaded (New file ingest)' },
    { id: 'document.processed', label: 'document.processed (OCR/Pipeline complete)' },
    { id: 'invoice.extracted', label: 'invoice.extracted (Header & lines extracted)' },
    { id: 'invoice.reconciliation.completed', label: 'invoice.reconciliation.completed (3-way match finished)' },
    { id: 'invoice.discrepancy.detected', label: 'invoice.discrepancy.detected (Variance flagged)' },
    { id: 'approval.requested', label: 'approval.requested (Sign-off queued)' },
    { id: 'approval.completed', label: 'approval.completed (Manager authorized)' },
    { id: 'workflow.failed', label: 'workflow.failed (Exception or rejection)' },
  ];

  const availableScopes = [
    'document:read',
    'document:upload',
    'ap:review',
    'ap:approve',
    'webhook:manage',
    'erp:sync',
  ];

  useEffect(() => {
    loadAllData();
  }, []);

  const loadAllData = async () => {
    try {
      setLoading(true);
      setError(null);
      const [statusRes, webhooksRes, keysRes, connectorsRes] = await Promise.all([
        integrationService.getStatus(),
        integrationService.listWebhooks(),
        integrationService.listApiKeys(),
        integrationService.listConnectors(),
      ]);
      setStatusInfo(statusRes);
      setWebhooks(webhooksRes);
      setApiKeys(keysRes);
      setConnectors(connectorsRes);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to load integration configurations.');
    } finally {
      setLoading(false);
    }
  };

  const handleCreateWebhook = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newWebhookUrl.trim() || selectedEvents.length === 0) return;
    try {
      setError(null);
      await integrationService.createWebhook({
        target_url: newWebhookUrl.trim(),
        event_types: selectedEvents,
        description: newWebhookDesc.trim() || undefined,
      });
      setSuccessMsg('Webhook subscription registered successfully.');
      setIsCreateWebhookOpen(false);
      setNewWebhookUrl('');
      setNewWebhookDesc('');
      const updated = await integrationService.listWebhooks();
      setWebhooks(updated);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to create webhook subscription.');
    }
  };

  const handleDeleteWebhook = async (id: number) => {
    if (!confirm('Are you sure you want to delete this webhook subscription?')) return;
    try {
      await integrationService.deleteWebhook(id);
      setSuccessMsg('Webhook subscription deleted.');
      setWebhooks(webhooks.filter((w) => w.id !== id));
      if (selectedSubForDeliveries?.id === id) {
        setSelectedSubForDeliveries(null);
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to delete webhook.');
    }
  };

  const handlePingWebhook = async (sub: WebhookSubscriptionItem) => {
    try {
      setError(null);
      const res = await integrationService.pingWebhook(sub.id);
      if (res.status === 'SUCCESS') {
        setSuccessMsg(`Ping delivered successfully! HTTP ${res.http_status_code} in ${res.latency_ms}ms.`);
      } else {
        setError(`Ping delivery failed: ${res.error_message || 'Non-200 response'}`);
      }
      const updated = await integrationService.listWebhooks();
      setWebhooks(updated);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Ping delivery failed.');
    }
  };

  const handleViewDeliveries = async (sub: WebhookSubscriptionItem) => {
    setSelectedSubForDeliveries(sub);
    try {
      setIsDeliveryLogsLoading(true);
      const logs = await integrationService.listDeliveries({ subscription_id: sub.id, limit: 20 });
      setDeliveryLogs(logs);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to load delivery logs.');
    } finally {
      setIsDeliveryLogsLoading(false);
    }
  };

  const handleRetryDelivery = async (deliveryId: number) => {
    try {
      setError(null);
      const newAttempt = await integrationService.retryDelivery(deliveryId);
      setSuccessMsg(`Retry completed with status: ${newAttempt.status}`);
      if (selectedSubForDeliveries) {
        const logs = await integrationService.listDeliveries({
          subscription_id: selectedSubForDeliveries.id,
          limit: 20,
        });
        setDeliveryLogs(logs);
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Delivery retry failed.');
    }
  };

  const handleCreateApiKey = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newKeyName.trim()) return;
    try {
      setError(null);
      const res = await integrationService.createApiKey({
        name: newKeyName.trim(),
        role: newKeyRole,
        scopes: newKeyScopes,
        expires_in_days: newKeyExpiresDays,
      });
      setCreatedKeySecret(res);
      setNewKeyName('');
      const updated = await integrationService.listApiKeys();
      setApiKeys(updated);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to generate API key.');
    }
  };

  const handleRevokeKey = async (keyId: number) => {
    if (!confirm('Are you sure you want to revoke this API key? This will immediately terminate access for any integrated service.')) return;
    try {
      await integrationService.revokeApiKey(keyId);
      setSuccessMsg('API key revoked.');
      const updated = await integrationService.listApiKeys();
      setApiKeys(updated);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to revoke API key.');
    }
  };

  const handleTriggerSync = async (connectorId: string, syncType: string = 'all') => {
    try {
      setIsSyncing(true);
      setSyncResult(null);
      setError(null);
      const res = await integrationService.syncConnector(connectorId, { sync_type: syncType });
      setSyncResult(res);
      setSuccessMsg(`ERP sync completed! ${res.records_synced} records synchronized.`);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'ERP sync failed.');
    } finally {
      setIsSyncing(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Banner */}
      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2.5">
              <div className="p-2 bg-indigo-100 text-indigo-700 rounded-xl">
                <Database className="w-5 h-5" />
              </div>
              <h1 className="text-xl font-bold text-slate-900">Public API & External Integrations</h1>
              <span className="text-xs px-2.5 py-0.5 rounded-full font-bold bg-emerald-100 text-emerald-800">
                v1 Operational
              </span>
            </div>
            <p className="text-xs text-slate-500 mt-1">
              Cryptographic webhook subscriptions, HMAC replay defense, SSRF isolation, API key auth, and ERP connector adapters.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs px-3 py-1 bg-slate-100 rounded-lg text-slate-600 font-mono">
              Rate Limit: {statusInfo?.rate_limiting.limit_per_minute || 120} req/min
            </span>
            <button
              onClick={loadAllData}
              className="p-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl transition-colors"
              title="Refresh integration telemetry"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>
      </div>

      {/* Global Alerts */}
      {successMsg && (
        <div className="p-3.5 bg-emerald-50 border border-emerald-200 rounded-xl text-xs text-emerald-800 font-medium flex items-center justify-between">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
            <span>{successMsg}</span>
          </div>
          <button onClick={() => setSuccessMsg(null)} className="text-emerald-600 hover:text-emerald-800 font-bold">×</button>
        </div>
      )}

      {error && (
        <div className="p-3.5 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-800 font-medium flex items-center justify-between">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-rose-600" />
            <span>{error}</span>
          </div>
          <button onClick={() => setError(null)} className="text-rose-600 hover:text-rose-800 font-bold">×</button>
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="flex border-b border-slate-200 bg-white rounded-t-xl px-4">
        {[
          { key: 'WEBHOOKS', label: `Webhooks (${webhooks.length})`, icon: <Webhook className="w-4 h-4" /> },
          { key: 'API_KEYS', label: `API Keys (${apiKeys.length})`, icon: <Key className="w-4 h-4" /> },
          { key: 'CONNECTORS', label: `ERP Connectors (${connectors.length})`, icon: <Database className="w-4 h-4" /> },
        ].map((tab) => (
          <button
            key={tab.key}
            onClick={() => setActiveTab(tab.key as TabType)}
            className={`flex items-center gap-2 py-3 px-4 text-xs font-semibold border-b-2 transition-colors ${
              activeTab === tab.key
                ? 'border-indigo-600 text-indigo-600'
                : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            {tab.icon}
            <span>{tab.label}</span>
          </button>
        ))}
      </div>

      {/* ------------------------------------------------------------- */}
      {/* TAB 1: WEBHOOKS & SUBSCRIPTIONS                               */}
      {/* ------------------------------------------------------------- */}
      {activeTab === 'WEBHOOKS' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div className="text-xs text-slate-500">
              Webhooks deliver signed events with HMAC-SHA256 signatures, timestamp replay defense, and automatic retry backoff.
            </div>
            <button
              onClick={() => setIsCreateWebhookOpen(true)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl text-xs font-semibold transition-colors shadow-sm"
            >
              <Plus className="w-4 h-4" />
              <span>Register Webhook</span>
            </button>
          </div>

          <div className="grid grid-cols-1 gap-3">
            {webhooks.length === 0 ? (
              <div className="p-8 bg-white border border-slate-200 rounded-2xl text-center text-xs text-slate-400">
                No active webhook subscriptions configured. Register an endpoint to receive real-time domain events.
              </div>
            ) : (
              webhooks.map((sub) => (
                <div
                  key={sub.id}
                  className="p-4 bg-white border border-slate-200 rounded-xl shadow-sm space-y-3"
                >
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-bold text-slate-900">{sub.target_url}</span>
                        <span
                          className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                            sub.is_active
                              ? 'bg-emerald-100 text-emerald-800'
                              : 'bg-rose-100 text-rose-800'
                          }`}
                        >
                          {sub.is_active ? 'ACTIVE' : 'DISABLED'}
                        </span>
                        {sub.consecutive_failure_count > 0 && (
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">
                            {sub.consecutive_failure_count}/{sub.max_consecutive_failures} Failures
                          </span>
                        )}
                      </div>
                      <p className="text-[11px] text-slate-500 mt-0.5">
                        UUID: <code className="font-mono">{sub.subscription_uuid}</code> • Created{' '}
                        {new Date(sub.created_at).toLocaleDateString()}
                      </p>
                    </div>

                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => handlePingWebhook(sub)}
                        className="px-2.5 py-1 text-xs bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg transition-colors flex items-center gap-1"
                        title="Send ping verification event"
                      >
                        <Send className="w-3 h-3" />
                        <span>Ping Test</span>
                      </button>
                      <button
                        onClick={() => handleViewDeliveries(sub)}
                        className="px-2.5 py-1 text-xs bg-indigo-50 hover:bg-indigo-100 text-indigo-700 rounded-lg transition-colors flex items-center gap-1"
                      >
                        <Clock className="w-3 h-3" />
                        <span>Logs</span>
                      </button>
                      <button
                        onClick={() => handleDeleteWebhook(sub.id)}
                        className="p-1.5 text-slate-400 hover:text-rose-600 rounded-lg hover:bg-slate-100 transition-colors"
                        title="Delete subscription"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>

                  {sub.disabled_reason && (
                    <div className="p-2 bg-rose-50 border border-rose-200 rounded-lg text-[11px] text-rose-700">
                      <strong>Auto-Disabled: </strong> {sub.disabled_reason}
                    </div>
                  )}

                  <div className="flex flex-wrap gap-1.5">
                    {sub.event_types.map((ev, i) => (
                      <span
                        key={i}
                        className="px-2 py-0.5 bg-slate-100 border border-slate-200 rounded font-mono text-[10px] text-slate-700"
                      >
                        {ev}
                      </span>
                    ))}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* ------------------------------------------------------------- */}
      {/* TAB 2: API KEYS                                               */}
      {/* ------------------------------------------------------------- */}
      {activeTab === 'API_KEYS' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div className="text-xs text-slate-500">
              API Keys allow authenticated machine-to-machine integrations with explicit permission scopes.
            </div>
            <button
              onClick={() => setIsCreateKeyOpen(true)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl text-xs font-semibold transition-colors shadow-sm"
            >
              <Plus className="w-4 h-4" />
              <span>Generate API Key</span>
            </button>
          </div>

          {createdKeySecret && (
            <div className="p-4 bg-emerald-50 border border-emerald-300 rounded-2xl shadow-sm space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-emerald-900">
                  New API Key Generated: {createdKeySecret.name}
                </span>
                <span className="text-[11px] text-emerald-700">Save this secret key now. It will not be shown again!</span>
              </div>
              <div className="flex items-center gap-2 bg-white p-2.5 rounded-xl border border-emerald-300">
                <code className="font-mono text-xs text-slate-800 flex-1 select-all break-all">
                  {createdKeySecret.raw_key}
                </code>
                <button
                  onClick={() => {
                    navigator.clipboard.writeText(createdKeySecret.raw_key);
                    setCopiedKey(true);
                    setTimeout(() => setCopiedKey(false), 2000);
                  }}
                  className="px-2.5 py-1 text-xs bg-emerald-600 hover:bg-emerald-700 text-white font-semibold rounded-lg flex items-center gap-1 shrink-0"
                >
                  {copiedKey ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                  <span>{copiedKey ? 'Copied' : 'Copy Key'}</span>
                </button>
              </div>
            </div>
          )}

          <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-sm">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase tracking-wider font-semibold text-[10px]">
                <tr>
                  <th className="py-3 px-4">Key Name</th>
                  <th className="py-3 px-4">Prefix</th>
                  <th className="py-3 px-4">Role / Scopes</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Created / Expires</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {apiKeys.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="py-8 text-center text-slate-400">
                      No active API keys found. Click "Generate API Key" to provision an integration token.
                    </td>
                  </tr>
                ) : (
                  apiKeys.map((k) => (
                    <tr key={k.id} className="hover:bg-slate-50/50">
                      <td className="py-3 px-4 font-bold text-slate-900">{k.name}</td>
                      <td className="py-3 px-4 font-mono">{k.key_prefix}••••••••</td>
                      <td className="py-3 px-4">
                        <span className="font-semibold text-slate-800 mr-1.5">{k.role}</span>
                        <span className="text-[10px] text-slate-500 font-mono">({k.scopes.join(', ')})</span>
                      </td>
                      <td className="py-3 px-4">
                        <span
                          className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                            k.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-100 text-slate-600'
                          }`}
                        >
                          {k.is_active ? 'ACTIVE' : 'REVOKED'}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-[11px] text-slate-500">
                        <div>{new Date(k.created_at).toLocaleDateString()}</div>
                        <div className="text-[10px] text-slate-400">
                          {k.expires_at ? `Expires ${new Date(k.expires_at).toLocaleDateString()}` : 'No expiration'}
                        </div>
                      </td>
                      <td className="py-3 px-4 text-right">
                        {k.is_active && (
                          <button
                            onClick={() => handleRevokeKey(k.id)}
                            className="px-2.5 py-1 text-xs text-rose-700 bg-rose-50 hover:bg-rose-100 rounded-lg transition-colors font-semibold"
                          >
                            Revoke
                          </button>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ------------------------------------------------------------- */}
      {/* TAB 3: ERP CONNECTORS                                         */}
      {/* ------------------------------------------------------------- */}
      {activeTab === 'CONNECTORS' && (
        <div className="space-y-4">
          <div className="text-xs text-slate-500">
            Adapter connectors connect your external SAP, NetSuite, or ERP systems without proprietary vendor lock-in.
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {connectors.map((c) => (
              <div
                key={c.connector_id}
                className="p-5 bg-white border border-slate-200 rounded-2xl shadow-sm space-y-4 flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-start justify-between">
                    <div>
                      <h3 className="text-sm font-bold text-slate-900">{c.display_name}</h3>
                      <p className="font-mono text-xs text-slate-400">{c.connector_id}</p>
                    </div>
                    {c.is_mock && (
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200">
                        SIMULATION MODE
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-600 mt-2">
                    Supports two-way sync for vendor master records, purchase order commitments, and general ledger invoice postings.
                  </p>
                </div>

                <div className="pt-3 border-t border-slate-100 flex items-center justify-between">
                  <span className="text-xs text-emerald-700 font-semibold flex items-center gap-1">
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    <span>Ping 200 OK</span>
                  </span>
                  <div className="flex gap-2">
                    <button
                      onClick={() => handleTriggerSync(c.connector_id, 'vendors')}
                      disabled={isSyncing}
                      className="px-2.5 py-1.5 text-xs font-semibold bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg transition-colors"
                    >
                      Sync Vendors
                    </button>
                    <button
                      onClick={() => handleTriggerSync(c.connector_id, 'all')}
                      disabled={isSyncing}
                      className="px-3 py-1.5 text-xs font-bold bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg transition-colors flex items-center gap-1"
                    >
                      <RefreshCw className={`w-3.5 h-3.5 ${isSyncing ? 'animate-spin' : ''}`} />
                      <span>{isSyncing ? 'Syncing...' : 'Sync All'}</span>
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>

          {syncResult && (
            <div className="p-4 bg-white border border-slate-200 rounded-xl shadow-sm space-y-2 text-xs">
              <span className="font-bold text-slate-900">ERP Sync Summary ({syncResult.connector_id}):</span>
              <pre className="p-2.5 bg-slate-50 rounded-lg border border-slate-200 font-mono text-[11px] overflow-x-auto">
                {JSON.stringify(syncResult, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}

      {/* ------------------------------------------------------------- */}
      {/* MODAL: CREATE WEBHOOK SUBSCRIPTION                            */}
      {/* ------------------------------------------------------------- */}
      {isCreateWebhookOpen && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl shadow-xl max-w-lg w-full border border-slate-200 p-6 space-y-4">
            <h3 className="text-sm font-bold text-slate-900">Register Webhook Destination</h3>

            <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 text-[11px] text-amber-900 flex items-start gap-2">
              <Shield className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
              <span>
                <strong>SSRF Protection Enforced: </strong>
                Private IP addresses, loopback endpoints (127.0.0.1, localhost), and cloud metadata services (169.254.169.254) are strictly blocked.
              </span>
            </div>

            <form onSubmit={handleCreateWebhook} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-700 font-bold mb-1">Target Endpoint URL</label>
                <input
                  type="url"
                  required
                  placeholder="https://api.yourcompany.com/webhooks/edip"
                  value={newWebhookUrl}
                  onChange={(e) => setNewWebhookUrl(e.target.value)}
                  className="w-full p-2.5 rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500 font-mono text-xs"
                />
              </div>

              <div>
                <label className="block text-slate-700 font-bold mb-1">Subscribed Event Types</label>
                <div className="space-y-1.5 max-h-36 overflow-y-auto border border-slate-200 rounded-lg p-2.5">
                  {availableEvents.map((ev) => (
                    <label key={ev.id} className="flex items-center gap-2 cursor-pointer hover:bg-slate-50 p-1 rounded">
                      <input
                        type="checkbox"
                        checked={selectedEvents.includes(ev.id)}
                        onChange={(e) => {
                          if (e.target.checked) {
                            setSelectedEvents([...selectedEvents, ev.id]);
                          } else {
                            setSelectedEvents(selectedEvents.filter((x) => x !== ev.id));
                          }
                        }}
                        className="rounded text-indigo-600 focus:ring-indigo-500"
                      />
                      <span className="font-mono text-[11px]">{ev.label}</span>
                    </label>
                  ))}
                </div>
              </div>

              <div>
                <label className="block text-slate-700 font-bold mb-1">Optional Description</label>
                <input
                  type="text"
                  placeholder="SAP S/4HANA Event Pipeline"
                  value={newWebhookDesc}
                  onChange={(e) => setNewWebhookDesc(e.target.value)}
                  className="w-full p-2.5 rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500 text-xs"
                />
              </div>

              <div className="pt-3 flex gap-2 justify-end">
                <button
                  type="button"
                  onClick={() => setIsCreateWebhookOpen(false)}
                  className="px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold rounded-xl text-xs"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={!newWebhookUrl.trim() || selectedEvents.length === 0}
                  className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white font-bold rounded-xl text-xs shadow-sm"
                >
                  Register Destination
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ------------------------------------------------------------- */}
      {/* MODAL: GENERATE API KEY                                       */}
      {/* ------------------------------------------------------------- */}
      {isCreateKeyOpen && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl shadow-xl max-w-lg w-full border border-slate-200 p-6 space-y-4">
            <h3 className="text-sm font-bold text-slate-900">Generate Integration API Key</h3>
            <form onSubmit={handleCreateApiKey} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-700 font-bold mb-1">Key Name / Client System</label>
                <input
                  type="text"
                  required
                  placeholder="NetSuite Ingestion Worker"
                  value={newKeyName}
                  onChange={(e) => setNewKeyName(e.target.value)}
                  className="w-full p-2.5 rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500 text-xs"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-700 font-bold mb-1">Role</label>
                  <select
                    value={newKeyRole}
                    onChange={(e) => setNewKeyRole(e.target.value)}
                    className="w-full p-2.5 rounded-lg border border-slate-300 bg-white text-xs"
                  >
                    <option value="SERVICE">SERVICE (Default Service Role)</option>
                    <option value="ADMIN">ADMIN (Full Administrative Access)</option>
                    <option value="REVIEWER">REVIEWER (Review & Sign-Off Access)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-slate-700 font-bold mb-1">Validity (Days)</label>
                  <input
                    type="number"
                    min={1}
                    max={365}
                    value={newKeyExpiresDays}
                    onChange={(e) => setNewKeyExpiresDays(Number(e.target.value))}
                    className="w-full p-2.5 rounded-lg border border-slate-300 text-xs"
                  />
                </div>
              </div>

              <div>
                <label className="block text-slate-700 font-bold mb-1">Permission Scopes</label>
                <div className="grid grid-cols-2 gap-1.5 border border-slate-200 rounded-lg p-2.5">
                  {availableScopes.map((scope) => (
                    <label key={scope} className="flex items-center gap-2 cursor-pointer p-1 rounded hover:bg-slate-50">
                      <input
                        type="checkbox"
                        checked={newKeyScopes.includes(scope)}
                        onChange={(e) => {
                          if (e.target.checked) {
                            setNewKeyScopes([...newKeyScopes, scope]);
                          } else {
                            setNewKeyScopes(newKeyScopes.filter((s) => s !== scope));
                          }
                        }}
                        className="rounded text-indigo-600 focus:ring-indigo-500"
                      />
                      <span className="font-mono text-[11px]">{scope}</span>
                    </label>
                  ))}
                </div>
              </div>

              <div className="pt-3 flex gap-2 justify-end">
                <button
                  type="button"
                  onClick={() => setIsCreateKeyOpen(false)}
                  className="px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold rounded-xl text-xs"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={!newKeyName.trim()}
                  className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white font-bold rounded-xl text-xs shadow-sm"
                >
                  Generate Key
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ------------------------------------------------------------- */}
      {/* MODAL: DELIVERY ATTEMPTS HISTORY                             */}
      {/* ------------------------------------------------------------- */}
      {selectedSubForDeliveries && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl shadow-xl max-w-3xl w-full border border-slate-200 overflow-hidden flex flex-col max-h-[85vh]">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between bg-slate-50">
              <div>
                <h3 className="text-sm font-bold text-slate-900">
                  Delivery Attempt History ({selectedSubForDeliveries.subscription_uuid})
                </h3>
                <p className="text-xs text-slate-500 font-mono truncate max-w-md">
                  {selectedSubForDeliveries.target_url}
                </p>
              </div>
              <button
                onClick={() => setSelectedSubForDeliveries(null)}
                className="text-slate-400 hover:text-slate-600 font-bold text-lg"
              >
                ×
              </button>
            </div>

            <div className="p-6 overflow-y-auto space-y-3 flex-1">
              {isDeliveryLogsLoading ? (
                <div className="p-8 text-center text-xs text-slate-400">Loading delivery attempts...</div>
              ) : deliveryLogs.length === 0 ? (
                <div className="p-8 text-center text-xs text-slate-400">
                  No delivery attempts logged yet for this webhook subscription.
                </div>
              ) : (
                deliveryLogs.map((log) => (
                  <div
                    key={log.id}
                    className="p-3 bg-slate-50 rounded-xl border border-slate-200 text-xs space-y-2"
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span
                          className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                            log.status === 'SUCCESS'
                              ? 'bg-emerald-100 text-emerald-800'
                              : 'bg-rose-100 text-rose-800'
                          }`}
                        >
                          {log.status} {log.http_status_code ? `(${log.http_status_code})` : ''}
                        </span>
                        <span className="font-mono text-slate-700 font-semibold">{log.event_type}</span>
                        <span className="text-[10px] text-slate-400 font-mono">Attempt #{log.attempt_number}</span>
                      </div>

                      <div className="flex items-center gap-2">
                        <span className="text-[11px] text-slate-400">{log.latency_ms ?? 0}ms</span>
                        {log.status === 'FAILED' && (
                          <button
                            onClick={() => handleRetryDelivery(log.id)}
                            className="px-2 py-0.5 text-[11px] font-semibold bg-indigo-50 hover:bg-indigo-100 text-indigo-700 rounded transition-colors"
                          >
                            Retry
                          </button>
                        )}
                      </div>
                    </div>

                    {log.error_message && (
                      <p className="text-rose-700 text-[11px] font-mono bg-rose-50/50 p-1.5 rounded">
                        {log.error_message}
                      </p>
                    )}

                    <div className="flex items-center justify-between text-[10px] text-slate-400">
                      <span>Event ID: {log.event_id}</span>
                      <span>{new Date(log.created_at).toLocaleString()}</span>
                    </div>
                  </div>
                ))
              )}
            </div>

            <div className="p-4 border-t border-slate-200 bg-slate-50 text-right">
              <button
                onClick={() => setSelectedSubForDeliveries(null)}
                className="px-4 py-2 bg-slate-800 hover:bg-slate-900 text-white rounded-xl text-xs font-semibold"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
