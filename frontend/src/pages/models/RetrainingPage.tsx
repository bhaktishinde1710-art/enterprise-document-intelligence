import React, { useState, useEffect, useCallback } from 'react';
import {
  RefreshCw,
  Play,
  ShieldAlert,
  GitBranch,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  RotateCcw,
  Sliders,
  Check,
  X,
  FileCheck,
  Cpu,
  Database,
  ArrowRight,
  TrendingUp,
  TrendingDown,
  Layers,
  Clock,
  Sparkles,
} from 'lucide-react';
import { Card } from '../../components/common/Card';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';
import { EmptyState } from '../../components/common/EmptyState';
import { useAuth } from '../../context/AuthContext';
import { retrainingService } from '../../services/retrainingService';
import {
  RetrainingJob,
  CorrectionsSummary,
  TriggerRetrainingRequest,
} from '../../types/retraining';

export const RetrainingPage: React.FC = () => {
  const { hasRole, user } = useAuth();
  const isAdmin = hasRole('ADMIN');

  // Retraining state
  const [jobs, setJobs] = useState<RetrainingJob[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>('ALL');

  // Corrections summary
  const [summary, setSummary] = useState<CorrectionsSummary | null>(null);

  // Selected job for deep inspection modal
  const [selectedJob, setSelectedJob] = useState<RetrainingJob | null>(null);

  // Trigger Modal state
  const [showTriggerModal, setShowTriggerModal] = useState<boolean>(false);
  const [triggerForm, setTriggerForm] = useState<TriggerRetrainingRequest>({
    model_name: 'document-classifier-tfidf-lr',
    dataset_version: 'v1.0.0-synthetic-base',
    include_review_corrections: true,
    hyperparameters: {
      C: 5.0,
      max_iter: 1000,
      ngram_min: 1,
      ngram_max: 2,
      max_features: 10000,
    },
  });
  const [triggering, setTriggering] = useState<boolean>(false);

  // Approval Modal state
  const [showApprovalModal, setShowApprovalModal] = useState<boolean>(false);
  const [approvalNotes, setApprovalNotes] = useState<string>('');
  const [actionLoading, setActionLoading] = useState<boolean>(false);

  // Rejection Modal state
  const [showRejectionModal, setShowRejectionModal] = useState<boolean>(false);
  const [rejectionReason, setRejectionReason] = useState<string>('');

  // Rollback Modal state
  const [showRollbackModal, setShowRollbackModal] = useState<boolean>(false);
  const [rollbackReason, setRollbackReason] = useState<string>('');
  const [rollbackTargetVersion, setRollbackTargetVersion] = useState<string>('');

  // Fetch jobs and corrections summary
  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [jobsData, summaryData] = await Promise.all([
        retrainingService.listRetrainingJobs(statusFilter === 'ALL' ? undefined : statusFilter),
        retrainingService.getCorrectionsSummary().catch(() => null),
      ]);
      setJobs(jobsData.items || []);
      if (summaryData) {
        setSummary(summaryData);
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load retraining jobs.');
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Handle trigger submit
  const handleTrigger = async (e: React.FormEvent) => {
    e.preventDefault();
    setTriggering(true);
    setError(null);
    try {
      const newJob = await retrainingService.triggerRetraining(triggerForm, false);
      setSuccessMessage(`Retraining job ${newJob.job_id} successfully queued!`);
      setShowTriggerModal(false);
      await loadData();
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to trigger retraining.');
    } finally {
      setTriggering(false);
    }
  };

  // Handle Approval
  const handleApprove = async () => {
    if (!selectedJob) return;
    setActionLoading(true);
    setError(null);
    try {
      const updated = await retrainingService.approveCandidate(selectedJob.job_id, approvalNotes);
      setSuccessMessage(`Candidate ${updated.candidate_version_tag} promoted to ACTIVE production!`);
      setSelectedJob(updated);
      setShowApprovalModal(false);
      setApprovalNotes('');
      await loadData();
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to approve candidate.');
    } finally {
      setActionLoading(false);
    }
  };

  // Handle Rejection
  const handleReject = async () => {
    if (!selectedJob || !rejectionReason.trim()) return;
    setActionLoading(true);
    setError(null);
    try {
      const updated = await retrainingService.rejectCandidate(selectedJob.job_id, rejectionReason);
      setSuccessMessage(`Candidate ${updated.candidate_version_tag} rejected and archived.`);
      setSelectedJob(updated);
      setShowRejectionModal(false);
      setRejectionReason('');
      await loadData();
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to reject candidate.');
    } finally {
      setActionLoading(false);
    }
  };

  // Handle Rollback
  const handleRollback = async () => {
    if (!rollbackReason.trim()) return;
    setActionLoading(true);
    setError(null);
    try {
      const res = await retrainingService.rollbackModel(
        'document-classifier-tfidf-lr',
        rollbackTargetVersion.trim() || undefined,
        rollbackReason
      );
      setSuccessMessage(`Active model rolled back to ${res.active_version}!`);
      setShowRollbackModal(false);
      setRollbackReason('');
      setRollbackTargetVersion('');
      await loadData();
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to execute model rollback.');
    } finally {
      setActionLoading(false);
    }
  };

  const activeJobRunning = jobs.some((j) =>
    ['PENDING', 'DATA_VALIDATION', 'TRAINING', 'EVALUATING', 'CANDIDATE_REGISTRATION'].includes(j.status)
  );

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2">
            <h1 className="text-xl font-bold text-slate-900">Controlled Automated Retraining</h1>
            <Badge variant="role">ADMIN &amp; MLOps</Badge>
            <Badge variant="neutral">PHASE 22</Badge>
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Continuous model fine-tuning with pre-flight data validation, approved human reviewer corrections,
            MLflow tracking, objective baseline benchmarking, and strict non-auto-deploy governance gates.
          </p>
        </div>

        <div className="flex items-center space-x-2">
          <Button
            variant="outline"
            size="sm"
            onClick={loadData}
            leftIcon={<RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />}
          >
            Refresh
          </Button>

          {isAdmin && (
            <Button
              variant="outline"
              size="sm"
              className="text-rose-700 border-rose-300 hover:bg-rose-50"
              onClick={() => setShowRollbackModal(true)}
              leftIcon={<RotateCcw className="w-3.5 h-3.5" />}
            >
              Rollback Model
            </Button>
          )}

          {isAdmin && (
            <Button
              variant="primary"
              size="sm"
              disabled={activeJobRunning}
              onClick={() => setShowTriggerModal(true)}
              leftIcon={<Play className="w-3.5 h-3.5" />}
            >
              {activeJobRunning ? 'Training in Progress' : 'Trigger Retraining'}
            </Button>
          )}
        </div>
      </div>

      {/* Alerts */}
      {error && (
        <div className="p-3 bg-rose-50 border border-rose-200 rounded-lg flex items-center justify-between text-xs text-rose-800">
          <div className="flex items-center space-x-2">
            <AlertTriangle className="w-4 h-4 text-rose-600 flex-shrink-0" />
            <span>{error}</span>
          </div>
          <button onClick={() => setError(null)} className="text-rose-500 hover:text-rose-700">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {successMessage && (
        <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-lg flex items-center justify-between text-xs text-emerald-800">
          <div className="flex items-center space-x-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0" />
            <span>{successMessage}</span>
          </div>
          <button onClick={() => setSuccessMessage(null)} className="text-emerald-500 hover:text-emerald-700">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Controlled Workflow Visualizer */}
      <Card title="Controlled MLOps Retraining Lifecycle" subtitle="Strict linear progression with human governance gate">
        <div className="grid grid-cols-2 md:grid-cols-6 gap-2 text-xs">
          <div className="p-2.5 bg-slate-50 border border-slate-200 rounded-lg flex flex-col justify-between">
            <div className="flex items-center space-x-1.5 text-slate-700 font-semibold mb-1">
              <Database className="w-3.5 h-3.5 text-brand-600" />
              <span>1. Validation</span>
            </div>
            <p className="text-[11px] text-slate-500">Schema, balance, split leakage, PII filter</p>
          </div>

          <div className="p-2.5 bg-slate-50 border border-slate-200 rounded-lg flex flex-col justify-between">
            <div className="flex items-center space-x-1.5 text-slate-700 font-semibold mb-1">
              <Cpu className="w-3.5 h-3.5 text-brand-600" />
              <span>2. Training</span>
            </div>
            <p className="text-[11px] text-slate-500">TF-IDF Vectorizer + Multinomial LogReg</p>
          </div>

          <div className="p-2.5 bg-slate-50 border border-slate-200 rounded-lg flex flex-col justify-between">
            <div className="flex items-center space-x-1.5 text-slate-700 font-semibold mb-1">
              <Sparkles className="w-3.5 h-3.5 text-brand-600" />
              <span>3. MLflow</span>
            </div>
            <p className="text-[11px] text-slate-500">Params, metrics, artifacts tracked</p>
          </div>

          <div className="p-2.5 bg-slate-50 border border-slate-200 rounded-lg flex flex-col justify-between">
            <div className="flex items-center space-x-1.5 text-slate-700 font-semibold mb-1">
              <TrendingUp className="w-3.5 h-3.5 text-amber-600" />
              <span>4. Evaluation</span>
            </div>
            <p className="text-[11px] text-slate-500">Benchmark vs baseline on test set</p>
          </div>

          <div className="p-2.5 bg-purple-50 border border-purple-200 rounded-lg flex flex-col justify-between">
            <div className="flex items-center space-x-1.5 text-purple-800 font-semibold mb-1">
              <ShieldAlert className="w-3.5 h-3.5 text-purple-600" />
              <span>5. Admin Gate</span>
            </div>
            <p className="text-[11px] text-purple-600 font-medium">Non-auto-deploy policy: Admin only</p>
          </div>

          <div className="p-2.5 bg-emerald-50 border border-emerald-200 rounded-lg flex flex-col justify-between">
            <div className="flex items-center space-x-1.5 text-emerald-800 font-semibold mb-1">
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
              <span>6. Active Deploy</span>
            </div>
            <p className="text-[11px] text-emerald-600 font-medium">Runtime hot-reload &amp; audit logging</p>
          </div>
        </div>
      </Card>

      {/* Summary KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <Card>
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-500">Total Retraining Jobs</span>
            <Layers className="w-4 h-4 text-brand-600" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900">{jobs.length}</div>
          <div className="mt-1 text-[11px] text-slate-500">
            {jobs.filter((j) => j.status === 'COMPLETED').length} completed &bull;{' '}
            {jobs.filter((j) => j.approval_status === 'APPROVED').length} promoted
          </div>
        </Card>

        <Card>
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-500">Reviewed Corrections</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900">
            {summary?.eligible_training_corrections ?? 0}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            Approved &amp; eligible for retraining &bull;{' '}
            <span className="text-amber-600 font-medium">
              {summary?.sensitive_excluded_count ?? 0} sensitive excluded
            </span>
          </div>
        </Card>

        <Card>
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-500">Base DVC Dataset</span>
            <Database className="w-4 h-4 text-indigo-600" />
          </div>
          <div className="mt-2 text-lg font-bold text-slate-900 truncate">v1.0.0-synthetic-base</div>
          <div className="mt-1 text-[11px] text-slate-500">DVC versioned 360 stratified samples</div>
        </Card>

        <Card>
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-500">Active Production Model</span>
            <Badge variant="status" statusValue="PROCESSED">ACTIVE</Badge>
          </div>
          <div className="mt-2 text-lg font-bold text-slate-900 truncate">document-classifier</div>
          <div className="mt-1 text-[11px] text-slate-500">Baseline F1 floor: 98.0%</div>
        </Card>
      </div>

      {/* Filter and Jobs Table */}
      <Card
        title="Retraining Pipeline Runs"
        subtitle="Full audit trail of retraining iterations and governance decisions"
      >
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center space-x-2 text-xs">
            <span className="text-slate-500 font-medium">Filter by Status:</span>
            {['ALL', 'COMPLETED', 'TRAINING', 'EVALUATING', 'FAILED'].map((st) => (
              <button
                key={st}
                onClick={() => setStatusFilter(st)}
                className={`px-2.5 py-1 rounded-lg font-medium transition-colors ${
                  statusFilter === st
                    ? 'bg-brand-600 text-white'
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                }`}
              >
                {st}
              </button>
            ))}
          </div>

          <span className="text-xs text-slate-400">Showing {jobs.length} runs</span>
        </div>

        {loading ? (
          <div className="py-12 flex justify-center">
            <LoadingSpinner size="md" />
          </div>
        ) : jobs.length === 0 ? (
          <EmptyState
            title="No Retraining Runs Recorded"
            description="Trigger an automated retraining run to fine-tune document classifiers on verified human review data."
            action={
              isAdmin ? (
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => setShowTriggerModal(true)}
                  leftIcon={<Play className="w-3.5 h-3.5" />}
                >
                  Trigger Retraining Job
                </Button>
              ) : undefined
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 font-semibold bg-slate-50">
                  <th className="py-2.5 px-3">Job ID</th>
                  <th className="py-2.5 px-3">Model &amp; Versions</th>
                  <th className="py-2.5 px-3">Corrections</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 px-3">Acceptance</th>
                  <th className="py-2.5 px-3">Approval Gate</th>
                  <th className="py-2.5 px-3">Duration</th>
                  <th className="py-2.5 px-3">Created</th>
                  <th className="py-2.5 px-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {jobs.map((job) => {
                  const isRunning = [
                    'PENDING',
                    'DATA_VALIDATION',
                    'TRAINING',
                    'EVALUATING',
                    'CANDIDATE_REGISTRATION',
                  ].includes(job.status);

                  return (
                    <tr key={job.id} className="hover:bg-slate-50 transition-colors">
                      <td className="py-2.5 px-3 font-mono font-medium text-slate-800">
                        {job.job_id}
                      </td>
                      <td className="py-2.5 px-3">
                        <div className="font-semibold text-slate-800">{job.model_name}</div>
                        <div className="flex items-center space-x-1 text-[11px] text-slate-500 mt-0.5">
                          <span>{job.base_version_tag}</span>
                          <ArrowRight className="w-3 h-3 text-slate-400" />
                          <span className="font-semibold text-brand-700">
                            {job.candidate_version_tag || 'Pending'}
                          </span>
                        </div>
                      </td>
                      <td className="py-2.5 px-3">
                        <span className="font-medium text-slate-700">
                          {job.corrections_count} reviewed
                        </span>
                      </td>
                      <td className="py-2.5 px-3">
                        {isRunning ? (
                          <div className="flex items-center space-x-1.5 text-brand-600 font-medium">
                            <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                            <span>{job.status}</span>
                          </div>
                        ) : job.status === 'COMPLETED' ? (
                          <Badge variant="status" statusValue="PROCESSED">COMPLETED</Badge>
                        ) : (
                          <Badge variant="status" statusValue="FAILED">FAILED</Badge>
                        )}
                      </td>
                      <td className="py-2.5 px-3">
                        {job.acceptance_status === 'MEETS_CRITERIA' ? (
                          <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold bg-emerald-100 text-emerald-800">
                            MEETS CRITERIA
                          </span>
                        ) : job.acceptance_status === 'INFERIOR_CANDIDATE' ? (
                          <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold bg-amber-100 text-amber-800">
                            INFERIOR
                          </span>
                        ) : job.acceptance_status === 'FAILED' ? (
                          <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold bg-rose-100 text-rose-800">
                            FAILED
                          </span>
                        ) : (
                          <span className="text-slate-400">&mdash;</span>
                        )}
                      </td>
                      <td className="py-2.5 px-3">
                        {job.approval_status === 'APPROVED' ? (
                          <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold bg-emerald-100 text-emerald-800">
                            APPROVED
                          </span>
                        ) : job.approval_status === 'REJECTED' ? (
                          <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold bg-rose-100 text-rose-800">
                            REJECTED
                          </span>
                        ) : job.status === 'COMPLETED' ? (
                          <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold bg-purple-100 text-purple-800">
                            PENDING REVIEW
                          </span>
                        ) : (
                          <span className="text-slate-400">&mdash;</span>
                        )}
                      </td>
                      <td className="py-2.5 px-3 text-slate-500">
                        {job.duration_seconds ? `${job.duration_seconds}s` : '&mdash;'}
                      </td>
                      <td className="py-2.5 px-3 text-slate-500">
                        {new Date(job.created_at).toLocaleDateString()}
                      </td>
                      <td className="py-2.5 px-3 text-right">
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => setSelectedJob(job)}
                        >
                          View Details
                        </Button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Deep Inspection Drawer / Modal */}
      {selectedJob && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex justify-end">
          <div className="w-full max-w-2xl bg-white h-full shadow-2xl flex flex-col overflow-y-auto">
            {/* Drawer Header */}
            <div className="p-4 border-b border-slate-200 flex items-center justify-between bg-slate-50">
              <div>
                <div className="flex items-center space-x-2">
                  <h2 className="text-base font-bold text-slate-900">Job {selectedJob.job_id}</h2>
                  <Badge variant="neutral">{selectedJob.status}</Badge>
                </div>
                <p className="text-xs text-slate-500 mt-0.5">
                  Model: {selectedJob.model_name} &bull; Base: {selectedJob.base_version_tag} &bull; Candidate:{' '}
                  {selectedJob.candidate_version_tag || 'N/A'}
                </p>
              </div>
              <button
                onClick={() => setSelectedJob(null)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-200"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Drawer Body */}
            <div className="p-5 space-y-6 text-xs flex-1">
              {/* Current Progress Step */}
              <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
                <span className="font-semibold text-slate-700 block mb-1">Current Lifecycle Step</span>
                <p className="text-slate-600 font-mono text-[11px]">{selectedJob.current_step}</p>
                {selectedJob.error_message && (
                  <div className="mt-2 p-2 bg-rose-50 text-rose-800 rounded border border-rose-200">
                    <span className="font-bold">Error:</span> {selectedJob.error_message}
                  </div>
                )}
              </div>

              {/* Pre-training Data Validation Report */}
              {selectedJob.validation_report && (
                <div>
                  <h3 className="font-bold text-slate-900 text-xs uppercase tracking-wider mb-2 flex items-center space-x-1.5">
                    <FileCheck className="w-4 h-4 text-brand-600" />
                    <span>Pre-Training Dataset Validation Report</span>
                  </h3>
                  <div className="border border-slate-200 rounded-lg divide-y divide-slate-100 overflow-hidden bg-white">
                    <div className="p-2.5 bg-slate-50 flex items-center justify-between text-slate-700 font-semibold">
                      <span>Overall Validation Status</span>
                      {selectedJob.validation_report.passed ? (
                        <span className="text-emerald-700 flex items-center space-x-1">
                          <Check className="w-3.5 h-3.5" /> <span>PASSED</span>
                        </span>
                      ) : (
                        <span className="text-rose-700 flex items-center space-x-1">
                          <X className="w-3.5 h-3.5" /> <span>FAILED</span>
                        </span>
                      )}
                    </div>
                    <div className="p-2.5 grid grid-cols-3 gap-2 text-slate-600 text-[11px]">
                      <div>
                        Train Samples:{' '}
                        <span className="font-bold text-slate-900">
                          {selectedJob.validation_report.train_samples}
                        </span>
                      </div>
                      <div>
                        Val Samples:{' '}
                        <span className="font-bold text-slate-900">
                          {selectedJob.validation_report.val_samples}
                        </span>
                      </div>
                      <div>
                        Test Samples:{' '}
                        <span className="font-bold text-slate-900">
                          {selectedJob.validation_report.test_samples}
                        </span>
                      </div>
                    </div>
                    {selectedJob.validation_report.checks?.map((chk, i) => (
                      <div key={i} className="p-2.5 flex items-start justify-between">
                        <div>
                          <span className="font-semibold text-slate-800 capitalize">
                            {chk.name.replace(/_/g, ' ')}
                          </span>
                          <p className="text-[11px] text-slate-500 mt-0.5">{chk.message}</p>
                        </div>
                        {chk.passed ? (
                          <Badge variant="status" statusValue="PROCESSED">PASS</Badge>
                        ) : (
                          <Badge variant="status" statusValue="FAILED">FAIL</Badge>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Baseline Comparison & Acceptance Criteria */}
              {selectedJob.baseline_comparison && (
                <div>
                  <h3 className="font-bold text-slate-900 text-xs uppercase tracking-wider mb-2 flex items-center space-x-1.5">
                    <TrendingUp className="w-4 h-4 text-brand-600" />
                    <span>Candidate vs Baseline Evaluation Comparison</span>
                  </h3>

                  {/* Summary Delta Banner */}
                  <div
                    className={`p-3 rounded-lg border mb-3 flex items-center justify-between ${
                      selectedJob.baseline_comparison.meets_criteria
                        ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
                        : 'bg-amber-50 border-amber-200 text-amber-900'
                    }`}
                  >
                    <div>
                      <span className="font-bold text-xs">
                        Acceptance Status: {selectedJob.baseline_comparison.acceptance_status}
                      </span>
                      <p className="text-[11px] mt-0.5">
                        {selectedJob.baseline_comparison.meets_criteria
                          ? 'Candidate passed all documented acceptance criteria and qualifies for human promotion.'
                          : 'Candidate does not meet acceptance criteria. Promotion discouraged without justification.'}
                      </p>
                    </div>
                    <div className="text-right">
                      <div className="text-sm font-bold">
                        &Delta; Macro F1:{' '}
                        <span
                          className={
                            selectedJob.baseline_comparison.delta_macro_f1 >= 0
                              ? 'text-emerald-700'
                              : 'text-amber-700'
                          }
                        >
                          {selectedJob.baseline_comparison.delta_macro_f1 > 0 ? '+' : ''}
                          {(selectedJob.baseline_comparison.delta_macro_f1 * 100).toFixed(2)}%
                        </span>
                      </div>
                      <div className="text-[11px] text-slate-500">
                        &Delta; Accuracy:{' '}
                        {(selectedJob.baseline_comparison.delta_accuracy * 100).toFixed(2)}%
                      </div>
                    </div>
                  </div>

                  {/* Criteria Breakdown */}
                  <div className="border border-slate-200 rounded-lg p-3 bg-white mb-3 space-y-2">
                    <span className="font-semibold text-slate-700 block mb-1">
                      Acceptance Criteria Breakdown
                    </span>
                    {selectedJob.baseline_comparison.criteria_breakdown?.map((crit, idx) => (
                      <div key={idx} className="flex items-center justify-between text-[11px]">
                        <span className="text-slate-600">{crit.criterion}</span>
                        {crit.passed ? (
                          <span className="font-bold text-emerald-600 flex items-center space-x-1">
                            <Check className="w-3 h-3" /> <span>PASS</span>
                          </span>
                        ) : (
                          <span className="font-bold text-rose-600 flex items-center space-x-1">
                            <X className="w-3 h-3" /> <span>FAIL</span>
                          </span>
                        )}
                      </div>
                    ))}
                  </div>

                  {/* Per Class Metrics Table */}
                  {selectedJob.evaluation_metrics?.per_class && (
                    <div className="border border-slate-200 rounded-lg overflow-hidden bg-white mb-3">
                      <table className="w-full text-[11px] text-left">
                        <thead>
                          <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                            <th className="p-2">Document Class</th>
                            <th className="p-2">Precision</th>
                            <th className="p-2">Recall</th>
                            <th className="p-2">Candidate F1</th>
                            <th className="p-2">Baseline F1</th>
                            <th className="p-2">Support</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {Object.entries(selectedJob.evaluation_metrics.per_class).map(
                            ([cls, cand]) => {
                              const base =
                                selectedJob.baseline_comparison?.baseline_metrics?.per_class?.[cls];
                              return (
                                <tr key={cls}>
                                  <td className="p-2 font-semibold text-slate-800">{cls}</td>
                                  <td className="p-2">{(cand.precision * 100).toFixed(1)}%</td>
                                  <td className="p-2">{(cand.recall * 100).toFixed(1)}%</td>
                                  <td className="p-2 font-bold text-brand-700">
                                    {(cand.f1 * 100).toFixed(1)}%
                                  </td>
                                  <td className="p-2 text-slate-500">
                                    {base ? `${(base.f1 * 100).toFixed(1)}%` : '&mdash;'}
                                  </td>
                                  <td className="p-2 text-slate-500">{cand.support}</td>
                                </tr>
                              );
                            }
                          )}
                        </tbody>
                      </table>
                    </div>
                  )}

                  {/* Confusion Matrix Table */}
                  {selectedJob.evaluation_metrics?.confusion_matrix && (
                    <div className="border border-slate-200 rounded-lg p-3 bg-white">
                      <span className="font-semibold text-slate-700 block mb-2">
                        Evaluation Confusion Matrix (Rows: Actual, Cols: Predicted)
                      </span>
                      <table className="w-full text-center text-[11px] border-collapse">
                        <thead>
                          <tr className="bg-slate-50 border-b border-slate-200 text-slate-600">
                            <th className="p-1.5 text-left">Actual \ Pred</th>
                            {selectedJob.evaluation_metrics.confusion_matrix.labels.map((lbl) => (
                              <th key={lbl} className="p-1.5">
                                {lbl}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {selectedJob.evaluation_metrics.confusion_matrix.labels.map((rowLbl, rIdx) => (
                            <tr key={rowLbl}>
                              <td className="p-1.5 text-left font-semibold text-slate-700 bg-slate-50">
                                {rowLbl}
                              </td>
                              {selectedJob.evaluation_metrics!.confusion_matrix.matrix[rIdx].map(
                                (cnt, cIdx) => (
                                  <td
                                    key={cIdx}
                                    className={`p-1.5 font-mono ${
                                      rIdx === cIdx
                                        ? 'bg-emerald-50 text-emerald-800 font-bold'
                                        : cnt > 0
                                        ? 'bg-rose-50 text-rose-800 font-bold'
                                        : 'text-slate-400'
                                    }`}
                                  >
                                    {cnt}
                                  </td>
                                )
                              )}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              )}

              {/* MLflow linkage */}
              {selectedJob.mlflow_run_id && (
                <div className="p-3 bg-slate-50 rounded-lg border border-slate-200 flex items-center justify-between">
                  <div>
                    <span className="font-semibold text-slate-700 block">MLflow Run Telemetry</span>
                    <span className="font-mono text-[11px] text-slate-500">
                      Run ID: {selectedJob.mlflow_run_id}
                    </span>
                  </div>
                  <Badge variant="neutral">MLflow 2.14.1</Badge>
                </div>
              )}
            </div>

            {/* Drawer Governance Footer */}
            <div className="p-4 border-t border-slate-200 bg-slate-50 flex items-center justify-between">
              <div className="text-[11px] text-slate-500">
                Approval Status:{' '}
                <span className="font-bold text-slate-800">{selectedJob.approval_status}</span>
              </div>

              {isAdmin &&
                selectedJob.status === 'COMPLETED' &&
                selectedJob.approval_status === 'PENDING_REVIEW' && (
                  <div className="flex items-center space-x-2">
                    <Button
                      variant="outline"
                      size="sm"
                      className="text-rose-600 border-rose-200 hover:bg-rose-50"
                      onClick={() => setShowRejectionModal(true)}
                    >
                      Reject Candidate
                    </Button>
                    <Button
                      variant="primary"
                      size="sm"
                      onClick={() => setShowApprovalModal(true)}
                    >
                      Approve &amp; Deploy
                    </Button>
                  </div>
                )}
            </div>
          </div>
        </div>
      )}

      {/* Trigger Modal */}
      {showTriggerModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl max-w-lg w-full p-5 space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200">
              <div className="flex items-center space-x-2">
                <Play className="w-4 h-4 text-brand-600" />
                <h3 className="font-bold text-slate-900 text-sm">Trigger Controlled Retraining</h3>
              </div>
              <button
                onClick={() => setShowTriggerModal(false)}
                className="text-slate-400 hover:text-slate-600"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleTrigger} className="space-y-3 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Target Model</label>
                <input
                  type="text"
                  disabled
                  value={triggerForm.model_name}
                  className="w-full px-3 py-1.5 border border-slate-200 rounded-lg bg-slate-50 text-slate-600"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">DVC Dataset Version Tag</label>
                <input
                  type="text"
                  value={triggerForm.dataset_version}
                  onChange={(e) =>
                    setTriggerForm({ ...triggerForm, dataset_version: e.target.value })
                  }
                  className="w-full px-3 py-1.5 border border-slate-300 rounded-lg"
                  required
                />
              </div>

              <div className="p-3 bg-slate-50 border border-slate-200 rounded-lg space-y-1">
                <label className="flex items-center space-x-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={triggerForm.include_review_corrections}
                    onChange={(e) =>
                      setTriggerForm({
                        ...triggerForm,
                        include_review_corrections: e.target.checked,
                      })
                    }
                    className="rounded border-slate-300 text-brand-600"
                  />
                  <span className="font-semibold text-slate-800">
                    Include Authorized Human Review Corrections
                  </span>
                </label>
                <p className="text-[11px] text-slate-500 pl-5">
                  Filters for approved corrections (is_training_candidate = true). Automatically
                  excludes unverified PII and sensitive data fields. Available:{' '}
                  <span className="font-bold text-slate-800">
                    {summary?.eligible_training_corrections ?? 0} samples
                  </span>
                </p>
              </div>

              <div className="border border-slate-200 rounded-lg p-3 space-y-2 bg-white">
                <span className="font-semibold text-slate-700 block flex items-center space-x-1">
                  <Sliders className="w-3.5 h-3.5 text-brand-600" />
                  <span>Hyperparameters Configuration</span>
                </span>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="text-[11px] text-slate-500">Regularization (C)</label>
                    <input
                      type="number"
                      step="0.1"
                      value={triggerForm.hyperparameters?.C ?? 5.0}
                      onChange={(e) =>
                        setTriggerForm({
                          ...triggerForm,
                          hyperparameters: {
                            ...triggerForm.hyperparameters,
                            C: parseFloat(e.target.value) || 1.0,
                          },
                        })
                      }
                      className="w-full px-2 py-1 border border-slate-300 rounded text-xs"
                    />
                  </div>
                  <div>
                    <label className="text-[11px] text-slate-500">Max Iterations</label>
                    <input
                      type="number"
                      step="100"
                      value={triggerForm.hyperparameters?.max_iter ?? 1000}
                      onChange={(e) =>
                        setTriggerForm({
                          ...triggerForm,
                          hyperparameters: {
                            ...triggerForm.hyperparameters,
                            max_iter: parseInt(e.target.value, 10) || 1000,
                          },
                        })
                      }
                      className="w-full px-2 py-1 border border-slate-300 rounded text-xs"
                    />
                  </div>
                </div>
              </div>

              <div className="pt-2 flex items-center justify-end space-x-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setShowTriggerModal(false)}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  disabled={triggering}
                  leftIcon={triggering ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
                >
                  {triggering ? 'Queuing Pipeline...' : 'Start Retraining'}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Admin Approval Gate Modal */}
      {showApprovalModal && selectedJob && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl max-w-md w-full p-5 space-y-4">
            <div className="flex items-center space-x-2 pb-2 border-b border-slate-200 text-emerald-800">
              <ShieldAlert className="w-5 h-5 text-emerald-600" />
              <h3 className="font-bold text-sm">Approve Candidate Deployment</h3>
            </div>
            <p className="text-xs text-slate-600">
              You are promoting candidate model{' '}
              <span className="font-bold text-slate-900">{selectedJob.candidate_version_tag}</span> to{' '}
              <span className="font-bold text-emerald-700">ACTIVE Production</span>. This will hot-reload the
              runtime classification inference engine and record an audit log event.
            </p>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Governance Justification / Approval Notes
              </label>
              <textarea
                value={approvalNotes}
                onChange={(e) => setApprovalNotes(e.target.value)}
                placeholder="Candidate verified on test benchmark. Meets accuracy and latency criteria."
                rows={3}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs"
              />
            </div>

            <div className="flex items-center justify-end space-x-2 pt-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setShowApprovalModal(false)}
                disabled={actionLoading}
              >
                Cancel
              </Button>
              <Button
                variant="primary"
                size="sm"
                onClick={handleApprove}
                disabled={actionLoading}
                leftIcon={actionLoading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Check className="w-3.5 h-3.5" />}
              >
                {actionLoading ? 'Promoting...' : 'Confirm Promotion'}
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Admin Rejection Modal */}
      {showRejectionModal && selectedJob && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl max-w-md w-full p-5 space-y-4">
            <div className="flex items-center space-x-2 pb-2 border-b border-slate-200 text-rose-800">
              <XCircle className="w-5 h-5 text-rose-600" />
              <h3 className="font-bold text-sm">Reject Retrained Candidate</h3>
            </div>
            <p className="text-xs text-slate-600">
              Candidate{' '}
              <span className="font-bold text-slate-900">{selectedJob.candidate_version_tag}</span> will be
              archived in the registry and marked as REJECTED.
            </p>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Rejection Reason (Required)
              </label>
              <textarea
                value={rejectionReason}
                onChange={(e) => setRejectionReason(e.target.value)}
                placeholder="Inferior precision on invoice class; failed edge case verification."
                rows={3}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs"
                required
              />
            </div>

            <div className="flex items-center justify-end space-x-2 pt-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setShowRejectionModal(false)}
                disabled={actionLoading}
              >
                Cancel
              </Button>
              <Button
                variant="outline"
                size="sm"
                className="text-rose-600 border-rose-300 hover:bg-rose-50"
                onClick={handleReject}
                disabled={actionLoading || !rejectionReason.trim()}
              >
                {actionLoading ? 'Rejecting...' : 'Confirm Rejection'}
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Model Rollback Modal */}
      {showRollbackModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl max-w-md w-full p-5 space-y-4">
            <div className="flex items-center space-x-2 pb-2 border-b border-slate-200 text-rose-800">
              <RotateCcw className="w-5 h-5 text-rose-600" />
              <h3 className="font-bold text-sm">Rollback Production Model</h3>
            </div>
            <p className="text-xs text-slate-600">
              Revert active model serving to a previously approved version. This action is audit-logged
              and reloads runtime inference immediately.
            </p>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Target Version Tag (Optional, leave blank for previous approved version)
              </label>
              <input
                type="text"
                placeholder="v1.0.0"
                value={rollbackTargetVersion}
                onChange={(e) => setRollbackTargetVersion(e.target.value)}
                className="w-full px-3 py-1.5 border border-slate-300 rounded-lg text-xs font-mono"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Audit Reason for Rollback (Required)
              </label>
              <textarea
                value={rollbackReason}
                onChange={(e) => setRollbackReason(e.target.value)}
                placeholder="Observed slight drift in classification accuracy; reverting to baseline."
                rows={3}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs"
                required
              />
            </div>

            <div className="flex items-center justify-end space-x-2 pt-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setShowRollbackModal(false)}
                disabled={actionLoading}
              >
                Cancel
              </Button>
              <Button
                variant="outline"
                size="sm"
                className="text-rose-600 border-rose-300 hover:bg-rose-50"
                onClick={handleRollback}
                disabled={actionLoading || !rollbackReason.trim()}
              >
                {actionLoading ? 'Executing Rollback...' : 'Execute Rollback'}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
