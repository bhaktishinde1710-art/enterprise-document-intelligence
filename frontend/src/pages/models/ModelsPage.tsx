import React, { useState, useEffect } from 'react';
import {
  Layers,
  CheckCircle2,
  ShieldAlert,
  GitCommit,
  GitBranch,
  RefreshCw,
  AlertTriangle,
  XCircle,
  Play,
  Archive,
  RotateCcw,
  Check,
  X,
  Info,
  ChevronRight,
  Activity,
  FileCheck,
  Cpu,
  Database,
  Tag,
  ShieldCheck,
  Sliders,
  HelpCircle,
  Clock,
} from 'lucide-react';
import { Card } from '../../components/common/Card';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';
import { EmptyState } from '../../components/common/EmptyState';
import { useAuth } from '../../context/AuthContext';
import { modelService } from '../../services/modelService';
import {
  ModelSummaryItem,
  ModelVersionItem,
  ModelValidationResult,
  ModelLifecycleState,
} from '../../types/model';

export const ModelsPage: React.FC = () => {
  const { hasRole } = useAuth();
  const isAdmin = hasRole('ADMIN');

  // Registry state
  const [models, setModels] = useState<ModelSummaryItem[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // Selected Model for Version Management Drawer / Modal
  const [selectedModel, setSelectedModel] = useState<ModelSummaryItem | null>(null);
  const [modelVersions, setModelVersions] = useState<ModelVersionItem[]>([]);
  const [loadingVersions, setLoadingVersions] = useState<boolean>(false);

  // Validation State map: version -> ModelValidationResult
  const [validationResults, setValidationResults] = useState<Record<string, ModelValidationResult>>({});
  const [validatingVersion, setValidatingVersion] = useState<string | null>(null);

  // Action Modals State
  const [actionModal, setActionModal] = useState<{
    type: 'promote' | 'rollback' | 'archive' | 'train' | null;
    version?: string;
    targetState?: ModelLifecycleState;
  }>({ type: null });
  const [actionReason, setActionReason] = useState<string>('');
  const [actionLoading, setActionLoading] = useState<boolean>(false);

  // Training form state
  const [trainForm, setTrainForm] = useState({
    datasetVersion: 'v1.0.0-synthetic-base',
    cParameter: 1.0,
    maxFeatures: 5000,
    description: 'Candidate classifier fine-tuning run',
  });

  // Fetch registered models
  const fetchModels = async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await modelService.getModels();
      setModels(res.models || []);
    } catch (err: any) {
      console.error('Failed to load models:', err);
      setError(err?.response?.data?.detail || 'Failed to connect to Model Registry service.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchModels();
  }, []);

  // Fetch versions when a model is selected
  const openVersionDrawer = async (model: ModelSummaryItem) => {
    setSelectedModel(model);
    try {
      setLoadingVersions(true);
      const res = await modelService.getModelVersions(model.model_name);
      setModelVersions(res.versions || []);
    } catch (err: any) {
      console.error('Failed to load model versions:', err);
      setError(err?.response?.data?.detail || 'Failed to load model versions.');
    } finally {
      setLoadingVersions(false);
    }
  };

  const closeVersionDrawer = () => {
    setSelectedModel(null);
    setModelVersions([]);
    setValidationResults({});
  };

  // Run Pre-flight Artifact Validation
  const handleValidateVersion = async (modelName: string, version: string) => {
    try {
      setValidatingVersion(version);
      const result = await modelService.validateModelVersion(modelName, version);
      setValidationResults((prev) => ({ ...prev, [version]: result }));
      if (result.passed) {
        setSuccessMessage(`Validation PASSED for ${version}: All artifacts intact and inference smoke test passed.`);
      } else {
        setError(`Validation FAILED for ${version}: ${result.errors.join('; ')}`);
      }
    } catch (err: any) {
      console.error('Validation error:', err);
      setError(err?.response?.data?.detail || 'Validation execution failed.');
    } finally {
      setValidatingVersion(null);
    }
  };

  // Handle Promotion
  const handlePromote = async () => {
    if (!selectedModel || !actionModal.version || !actionModal.targetState) return;
    try {
      setActionLoading(true);
      setError(null);
      await modelService.promoteModelVersion(selectedModel.model_name, actionModal.version, {
        target_state: actionModal.targetState,
        reason: actionReason || `Admin promotion to ${actionModal.targetState}`,
      });
      setSuccessMessage(
        `Successfully transitioned ${selectedModel.model_name}:${actionModal.version} to ${actionModal.targetState}.`
      );
      setActionModal({ type: null });
      setActionReason('');
      // Refresh drawer and cards
      await openVersionDrawer(selectedModel);
      await fetchModels();
    } catch (err: any) {
      console.error('Promotion failed:', err);
      setError(err?.response?.data?.detail || 'Model promotion failed.');
    } finally {
      setActionLoading(false);
    }
  };

  // Handle Rollback
  const handleRollback = async () => {
    if (!selectedModel || !actionModal.version) return;
    try {
      setActionLoading(true);
      setError(null);
      await modelService.rollbackModelVersion(
        selectedModel.model_name,
        actionModal.version,
        actionReason || `Admin manual rollback to ${actionModal.version}`
      );
      setSuccessMessage(`Successfully rolled back ${selectedModel.model_name} to version ${actionModal.version}.`);
      setActionModal({ type: null });
      setActionReason('');
      await openVersionDrawer(selectedModel);
      await fetchModels();
    } catch (err: any) {
      console.error('Rollback failed:', err);
      setError(err?.response?.data?.detail || 'Rollback operation failed.');
    } finally {
      setActionLoading(false);
    }
  };

  // Handle Archive
  const handleArchive = async () => {
    if (!selectedModel || !actionModal.version) return;
    try {
      setActionLoading(true);
      setError(null);
      await modelService.archiveModelVersion(selectedModel.model_name, actionModal.version);
      setSuccessMessage(`Archived version ${actionModal.version} of ${selectedModel.model_name}.`);
      setActionModal({ type: null });
      setActionReason('');
      await openVersionDrawer(selectedModel);
      await fetchModels();
    } catch (err: any) {
      console.error('Archive failed:', err);
      setError(err?.response?.data?.detail || 'Archive operation failed.');
    } finally {
      setActionLoading(false);
    }
  };

  // Handle Training Candidate Model
  const handleTrainCandidate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setActionLoading(true);
      setError(null);
      const res = await modelService.trainCandidateModel({
        dataset_version: trainForm.datasetVersion,
        c_parameter: Number(trainForm.cParameter),
        max_features: Number(trainForm.maxFeatures),
        description: trainForm.description,
      });
      setSuccessMessage(
        `Candidate training finished! Version ${res.version} registered in MLflow under experiment. Note: Candidate requires validation and explicit approval before deployment.`
      );
      setActionModal({ type: null });
      await fetchModels();
      if (selectedModel && selectedModel.model_name === 'document-classifier-tfidf-lr') {
        await openVersionDrawer(selectedModel);
      }
    } catch (err: any) {
      console.error('Candidate training failed:', err);
      setError(err?.response?.data?.detail || 'Candidate training failed.');
    } finally {
      setActionLoading(false);
    }
  };

  const getLifecycleBadge = (state: ModelLifecycleState) => {
    switch (state) {
      case 'ACTIVE':
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold bg-emerald-100 text-emerald-800 border border-emerald-300">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-600 mr-1.5 animate-pulse" />
            ACTIVE
          </span>
        );
      case 'APPROVED':
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold bg-blue-100 text-blue-800 border border-blue-300">
            <CheckCircle2 className="w-3 h-3 mr-1 text-blue-600" />
            APPROVED
          </span>
        );
      case 'CANDIDATE':
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold bg-amber-100 text-amber-800 border border-amber-300">
            <Clock className="w-3 h-3 mr-1 text-amber-600" />
            CANDIDATE
          </span>
        );
      case 'ARCHIVED':
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold bg-slate-100 text-slate-600 border border-slate-300">
            <Archive className="w-3 h-3 mr-1 text-slate-500" />
            ARCHIVED
          </span>
        );
      default:
        return <Badge variant="neutral">{state}</Badge>;
    }
  };

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2">
            <h1 className="text-xl font-bold text-slate-900">Model Registry & Governance</h1>
            <Badge variant="role">MLflow Integrated</Badge>
            {isAdmin && <Badge variant="role">ADMIN PRIVILEGED</Badge>}
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Enterprise MLflow model tracking, DVC dataset lineage, artifact pre-flight validation, and approval-gated deployments.
          </p>
        </div>

        <div className="flex items-center space-x-2">
          <Button
            variant="outline"
            size="sm"
            onClick={fetchModels}
            isLoading={loading}
            leftIcon={<RefreshCw className="w-3.5 h-3.5" />}
          >
            Refresh
          </Button>

          {isAdmin && (
            <Button
              variant="primary"
              size="sm"
              onClick={() => setActionModal({ type: 'train' })}
              leftIcon={<Play className="w-3.5 h-3.5" />}
            >
              Train Candidate Model
            </Button>
          )}
        </div>
      </div>

      {/* Prominent Synthetic Dataset Disclaimer Banner */}
      <div className="bg-amber-50 border-l-4 border-amber-500 p-4 rounded-r-xl shadow-xs">
        <div className="flex items-start">
          <AlertTriangle className="w-5 h-5 text-amber-600 mt-0.5 mr-3 shrink-0" />
          <div className="text-xs text-amber-900 space-y-1">
            <p className="font-bold">Synthetic Baseline Evaluation Disclaimer</p>
            <p>
              The baseline classifier (<code className="bg-amber-100 px-1 py-0.5 rounded font-mono">document-classifier-tfidf-lr:v1.0.0</code>) was trained and evaluated on a synthetic dataset (<strong>360 samples, v1.0.0-synthetic-base</strong>). It lacks real-world scanned document degradation, sensor noise, and human handwriting. Performance metrics reflect synthetic distributions and must be validated against vetted production enterprise data prior to mission-critical dependency.
            </p>
          </div>
        </div>
      </div>

      {/* Notifications / Alerts */}
      {error && (
        <div className="bg-rose-50 border border-rose-200 text-rose-800 px-4 py-3 rounded-lg text-xs flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <XCircle className="w-4 h-4 text-rose-600 shrink-0" />
            <span>{error}</span>
          </div>
          <button onClick={() => setError(null)} className="text-rose-500 hover:text-rose-700">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {successMessage && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 px-4 py-3 rounded-lg text-xs flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            <span>{successMessage}</span>
          </div>
          <button onClick={() => setSuccessMessage(null)} className="text-emerald-500 hover:text-emerald-700">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Registry Summary KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-xs flex items-center space-x-3">
          <div className="w-10 h-10 rounded-lg bg-indigo-50 border border-indigo-100 flex items-center justify-center text-indigo-600">
            <Layers className="w-5 h-5" />
          </div>
          <div>
            <p className="text-[11px] font-medium text-slate-500 uppercase tracking-wider">Registered Models</p>
            <p className="text-lg font-bold text-slate-800">{models.length}</p>
          </div>
        </div>

        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-xs flex items-center space-x-3">
          <div className="w-10 h-10 rounded-lg bg-emerald-50 border border-emerald-100 flex items-center justify-center text-emerald-600">
            <CheckCircle2 className="w-5 h-5" />
          </div>
          <div>
            <p className="text-[11px] font-medium text-slate-500 uppercase tracking-wider">Active Deployments</p>
            <p className="text-lg font-bold text-slate-800">
              {models.filter((m) => m.active_version).length}
            </p>
          </div>
        </div>

        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-xs flex items-center space-x-3">
          <div className="w-10 h-10 rounded-lg bg-amber-50 border border-amber-100 flex items-center justify-center text-amber-600">
            <GitBranch className="w-5 h-5" />
          </div>
          <div>
            <p className="text-[11px] font-medium text-slate-500 uppercase tracking-wider">Candidate Versions</p>
            <p className="text-lg font-bold text-slate-800">
              {models.filter((m) => m.candidate_version).length}
            </p>
          </div>
        </div>

        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-xs flex items-center space-x-3">
          <div className="w-10 h-10 rounded-lg bg-sky-50 border border-sky-100 flex items-center justify-center text-sky-600">
            <Database className="w-5 h-5" />
          </div>
          <div>
            <p className="text-[11px] font-medium text-slate-500 uppercase tracking-wider">MLflow Tracking</p>
            <p className="text-xs font-semibold text-emerald-700">SQLite Backend Active</p>
          </div>
        </div>
      </div>

      {/* Model Cards Grid */}
      {loading ? (
        <LoadingSpinner message="Loading Model Registry entries and MLflow experiments..." />
      ) : models.length === 0 ? (
        <EmptyState
          title="No Models Registered"
          description="Initialize default platform models or connect an active MLflow tracking server."
          action={
            <Button variant="outline" size="sm" onClick={fetchModels}>
              Refresh Registry
            </Button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {models.map((m) => {
            const hasMetrics = m.active_metrics && m.active_metrics.macro_f1 !== null && m.active_metrics.macro_f1 !== undefined;
            return (
              <Card
                key={m.model_name}
                title={m.model_name}
                subtitle={m.framework}
                className="flex flex-col justify-between hover:shadow-md transition-shadow"
              >
                <div className="space-y-3.5 text-xs">
                  <p className="text-slate-600 text-[11px] line-clamp-2 min-h-[32px]">{m.description}</p>

                  <div className="flex items-center justify-between py-1 border-b border-slate-100">
                    <span className="text-slate-500 font-medium">Task Type</span>
                    <span className="font-semibold text-slate-800">{m.task_type}</span>
                  </div>

                  <div className="flex items-center justify-between py-1 border-b border-slate-100">
                    <span className="text-slate-500 font-medium">Active Production</span>
                    {m.active_version ? (
                      <span className="inline-flex items-center font-mono font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200">
                        {m.active_version}
                      </span>
                    ) : (
                      <span className="text-slate-400 italic">None</span>
                    )}
                  </div>

                  <div className="flex items-center justify-between py-1 border-b border-slate-100">
                    <span className="text-slate-500 font-medium">Candidate Version</span>
                    {m.candidate_version ? (
                      <span className="inline-flex items-center font-mono font-bold text-amber-700 bg-amber-50 px-2 py-0.5 rounded border border-amber-200">
                        {m.candidate_version}
                      </span>
                    ) : (
                      <span className="text-slate-400 italic">None</span>
                    )}
                  </div>

                  <div className="flex items-center justify-between py-1 border-b border-slate-100">
                    <span className="text-slate-500 font-medium">Evaluation Macro F1</span>
                    {hasMetrics ? (
                      <span className="font-bold text-emerald-600">
                        {((m.active_metrics?.macro_f1 || 0) * 100).toFixed(1)}%
                      </span>
                    ) : (
                      <span className="text-slate-400 italic text-[11px]">Metrics Unavailable</span>
                    )}
                  </div>

                  <div className="flex items-center justify-between py-1 border-b border-slate-100">
                    <span className="text-slate-500 font-medium">Dataset Lineage</span>
                    <span className="font-mono text-[10px] text-slate-600 bg-slate-100 px-1.5 py-0.5 rounded">
                      {m.dataset_version || 'v1.0.0-synthetic-base'}
                    </span>
                  </div>

                  <div className="pt-2">
                    <Button
                      variant="outline"
                      size="sm"
                      className="w-full justify-between"
                      onClick={() => openVersionDrawer(m)}
                      rightIcon={<ChevronRight className="w-4 h-4" />}
                    >
                      <span>Manage Versions ({m.total_versions})</span>
                    </Button>
                  </div>
                </div>
              </Card>
            );
          })}
        </div>
      )}

      {/* Model Versions Management Modal / Drawer */}
      {selectedModel && (
        <div className="fixed inset-0 z-50 overflow-y-auto bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-4xl w-full max-h-[90vh] overflow-hidden shadow-2xl flex flex-col border border-slate-200">
            {/* Modal Header */}
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between bg-slate-50">
              <div className="flex items-center space-x-3">
                <div className="w-9 h-9 rounded-lg bg-brand-100 text-brand-700 flex items-center justify-center font-bold">
                  <Layers className="w-5 h-5" />
                </div>
                <div>
                  <div className="flex items-center space-x-2">
                    <h2 className="text-base font-bold text-slate-900">{selectedModel.model_name}</h2>
                    <Badge variant="neutral">{selectedModel.task_type}</Badge>
                    <span className="text-xs text-slate-400">• {selectedModel.framework}</span>
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5">{selectedModel.description}</p>
                </div>
              </div>
              <button
                onClick={closeVersionDrawer}
                className="text-slate-400 hover:text-slate-600 p-1.5 rounded-lg hover:bg-slate-200/60 transition-colors"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Modal Body */}
            <div className="p-6 overflow-y-auto space-y-6 flex-1">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-bold text-slate-800">Version History & Lifecycle States</h3>
                  <p className="text-xs text-slate-500">
                    Track MLflow runs, test artifact compatibility, and approve production promotions.
                  </p>
                </div>
                <div className="flex items-center space-x-2">
                  <span className="text-xs text-slate-400 font-medium">
                    Total: {modelVersions.length} versions
                  </span>
                </div>
              </div>

              {loadingVersions ? (
                <LoadingSpinner message="Fetching model versions from database and MLflow registry..." />
              ) : modelVersions.length === 0 ? (
                <EmptyState
                  title="No Registered Versions Found"
                  description="No versions exist yet for this model architecture."
                />
              ) : (
                <div className="space-y-4">
                  {modelVersions.map((ver) => {
                    const validation = validationResults[ver.version];
                    const isValidating = validatingVersion === ver.version;
                    const hasMetrics = ver.metrics && ver.metrics.macro_f1 !== null && ver.metrics.macro_f1 !== undefined;

                    return (
                      <div
                        key={ver.version}
                        className={`p-4 rounded-xl border transition-all ${
                          ver.is_active
                            ? 'bg-emerald-50/40 border-emerald-300 ring-1 ring-emerald-200'
                            : ver.lifecycle_state === 'CANDIDATE'
                            ? 'bg-amber-50/30 border-amber-200'
                            : 'bg-white border-slate-200'
                        }`}
                      >
                        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 pb-3 border-b border-slate-100">
                          <div className="flex items-center space-x-3">
                            <span className="font-mono text-sm font-bold text-slate-900 bg-white px-2.5 py-1 rounded-md border border-slate-200 shadow-2xs">
                              {ver.version}
                            </span>
                            {getLifecycleBadge(ver.lifecycle_state)}
                            {ver.is_active && (
                              <span className="text-[10px] uppercase font-bold text-emerald-700 bg-emerald-100 px-2 py-0.5 rounded-full">
                                Active Serving
                              </span>
                            )}
                          </div>

                          <div className="flex items-center space-x-2 text-xs text-slate-500">
                            <span>Created: {new Date(ver.created_at).toLocaleDateString()}</span>
                            {ver.dataset_version && (
                              <span className="bg-slate-100 px-2 py-0.5 rounded font-mono text-[10px] text-slate-600">
                                DVC: {ver.dataset_version}
                              </span>
                            )}
                          </div>
                        </div>

                        {/* Metrics & Parameters Breakdown */}
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 py-3 text-xs">
                          <div className="bg-slate-50 p-2.5 rounded-lg border border-slate-100">
                            <span className="text-[10px] text-slate-400 font-medium block">Macro F1</span>
                            <span className="font-bold text-slate-800">
                              {hasMetrics ? `${((ver.metrics?.macro_f1 || 0) * 100).toFixed(1)}%` : 'Unavailable'}
                            </span>
                          </div>

                          <div className="bg-slate-50 p-2.5 rounded-lg border border-slate-100">
                            <span className="text-[10px] text-slate-400 font-medium block">Accuracy</span>
                            <span className="font-bold text-slate-800">
                              {hasMetrics ? `${((ver.metrics?.accuracy || 0) * 100).toFixed(1)}%` : 'Unavailable'}
                            </span>
                          </div>

                          <div className="bg-slate-50 p-2.5 rounded-lg border border-slate-100">
                            <span className="text-[10px] text-slate-400 font-medium block">Latency</span>
                            <span className="font-bold text-slate-800">
                              {ver.metrics?.inference_latency_ms
                                ? `${ver.metrics.inference_latency_ms.toFixed(1)} ms`
                                : '—'}
                            </span>
                          </div>

                          <div className="bg-slate-50 p-2.5 rounded-lg border border-slate-100">
                            <span className="text-[10px] text-slate-400 font-medium block">Run ID / Lineage</span>
                            <span className="font-mono text-[10px] text-slate-600 truncate block">
                              {ver.run_id ? ver.run_id.slice(0, 10) + '...' : 'baseline-seed'}
                            </span>
                          </div>
                        </div>

                        {/* Artifact Validation Results Card (if run) */}
                        {validation && (
                          <div
                            className={`p-3 rounded-lg text-xs mb-3 border ${
                              validation.passed
                                ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
                                : 'bg-rose-50 border-rose-200 text-rose-900'
                            }`}
                          >
                            <div className="flex items-center justify-between font-semibold mb-1">
                              <span className="flex items-center space-x-1.5">
                                {validation.passed ? (
                                  <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                                ) : (
                                  <XCircle className="w-4 h-4 text-rose-600" />
                                )}
                                <span>
                                  Pre-flight Validation {validation.passed ? 'PASSED' : 'FAILED'} (
                                  {validation.latency_ms?.toFixed(1)} ms)
                                </span>
                              </span>
                            </div>

                            <div className="space-y-1 mt-2 text-[11px]">
                              {validation.checks.map((chk, idx) => (
                                <div key={idx} className="flex items-center justify-between">
                                  <span>{chk.check_name}</span>
                                  <span
                                    className={`font-semibold ${
                                      chk.status === 'PASSED' ? 'text-emerald-700' : 'text-rose-700'
                                    }`}
                                  >
                                    {chk.status} {chk.detail ? `(${chk.detail})` : ''}
                                  </span>
                                </div>
                              ))}
                            </div>

                            {validation.errors && validation.errors.length > 0 && (
                              <div className="mt-2 pt-2 border-t border-rose-200 text-rose-700 font-medium">
                                Errors: {validation.errors.join('; ')}
                              </div>
                            )}
                          </div>
                        )}

                        {/* Action Bar for Version */}
                        <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100">
                          {/* Validation Trigger */}
                          <Button
                            variant="outline"
                            size="sm"
                            isLoading={isValidating}
                            onClick={() => handleValidateVersion(selectedModel.model_name, ver.version)}
                            leftIcon={<ShieldCheck className="w-3.5 h-3.5" />}
                          >
                            Run Validation
                          </Button>

                          {/* Governance Operations (Admin only) */}
                          {isAdmin ? (
                            <div className="flex items-center space-x-2">
                              {/* If Candidate -> Can Approve or Promote */}
                              {ver.lifecycle_state === 'CANDIDATE' && (
                                <>
                                  <Button
                                    variant="outline"
                                    size="sm"
                                    onClick={() =>
                                      setActionModal({
                                        type: 'promote',
                                        version: ver.version,
                                        targetState: 'APPROVED',
                                      })
                                    }
                                    leftIcon={<Check className="w-3.5 h-3.5 text-blue-600" />}
                                  >
                                    Approve
                                  </Button>

                                  <Button
                                    variant="primary"
                                    size="sm"
                                    onClick={() =>
                                      setActionModal({
                                        type: 'promote',
                                        version: ver.version,
                                        targetState: 'ACTIVE',
                                      })
                                    }
                                    leftIcon={<Play className="w-3.5 h-3.5" />}
                                  >
                                    Promote to Active
                                  </Button>
                                </>
                              )}

                              {/* If Approved -> Can Promote to Active */}
                              {ver.lifecycle_state === 'APPROVED' && (
                                <Button
                                  variant="primary"
                                  size="sm"
                                  onClick={() =>
                                    setActionModal({
                                      type: 'promote',
                                      version: ver.version,
                                      targetState: 'ACTIVE',
                                    })
                                  }
                                  leftIcon={<Play className="w-3.5 h-3.5" />}
                                >
                                  Deploy to Active
                                </Button>
                              )}

                              {/* If not Active -> Can Rollback/Revert to this version */}
                              {!ver.is_active && ver.lifecycle_state !== 'ARCHIVED' && (
                                <Button
                                  variant="outline"
                                  size="sm"
                                  onClick={() =>
                                    setActionModal({
                                      type: 'rollback',
                                      version: ver.version,
                                    })
                                  }
                                  leftIcon={<RotateCcw className="w-3.5 h-3.5" />}
                                >
                                  Rollback Here
                                </Button>
                              )}

                              {/* Archive option for non-active */}
                              {!ver.is_active && ver.lifecycle_state !== 'ARCHIVED' && (
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  onClick={() =>
                                    setActionModal({
                                      type: 'archive',
                                      version: ver.version,
                                    })
                                  }
                                  leftIcon={<Archive className="w-3.5 h-3.5 text-slate-400" />}
                                >
                                  Archive
                                </Button>
                              )}
                            </div>
                          ) : (
                            <span className="text-[11px] text-slate-400 italic">
                              Admin authorization required for promotion or rollback.
                            </span>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Modal Footer */}
            <div className="px-6 py-3 border-t border-slate-200 bg-slate-50 flex items-center justify-between">
              <span className="text-[11px] text-slate-500">
                Active deployments dynamically reload the inference engine without platform downtime.
              </span>
              <Button variant="outline" size="sm" onClick={closeVersionDrawer}>
                Close
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Confirmation Modal for Promotion / Rollback / Archive */}
      {actionModal.type && actionModal.type !== 'train' && (
        <div className="fixed inset-0 z-60 overflow-y-auto bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-md w-full shadow-2xl p-6 border border-slate-200 space-y-4">
            <div className="flex items-center space-x-3">
              <div
                className={`w-10 h-10 rounded-lg flex items-center justify-center font-bold ${
                  actionModal.type === 'promote'
                    ? 'bg-blue-50 text-blue-600'
                    : actionModal.type === 'rollback'
                    ? 'bg-amber-50 text-amber-600'
                    : 'bg-rose-50 text-rose-600'
                }`}
              >
                {actionModal.type === 'promote' ? (
                  <CheckCircle2 className="w-5 h-5" />
                ) : actionModal.type === 'rollback' ? (
                  <RotateCcw className="w-5 h-5" />
                ) : (
                  <Archive className="w-5 h-5" />
                )}
              </div>
              <div>
                <h3 className="text-sm font-bold text-slate-900 capitalize">
                  Confirm {actionModal.type}: {selectedModel?.model_name}:{actionModal.version}
                </h3>
                <p className="text-xs text-slate-500">
                  {actionModal.type === 'promote' &&
                    `Target State: ${actionModal.targetState}. Runs pre-flight validation checks automatically.`}
                  {actionModal.type === 'rollback' &&
                    `Reverts active serving to this version and reloads classifier engine.`}
                  {actionModal.type === 'archive' &&
                    `Marks this version as archived. It will no longer appear in candidate lists.`}
                </p>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Change Reason / Governance Notes
              </label>
              <textarea
                value={actionReason}
                onChange={(e) => setActionReason(e.target.value)}
                placeholder="Enter justification for model governance audit logs..."
                rows={3}
                className="w-full text-xs p-2.5 border border-slate-300 rounded-lg focus:ring-2 focus:ring-brand-500 focus:outline-none"
              />
            </div>

            <div className="flex items-center justify-end space-x-2 pt-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setActionModal({ type: null })}
                disabled={actionLoading}
              >
                Cancel
              </Button>
              <Button
                variant={actionModal.type === 'promote' ? 'primary' : actionModal.type === 'rollback' ? 'secondary' : 'danger'}
                size="sm"
                isLoading={actionLoading}
                onClick={() => {
                  if (actionModal.type === 'promote') handlePromote();
                  else if (actionModal.type === 'rollback') handleRollback();
                  else if (actionModal.type === 'archive') handleArchive();
                }}
              >
                Confirm {actionModal.type}
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Train Candidate Model Modal */}
      {actionModal.type === 'train' && (
        <div className="fixed inset-0 z-60 overflow-y-auto bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-lg w-full shadow-2xl p-6 border border-slate-200 space-y-4">
            <div className="flex items-center space-x-3">
              <div className="w-10 h-10 rounded-lg bg-brand-50 text-brand-600 flex items-center justify-center font-bold">
                <Play className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-sm font-bold text-slate-900">Train New Candidate Classifier</h3>
                <p className="text-xs text-slate-500">
                  Executes MLflow run, logs parameters and metrics, and registers strictly as CANDIDATE.
                </p>
              </div>
            </div>

            <div className="bg-amber-50 p-3 rounded-lg border border-amber-200 text-xs text-amber-800 space-y-1">
              <p className="font-semibold flex items-center">
                <AlertTriangle className="w-3.5 h-3.5 mr-1 text-amber-600" />
                Approval Gate Policy
              </p>
              <p>
                Candidate models will <strong>NEVER</strong> automatically deploy to production upon training completion. They require pre-flight validation and an explicit admin approval action.
              </p>
            </div>

            <form onSubmit={handleTrainCandidate} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-700 font-semibold mb-1">DVC Dataset Version</label>
                <input
                  type="text"
                  value={trainForm.datasetVersion}
                  onChange={(e) => setTrainForm({ ...trainForm, datasetVersion: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg font-mono text-xs focus:ring-2 focus:ring-brand-500"
                  required
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-700 font-semibold mb-1">C Regularization</label>
                  <input
                    type="number"
                    step="0.1"
                    min="0.01"
                    value={trainForm.cParameter}
                    onChange={(e) => setTrainForm({ ...trainForm, cParameter: parseFloat(e.target.value) })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-brand-500"
                    required
                  />
                </div>

                <div>
                  <label className="block text-slate-700 font-semibold mb-1">Max TF-IDF Features</label>
                  <input
                    type="number"
                    step="500"
                    min="500"
                    max="50000"
                    value={trainForm.maxFeatures}
                    onChange={(e) => setTrainForm({ ...trainForm, maxFeatures: parseInt(e.target.value) })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-brand-500"
                    required
                  />
                </div>
              </div>

              <div>
                <label className="block text-slate-700 font-semibold mb-1">Experiment Notes / Description</label>
                <input
                  type="text"
                  value={trainForm.description}
                  onChange={(e) => setTrainForm({ ...trainForm, description: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs focus:ring-2 focus:ring-brand-500"
                  placeholder="e.g., Retraining with increased features"
                />
              </div>

              <div className="flex items-center justify-end space-x-2 pt-3 border-t border-slate-100">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setActionModal({ type: null })}
                  disabled={actionLoading}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  isLoading={actionLoading}
                  leftIcon={<Play className="w-3.5 h-3.5" />}
                >
                  Launch MLflow Training
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
