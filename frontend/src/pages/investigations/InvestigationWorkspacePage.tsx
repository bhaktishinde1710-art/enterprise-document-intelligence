import React, { useState, useEffect } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import {
  ArrowLeft,
  AlertTriangle,
  CheckCircle2,
  Clock,
  ShieldAlert,
  Building,
  FileText,
  UserCheck,
  Send,
  HelpCircle,
  TrendingDown,
  DollarSign,
  Scale,
  RefreshCw,
  Eye,
  FileCheck,
  Lock,
  ChevronRight,
  Sparkles,
  Bot,
  Info,
  X,
} from 'lucide-react';
import { investigationService } from '../../services/investigationService';
import {
  InvestigationSessionDetail,
  SpecialistFinding,
  ResolutionDecision,
} from '../../types/investigation';
import { Card } from '../../components/common/Card';
import { Button } from '../../components/common/Button';
import { Badge } from '../../components/common/Badge';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';
import { EmptyState } from '../../components/common/EmptyState';
import { useAuth } from '../../context/AuthContext';

export const InvestigationWorkspacePage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { user } = useAuth();

  const [investigation, setInvestigation] = useState<InvestigationSessionDetail | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<'summary' | 'evidence' | 'findings' | 'agents' | 'actions' | 'audit'>('summary');

  // Modals state
  const [assignModalOpen, setAssignModalOpen] = useState(false);
  const [assignedUserId, setAssignedUserId] = useState<number>(1);
  const [reviewModalOpen, setReviewModalOpen] = useState(false);
  const [reviewNotes, setReviewNotes] = useState('');
  const [missingDocsInput, setMissingDocsInput] = useState('');
  const [resolveModalOpen, setResolveModalOpen] = useState(false);
  const [resolveDecision, setResolveDecision] = useState<ResolutionDecision>('APPROVE_MANUAL');
  const [resolveNotes, setResolveNotes] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  const fetchInvestigation = async () => {
    if (!id) return;
    setIsLoading(true);
    setError(null);
    try {
      const data = await investigationService.getInvestigation(id);
      setInvestigation(data);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load investigation details.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchInvestigation();
  }, [id]);

  const handleAssign = async () => {
    if (!id) return;
    setIsSubmitting(true);
    try {
      const updated = await investigationService.assignInvestigation(id, Number(assignedUserId));
      setInvestigation(updated);
      setAssignModalOpen(false);
      setActionSuccess('Investigation successfully assigned.');
      setTimeout(() => setActionSuccess(null), 4000);
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Assignment failed.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleRequestReview = async () => {
    if (!id || !reviewNotes.trim()) return;
    setIsSubmitting(true);
    try {
      const docs = missingDocsInput
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      const updated = await investigationService.requestReview(id, reviewNotes, docs);
      setInvestigation(updated);
      setReviewModalOpen(false);
      setReviewNotes('');
      setMissingDocsInput('');
      setActionSuccess('Review request submitted to human queue.');
      setTimeout(() => setActionSuccess(null), 4000);
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Failed to submit review request.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleResolve = async () => {
    if (!id || !resolveNotes.trim()) return;
    setIsSubmitting(true);
    try {
      const updated = await investigationService.resolveInvestigation(id, resolveDecision, resolveNotes);
      setInvestigation(updated);
      setResolveModalOpen(false);
      setResolveNotes('');
      setActionSuccess('Investigation resolved with documented controller decision.');
      setTimeout(() => setActionSuccess(null), 4000);
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Failed to record resolution.');
    } finally {
      setIsSubmitting(false);
    }
  };

  if (isLoading) {
    return (
      <div className="py-24 flex flex-col items-center justify-center space-y-3">
        <LoadingSpinner size="lg" />
        <span className="text-xs text-slate-500 font-medium">Loading investigation dossier...</span>
      </div>
    );
  }

  if (error || !investigation) {
    return (
      <div className="py-12 space-y-4">
        <div className="p-4 bg-rose-50 border border-rose-200 text-rose-800 rounded-xl text-xs flex items-center space-x-2.5">
          <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0" />
          <span>{error || 'Investigation session not found.'}</span>
        </div>
        <Button variant="outline" size="sm" onClick={() => navigate('/investigations')} leftIcon={<ArrowLeft className="w-3.5 h-3.5" />}>
          Back to Investigations
        </Button>
      </div>
    );
  }

  const totalExposure = investigation.findings.reduce(
    (acc, f) => acc + (f.financial_impact && f.financial_impact > 0 ? f.financial_impact : 0),
    0
  );

  return (
    <div className="space-y-6 pb-16">
      {/* 1. Breadcrumb & Action Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-200 pb-5">
        <div className="space-y-1.5">
          <button
            onClick={() => navigate('/investigations')}
            className="inline-flex items-center text-xs font-semibold text-slate-500 hover:text-slate-900 transition-colors"
          >
            <ArrowLeft className="w-3.5 h-3.5 mr-1" />
            <span>Back to Investigations</span>
          </button>

          <div className="flex items-center space-x-3">
            <h1 className="text-xl font-bold text-slate-900 tracking-tight">
              Case {investigation.session_uuid}
            </h1>
            <span
              className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider border ${
                investigation.resolution_status === 'RESOLVED'
                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                  : investigation.resolution_status === 'IN_REVIEW'
                  ? 'bg-amber-50 text-amber-700 border-amber-200'
                  : 'bg-blue-50 text-blue-700 border-blue-200'
              }`}
            >
              {investigation.resolution_status || 'OPEN'}
            </span>
            <span
              className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider border ${
                investigation.risk_level === 'CRITICAL'
                  ? 'bg-rose-50 text-rose-700 border-rose-200'
                  : investigation.risk_level === 'HIGH'
                  ? 'bg-amber-50 text-amber-700 border-amber-200'
                  : 'bg-emerald-50 text-emerald-700 border-emerald-200'
              }`}
            >
              {investigation.risk_level} Risk ({investigation.composite_risk_score.toFixed(1)}/100)
            </span>
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex items-center space-x-2 shrink-0">
          <Button
            variant="outline"
            size="sm"
            onClick={() => setAssignModalOpen(true)}
            leftIcon={<UserCheck className="w-3.5 h-3.5" />}
          >
            {investigation.assigned_to_user_id ? `Assigned (#${investigation.assigned_to_user_id})` : 'Assign'}
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => setReviewModalOpen(true)}
            leftIcon={<Clock className="w-3.5 h-3.5" />}
          >
            Request Review
          </Button>
          <Button
            variant="primary"
            size="sm"
            onClick={() => setResolveModalOpen(true)}
            leftIcon={<CheckCircle2 className="w-3.5 h-3.5" />}
          >
            Resolve Case
          </Button>
        </div>
      </div>

      {actionSuccess && (
        <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-lg text-xs font-medium flex items-center space-x-2">
          <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
          <span>{actionSuccess}</span>
        </div>
      )}

      {/* 2. Navigation Tabs for Details Sections */}
      <div className="flex items-center space-x-1 border-b border-slate-200 text-xs font-medium">
        <button
          onClick={() => setActiveTab('summary')}
          className={`px-4 py-2.5 border-b-2 transition-colors ${
            activeTab === 'summary'
              ? 'border-brand-600 text-brand-700 font-semibold'
              : 'border-transparent text-slate-500 hover:text-slate-900'
          }`}
        >
          Summary
        </button>
        <button
          onClick={() => setActiveTab('evidence')}
          className={`px-4 py-2.5 border-b-2 transition-colors ${
            activeTab === 'evidence'
              ? 'border-brand-600 text-brand-700 font-semibold'
              : 'border-transparent text-slate-500 hover:text-slate-900'
          }`}
        >
          Evidence & Records
        </button>
        <button
          onClick={() => setActiveTab('findings')}
          className={`px-4 py-2.5 border-b-2 transition-colors flex items-center space-x-1.5 ${
            activeTab === 'findings'
              ? 'border-brand-600 text-brand-700 font-semibold'
              : 'border-transparent text-slate-500 hover:text-slate-900'
          }`}
        >
          <span>Findings</span>
          <span className="px-1.5 py-0.2 rounded-full bg-slate-100 text-slate-600 text-[10px]">
            {investigation.findings.length}
          </span>
        </button>
        <button
          onClick={() => setActiveTab('agents')}
          className={`px-4 py-2.5 border-b-2 transition-colors ${
            activeTab === 'agents'
              ? 'border-brand-600 text-brand-700 font-semibold'
              : 'border-transparent text-slate-500 hover:text-slate-900'
          }`}
        >
          AI Agent Analysis
        </button>
        <button
          onClick={() => setActiveTab('actions')}
          className={`px-4 py-2.5 border-b-2 transition-colors ${
            activeTab === 'actions'
              ? 'border-brand-600 text-brand-700 font-semibold'
              : 'border-transparent text-slate-500 hover:text-slate-900'
          }`}
        >
          Recommended Actions
        </button>
        <button
          onClick={() => setActiveTab('audit')}
          className={`px-4 py-2.5 border-b-2 transition-colors ${
            activeTab === 'audit'
              ? 'border-brand-600 text-brand-700 font-semibold'
              : 'border-transparent text-slate-500 hover:text-slate-900'
          }`}
        >
          Activity & Audit
        </button>
      </div>

      {/* Section 1: Summary */}
      {activeTab === 'summary' && (
        <div className="space-y-6">
          {/* Executive Overview Card */}
          <div className="p-6 bg-white rounded-xl border border-slate-200 shadow-2xs space-y-4">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-100 pb-4">
              <div>
                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                  Case Executive Synthesis
                </span>
                <p className="text-sm font-medium text-slate-900 mt-1 leading-relaxed">
                  {investigation.executive_summary ||
                    'Multi-agent investigation completed across reconciliation, supplier verification, and compliance vectors.'}
                </p>
              </div>

              <div className="shrink-0 p-4 bg-slate-50 rounded-lg border border-slate-100 text-center min-w-[130px]">
                <div className="text-2xl font-bold text-slate-900 font-mono">
                  {investigation.composite_risk_score.toFixed(1)}
                </div>
                <div className="text-[10px] uppercase font-bold text-slate-500 mt-0.5">Composite Risk</div>
              </div>
            </div>

            {/* Core Metrics */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs pt-1">
              <div>
                <span className="text-slate-400 block text-[10px] uppercase font-semibold">Tenant</span>
                <span className="font-semibold text-slate-900">{investigation.tenant_id}</span>
              </div>
              <div>
                <span className="text-slate-400 block text-[10px] uppercase font-semibold">Recommendation</span>
                <span className="font-semibold font-mono text-slate-900 uppercase">
                  {investigation.recommendation}
                </span>
              </div>
              <div>
                <span className="text-slate-400 block text-[10px] uppercase font-semibold">Discrepancy Exposure</span>
                <span className="font-semibold font-mono text-rose-600">
                  ${totalExposure.toLocaleString('en-US', { minimumFractionDigits: 2 })}
                </span>
              </div>
              <div>
                <span className="text-slate-400 block text-[10px] uppercase font-semibold">Execution Latency</span>
                <span className="font-semibold text-slate-900">
                  {investigation.duration_ms ? `${investigation.duration_ms.toFixed(0)} ms` : 'N/A'}
                </span>
              </div>
            </div>
          </div>

          {/* AI Governance Policy Notice */}
          <div className="p-4 bg-slate-50 border border-slate-200 rounded-xl text-xs text-slate-600 flex items-start space-x-3">
            <Info className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
            <div className="space-y-0.5">
              <span className="font-semibold text-slate-900">AI Risk Assessment Policy:</span>
              <p className="text-[11px] text-slate-500 leading-relaxed">
                Risk scores and agent recommendations provide diagnostic evidence to assist human controllers. An elevated risk score represents data variance or policy deviation and is never presented as legal proof of fraud or contractual breach.
              </p>
            </div>
          </div>

          {/* Risk Breakdown by Domain */}
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-2xs space-y-4">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700">
              Risk Breakdown Across Operational Vectors
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
              <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
                <span className="text-slate-500 text-[10px] uppercase font-semibold block">Reconciliation Risk</span>
                <span className="text-base font-bold text-slate-900 mt-1 block">
                  {investigation.reconciliation_risk_score.toFixed(1)} / 100
                </span>
              </div>
              <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
                <span className="text-slate-500 text-[10px] uppercase font-semibold block">Procurement Risk</span>
                <span className="text-base font-bold text-slate-900 mt-1 block">
                  {investigation.procurement_risk_score.toFixed(1)} / 100
                </span>
              </div>
              <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
                <span className="text-slate-500 text-[10px] uppercase font-semibold block">Anomaly & Fraud Risk</span>
                <span className="text-base font-bold text-slate-900 mt-1 block">
                  {investigation.fraud_risk_score.toFixed(1)} / 100
                </span>
              </div>
              <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
                <span className="text-slate-500 text-[10px] uppercase font-semibold block">Operational & BI Risk</span>
                <span className="text-base font-bold text-slate-900 mt-1 block">
                  {investigation.operational_risk_score.toFixed(1)} / 100
                </span>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Section 2: Evidence and Related Documents */}
      {activeTab === 'evidence' && (
        <div className="space-y-6">
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-2xs space-y-4">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700">
              Verified Source Records in Scope
            </h3>
            <p className="text-xs text-slate-500">
              Deterministic comparison between purchase orders, warehouse goods receipt notes, and supplier invoices.
            </p>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
              <div className="p-4 border border-slate-200 rounded-lg bg-slate-50/50 space-y-2">
                <div className="flex items-center space-x-2 text-slate-700 font-semibold">
                  <FileText className="w-4 h-4 text-brand-600" />
                  <span>Invoice Record</span>
                </div>
                <div className="space-y-1 text-slate-600">
                  <p>Status: <span className="font-semibold text-slate-900">{investigation.resolution_status}</span></p>
                  <p>Identified Variance: <span className="font-mono font-semibold text-rose-600">${totalExposure.toLocaleString()}</span></p>
                </div>
              </div>

              <div className="p-4 border border-slate-200 rounded-lg bg-slate-50/50 space-y-2">
                <div className="flex items-center space-x-2 text-slate-700 font-semibold">
                  <Building className="w-4 h-4 text-slate-600" />
                  <span>Purchase Order</span>
                </div>
                <div className="space-y-1 text-slate-600">
                  <p>Matching Vector: <span className="font-semibold text-slate-900">Line Item Price & Quantity</span></p>
                  <p>Tolerance Applied: <span className="font-mono font-semibold text-slate-900">2.0% Standard</span></p>
                </div>
              </div>

              <div className="p-4 border border-slate-200 rounded-lg bg-slate-50/50 space-y-2">
                <div className="flex items-center space-x-2 text-slate-700 font-semibold">
                  <Scale className="w-4 h-4 text-slate-600" />
                  <span>Contract Terms</span>
                </div>
                <div className="space-y-1 text-slate-600">
                  <p>Governance: <span className="font-semibold text-slate-900">Commercial MSA Terms</span></p>
                  <p>Payment Schedule: <span className="font-semibold text-slate-900">NET 30 Compliance</span></p>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Section 3: Findings */}
      {activeTab === 'findings' && (
        <div className="space-y-4">
          {investigation.findings.length === 0 ? (
            <EmptyState
              title="No Findings Logged"
              description="No discrepancy or policy findings were generated for this case."
            />
          ) : (
            investigation.findings.map((f, idx) => (
              <div
                key={f.finding_uuid || idx}
                className="p-4 bg-white rounded-xl border border-slate-200 shadow-2xs space-y-2.5"
              >
                <div className="flex items-start justify-between gap-4">
                  <div className="space-y-1">
                    <div className="flex items-center space-x-2">
                      <span
                        className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider border ${
                          f.severity === 'CRITICAL' || f.severity === 'ERROR'
                            ? 'bg-rose-50 text-rose-700 border-rose-200'
                            : f.severity === 'WARNING'
                            ? 'bg-amber-50 text-amber-700 border-amber-200'
                            : 'bg-slate-100 text-slate-700 border-slate-200'
                        }`}
                      >
                        {f.severity}
                      </span>
                      <span className="text-[10px] font-mono text-slate-400">
                        {f.persona} • {f.finding_type}
                      </span>
                    </div>
                    <h4 className="text-xs font-bold text-slate-900">{f.title}</h4>
                  </div>

                  {f.financial_impact !== undefined && f.financial_impact !== null && (
                    <div className="text-right shrink-0">
                      <span className="text-[10px] text-slate-400 uppercase font-semibold block">Exposure</span>
                      <span className="text-xs font-bold font-mono text-rose-600">
                        ${Number(f.financial_impact).toLocaleString('en-US', { minimumFractionDigits: 2 })}
                      </span>
                    </div>
                  )}
                </div>

                <p className="text-xs text-slate-600 leading-relaxed">{f.description}</p>

                {f.evidence_citations && Object.keys(f.evidence_citations).length > 0 && (
                  <div className="p-2.5 bg-slate-50 rounded-lg border border-slate-100 text-[11px] text-slate-500 font-mono space-y-1">
                    <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
                      Evidence Citation:
                    </span>
                    <pre className="whitespace-pre-wrap overflow-x-auto">
                      {JSON.stringify(f.evidence_citations, null, 2)}
                    </pre>
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      )}

      {/* Section 4: AI Agent Analysis */}
      {activeTab === 'agents' && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {Object.entries(investigation.agent_execution_statuses || {}).map(([persona, info]: [string, any]) => (
            <div
              key={persona}
              className="p-4 bg-white rounded-xl border border-slate-200 shadow-2xs space-y-2"
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center space-x-2">
                  <Bot className="w-4 h-4 text-brand-600" />
                  <span className="text-xs font-bold text-slate-900">{persona}</span>
                </div>
                <span className="px-2 py-0.5 rounded text-[10px] font-bold uppercase bg-slate-100 text-slate-700">
                  {info.status || 'SUCCESS'}
                </span>
              </div>
              <p className="text-xs text-slate-500 leading-relaxed">
                {info.summary || 'Agent execution completed deterministic business rules and verified records.'}
              </p>
              {info.execution_time_ms && (
                <div className="pt-2 border-t border-slate-100 text-[10px] text-slate-400 font-mono">
                  Execution time: {info.execution_time_ms.toFixed(1)} ms
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Section 5: Recommended Actions */}
      {activeTab === 'actions' && (
        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-2xs space-y-4">
          <div className="flex items-center space-x-2 text-xs font-bold uppercase tracking-wider text-slate-700">
            <CheckCircle2 className="w-4 h-4 text-brand-600" />
            <span>Workflow Decision & Recommendation</span>
          </div>

          <div className="p-4 bg-slate-50 rounded-lg border border-slate-100 space-y-2">
            <span className="text-xs font-semibold text-slate-900">System Recommendation:</span>
            <div className="font-mono font-bold text-slate-800 text-xs">
              {investigation.recommendation}
            </div>
            <p className="text-xs text-slate-500">
              Based on synthesized cross-agent analysis. Human approval is required prior to applying disbursements or contractual adjustments.
            </p>
          </div>

          {investigation.resolution_decision && (
            <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-lg text-xs space-y-1">
              <span className="font-bold text-emerald-900">Resolution Recorded:</span>
              <p className="font-mono text-emerald-800">{investigation.resolution_decision}</p>
              {investigation.resolution_notes && (
                <p className="text-emerald-700 mt-1">{investigation.resolution_notes}</p>
              )}
            </div>
          )}

          <div className="pt-2 flex items-center space-x-2">
            <Button variant="primary" size="sm" onClick={() => setResolveModalOpen(true)}>
              Record Controller Decision
            </Button>
            <Button variant="outline" size="sm" onClick={() => setReviewModalOpen(true)}>
              Escalate to Reviewer
            </Button>
          </div>
        </div>
      )}

      {/* Section 6: Activity & Audit History */}
      {activeTab === 'audit' && (
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-2xs">
          <div className="px-5 py-3.5 border-b border-slate-100 font-semibold text-xs text-slate-900">
            Immutable Audit Trail
          </div>
          <div className="divide-y divide-slate-100 text-xs">
            {investigation.audit_trail && investigation.audit_trail.length > 0 ? (
              investigation.audit_trail.map((entry: any, index: number) => (
                <div key={index} className="px-5 py-3 flex items-center justify-between">
                  <div className="space-y-0.5">
                    <span className="font-semibold text-slate-800">{entry.action || 'EVENT'}</span>
                    <p className="text-slate-500 text-[11px]">{entry.details || entry.description || 'Audit event recorded'}</p>
                  </div>
                  <span className="font-mono text-[10px] text-slate-400">
                    {entry.timestamp ? new Date(entry.timestamp).toLocaleString() : 'Recent'}
                  </span>
                </div>
              ))
            ) : (
              <div className="p-8 text-center text-xs text-slate-400">
                No external audit events logged yet. System creation timestamp: {new Date(investigation.created_at).toLocaleString()}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Assign Modal */}
      {assignModalOpen && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-2xs z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl border border-slate-200 p-6 max-w-sm w-full space-y-4 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-100 pb-2">
              <h3 className="text-xs font-bold text-slate-900">Assign Case</h3>
              <button onClick={() => setAssignModalOpen(false)} className="text-slate-400 hover:text-slate-600">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">User ID</label>
              <input
                type="number"
                value={assignedUserId}
                onChange={(e) => setAssignedUserId(Number(e.target.value))}
                className="w-full px-3 py-1.5 text-xs border border-slate-200 rounded-lg bg-slate-50 text-slate-800 focus:bg-white"
              />
            </div>
            <div className="flex justify-end space-x-2 pt-2">
              <Button variant="outline" size="sm" onClick={() => setAssignModalOpen(false)}>
                Cancel
              </Button>
              <Button variant="primary" size="sm" isLoading={isSubmitting} onClick={handleAssign}>
                Save Assignment
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Review Request Modal */}
      {reviewModalOpen && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-2xs z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl border border-slate-200 p-6 max-w-md w-full space-y-4 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-100 pb-2">
              <h3 className="text-xs font-bold text-slate-900">Request Review</h3>
              <button onClick={() => setReviewModalOpen(false)} className="text-slate-400 hover:text-slate-600">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Notes for Reviewer</label>
              <textarea
                rows={3}
                value={reviewNotes}
                onChange={(e) => setReviewNotes(e.target.value)}
                placeholder="Explain the required verification..."
                className="w-full px-3 py-2 text-xs border border-slate-200 rounded-lg bg-slate-50 text-slate-800 focus:bg-white"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Missing Documents (Comma-separated)</label>
              <input
                type="text"
                value={missingDocsInput}
                onChange={(e) => setMissingDocsInput(e.target.value)}
                placeholder="GRN-102, Signed Rate Sheet"
                className="w-full px-3 py-1.5 text-xs border border-slate-200 rounded-lg bg-slate-50 text-slate-800 focus:bg-white"
              />
            </div>
            <div className="flex justify-end space-x-2 pt-2">
              <Button variant="outline" size="sm" onClick={() => setReviewModalOpen(false)}>
                Cancel
              </Button>
              <Button variant="primary" size="sm" isLoading={isSubmitting} onClick={handleRequestReview}>
                Submit Request
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Resolve Modal */}
      {resolveModalOpen && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-2xs z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl border border-slate-200 p-6 max-w-md w-full space-y-4 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-100 pb-2">
              <h3 className="text-xs font-bold text-slate-900">Resolve Investigation</h3>
              <button onClick={() => setResolveModalOpen(false)} className="text-slate-400 hover:text-slate-600">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Controller Decision</label>
              <select
                value={resolveDecision}
                onChange={(e: any) => setResolveDecision(e.target.value)}
                className="w-full px-3 py-1.5 text-xs border border-slate-200 rounded-lg bg-slate-50 text-slate-800 focus:bg-white"
              >
                <option value="APPROVE_MANUAL">Approve Manual (Discrepancy within commercial tolerance)</option>
                <option value="REJECT">Reject (Return to vendor for credit note)</option>
                <option value="CREDIT_NOTE_REQUESTED">Credit Note Requested</option>
                <option value="DISPUTED">Disputed</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Resolution Rationale / Audit Notes</label>
              <textarea
                rows={3}
                value={resolveNotes}
                onChange={(e) => setResolveNotes(e.target.value)}
                placeholder="State verified factual justification..."
                className="w-full px-3 py-2 text-xs border border-slate-200 rounded-lg bg-slate-50 text-slate-800 focus:bg-white"
              />
            </div>
            <div className="flex justify-end space-x-2 pt-2">
              <Button variant="outline" size="sm" onClick={() => setResolveModalOpen(false)}>
                Cancel
              </Button>
              <Button variant="primary" size="sm" isLoading={isSubmitting} onClick={handleResolve}>
                Confirm Resolution
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default InvestigationWorkspacePage;
