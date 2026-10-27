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
  const [activeTab, setActiveTab] = useState<string>('finance');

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
      const updated = await investigationService.requestReview(id, reviewNotes.trim(), docs);
      setInvestigation(updated);
      setReviewModalOpen(false);
      setReviewNotes('');
      setMissingDocsInput('');
      setActionSuccess('Review requested and status changed to IN_REVIEW.');
      setTimeout(() => setActionSuccess(null), 4000);
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Failed to request review.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleResolve = async () => {
    if (!id || !resolveNotes.trim()) return;
    setIsSubmitting(true);
    try {
      const updated = await investigationService.resolveInvestigation(id, resolveDecision, resolveNotes.trim());
      setInvestigation(updated);
      setResolveModalOpen(false);
      setResolveNotes('');
      setActionSuccess(`Investigation formally resolved as ${resolveDecision}.`);
      setTimeout(() => setActionSuccess(null), 4000);
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Failed to resolve investigation.');
    } finally {
      setIsSubmitting(false);
    }
  };

  if (isLoading) {
    return (
      <div className="py-20 flex flex-col items-center justify-center space-y-3">
        <LoadingSpinner size="lg" />
        <p className="text-sm font-medium text-slate-500">Retrieving multi-agent investigation dossier...</p>
      </div>
    );
  }

  if (error || !investigation) {
    return (
      <div className="py-12">
        <EmptyState
          title="Investigation Record Not Found"
          description={error || 'The requested investigation session does not exist in this tenant organization.'}
          icon={<ShieldAlert className="w-12 h-12 text-rose-500" />}
          action={
            <Button variant="outline" onClick={() => navigate('/investigations')} leftIcon={<ArrowLeft className="w-4 h-4" />}>
              Return to Investigation Center
            </Button>
          }
        />
      </div>
    );
  }

  // Filter findings by active tab
  const tabPersonaMap: Record<string, string> = {
    finance: 'FINANCE_MATCHING_AGENT',
    supplier: 'SUPPLIER_INTELLIGENCE_AGENT',
    contract: 'CONTRACT_COMPLIANCE_AGENT',
    fraud: 'FRAUD_ANOMALY_AGENT',
    forecasting: 'FORECASTING_BI_AGENT',
    workflow: 'WORKFLOW_RESOLUTION_AGENT',
  };

  const activePersona = tabPersonaMap[activeTab];
  const tabFindings = investigation.findings.filter((f) => f.persona === activePersona);
  const agentStatusInfo = investigation.agent_execution_statuses
    ? Object.values(investigation.agent_execution_statuses).find((s) => s.persona === activePersona)
    : undefined;

  const totalExposure = investigation.findings.reduce(
    (acc, f) => acc + (f.financial_impact && f.financial_impact > 0 ? f.financial_impact : 0),
    0
  );

  return (
    <div className="space-y-6 pb-12">
      {/* Top Breadcrumb & Actions Bar */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-200 pb-4">
        <div>
          <div className="flex items-center space-x-2 text-xs text-slate-500 mb-1">
            <Link to="/investigations" className="hover:text-brand-600 font-medium transition-colors">
              Investigation Center
            </Link>
            <ChevronRight className="w-3.5 h-3.5" />
            <span className="font-mono text-slate-700">{investigation.session_uuid}</span>
          </div>
          <div className="flex items-center space-x-3">
            <h1 className="text-xl font-bold text-slate-900 tracking-tight">Case Dossier</h1>
            <span
              className={`px-2.5 py-0.5 rounded-full text-xs font-bold uppercase tracking-wider border ${
                investigation.resolution_status === 'RESOLVED'
                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                  : investigation.resolution_status === 'IN_REVIEW'
                  ? 'bg-amber-50 text-amber-700 border-amber-200'
                  : 'bg-blue-50 text-blue-700 border-blue-200'
              }`}
            >
              {investigation.resolution_status}
            </span>
            <span
              className={`px-2 py-0.5 rounded text-xs font-bold uppercase tracking-wider border ${
                investigation.risk_level === 'CRITICAL'
                  ? 'bg-rose-100 text-rose-800 border-rose-300'
                  : investigation.risk_level === 'HIGH'
                  ? 'bg-orange-100 text-orange-800 border-orange-300'
                  : investigation.risk_level === 'MEDIUM'
                  ? 'bg-amber-100 text-amber-800 border-amber-300'
                  : 'bg-emerald-100 text-emerald-800 border-emerald-300'
              }`}
            >
              Risk: {investigation.risk_level} ({investigation.composite_risk_score.toFixed(1)}/100)
            </span>
          </div>
        </div>

        {/* Human Action Controls */}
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

      {/* Executive Summary Card */}
      <Card className="border-l-4 border-l-brand-600 bg-gradient-to-r from-slate-900 to-slate-800 text-white shadow-md">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="space-y-2 flex-1">
            <div className="flex items-center space-x-2 text-xs font-semibold uppercase tracking-wider text-brand-300">
              <Sparkles className="w-4 h-4 text-brand-400" />
              <span>Multi-Agent Executive Synthesis</span>
            </div>
            <p className="text-sm text-slate-200 leading-relaxed font-normal">
              {investigation.executive_summary ||
                'Multi-agent investigation completed across 6 specialist domains with rigorous cross-agent consensus.'}
            </p>
            <div className="flex flex-wrap items-center gap-4 text-xs text-slate-400 pt-1">
              <span>
                Tenant: <strong className="text-white">{investigation.tenant_id}</strong>
              </span>
              <span>•</span>
              <span>
                Recommendation:{' '}
                <strong className="text-amber-400 font-mono uppercase">{investigation.recommendation}</strong>
              </span>
              <span>•</span>
              <span>
                Identified Variance Exposure:{' '}
                <strong className="text-rose-400 font-mono">${totalExposure.toLocaleString('en-US', { minimumFractionDigits: 2 })}</strong>
              </span>
              <span>•</span>
              <span>
                Execution Latency:{' '}
                <strong className="text-slate-200">{investigation.duration_ms ? `${investigation.duration_ms.toFixed(0)}ms` : 'N/A'}</strong>
              </span>
            </div>
          </div>

          {/* Composite Risk Score Radial Card */}
          <div className="shrink-0 flex items-center justify-center p-4 bg-slate-800/80 rounded-xl border border-slate-700/80">
            <div className="text-center">
              <div className="text-3xl font-extrabold text-white tracking-tight">
                {investigation.composite_risk_score.toFixed(1)}
              </div>
              <div className="text-[10px] uppercase font-bold tracking-widest text-slate-400">Composite Risk</div>
              <div className="text-[11px] font-semibold text-amber-400 mt-0.5">{investigation.risk_level} SEVERITY</div>
            </div>
          </div>
        </div>
      </Card>

      {/* 4-Axis Risk Dimension Meters */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm space-y-2">
          <div className="flex justify-between items-center text-xs">
            <span className="font-semibold text-slate-700">Reconciliation (35%)</span>
            <span className="font-mono font-bold text-slate-900">{investigation.reconciliation_risk_score.toFixed(1)}</span>
          </div>
          <div className="w-full bg-slate-100 rounded-full h-2 overflow-hidden">
            <div
              className={`h-full ${investigation.reconciliation_risk_score > 50 ? 'bg-rose-500' : 'bg-brand-500'}`}
              style={{ width: `${Math.min(100, investigation.reconciliation_risk_score)}%` }}
            />
          </div>
          <p className="text-[11px] text-slate-500">Arithmetic, PO prices & GRN line variances</p>
        </div>

        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm space-y-2">
          <div className="flex justify-between items-center text-xs">
            <span className="font-semibold text-slate-700">Procurement & Legal (25%)</span>
            <span className="font-mono font-bold text-slate-900">{investigation.procurement_risk_score.toFixed(1)}</span>
          </div>
          <div className="w-full bg-slate-100 rounded-full h-2 overflow-hidden">
            <div
              className={`h-full ${investigation.procurement_risk_score > 50 ? 'bg-rose-500' : 'bg-emerald-500'}`}
              style={{ width: `${Math.min(100, investigation.procurement_risk_score)}%` }}
            />
          </div>
          <p className="text-[11px] text-slate-500">Supplier timeliness, caps & contract terms</p>
        </div>

        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm space-y-2">
          <div className="flex justify-between items-center text-xs">
            <span className="font-semibold text-slate-700">Fraud & Anomaly (25%)</span>
            <span className="font-mono font-bold text-slate-900">{investigation.fraud_risk_score.toFixed(1)}</span>
          </div>
          <div className="w-full bg-slate-100 rounded-full h-2 overflow-hidden">
            <div
              className={`h-full ${investigation.fraud_risk_score > 50 ? 'bg-rose-600' : 'bg-indigo-500'}`}
              style={{ width: `${Math.min(100, investigation.fraud_risk_score)}%` }}
            />
          </div>
          <p className="text-[11px] text-slate-500">Duplicate invoices, structuring & bank mismatch</p>
        </div>

        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-sm space-y-2">
          <div className="flex justify-between items-center text-xs">
            <span className="font-semibold text-slate-700">Operational & Aging (15%)</span>
            <span className="font-mono font-bold text-slate-900">{investigation.operational_risk_score.toFixed(1)}</span>
          </div>
          <div className="w-full bg-slate-100 rounded-full h-2 overflow-hidden">
            <div
              className={`h-full ${investigation.operational_risk_score > 50 ? 'bg-rose-500' : 'bg-amber-500'}`}
              style={{ width: `${Math.min(100, investigation.operational_risk_score)}%` }}
            />
          </div>
          <p className="text-[11px] text-slate-500">Overdue debt aging (0-30, 31-60, 61-90, 90+)</p>
        </div>
      </div>

      {/* Specialist Agent Tabs */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        {/* Tab Headers */}
        <div className="border-b border-slate-200 bg-slate-50/60 px-4 flex flex-wrap gap-1">
          {[
            { id: 'finance', name: 'Finance Matching', icon: <DollarSign className="w-4 h-4" /> },
            { id: 'supplier', name: 'Supplier Intelligence', icon: <Building className="w-4 h-4" /> },
            { id: 'contract', name: 'Contract Compliance', icon: <Scale className="w-4 h-4" /> },
            { id: 'fraud', name: 'Fraud & Anomaly', icon: <ShieldAlert className="w-4 h-4" /> },
            { id: 'forecasting', name: 'Forecasting & BI', icon: <TrendingDown className="w-4 h-4" /> },
            { id: 'workflow', name: 'Resolution & Drafts', icon: <Send className="w-4 h-4" /> },
          ].map((tab) => {
            const isActive = activeTab === tab.id;
            const persona = tabPersonaMap[tab.id];
            const count = investigation.findings.filter((f) => f.persona === persona).length;

            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center space-x-2 py-3 px-4 border-b-2 font-medium text-xs transition-colors ${
                  isActive
                    ? 'border-brand-600 text-brand-700 bg-white font-semibold'
                    : 'border-transparent text-slate-600 hover:text-slate-900 hover:bg-slate-100/70'
                }`}
              >
                <span>{tab.icon}</span>
                <span>{tab.name}</span>
                {count > 0 && (
                  <span
                    className={`ml-1.5 px-1.5 py-0.2 rounded-full text-[10px] font-bold ${
                      isActive ? 'bg-brand-100 text-brand-800' : 'bg-slate-200 text-slate-700'
                    }`}
                  >
                    {count}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        {/* Tab Body */}
        <div className="p-6 space-y-6">
          {/* Agent Meta & Data Sufficiency Bar */}
          {agentStatusInfo && (
            <div className="p-3 bg-slate-50 border border-slate-200 rounded-lg flex flex-col sm:flex-row sm:items-center justify-between text-xs gap-3">
              <div className="flex items-center space-x-3">
                <span className="font-semibold text-slate-800">{agentStatusInfo.persona}</span>
                <span
                  className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                    agentStatusInfo.status === 'SUCCESS'
                      ? 'bg-emerald-100 text-emerald-800'
                      : 'bg-rose-100 text-rose-800'
                  }`}
                >
                  {agentStatusInfo.status}
                </span>
                <span className="text-slate-400">•</span>
                <span className="text-slate-600">Latency: {agentStatusInfo.duration_ms.toFixed(1)}ms</span>
              </div>

              {/* Data Sufficiency Badge */}
              <div className="flex items-center space-x-2">
                <span className="text-slate-500 font-medium">Data Sufficiency:</span>
                <span
                  className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${
                    agentStatusInfo.data_sufficiency === 'SUFFICIENT'
                      ? 'bg-emerald-100 text-emerald-800 border border-emerald-200'
                      : 'bg-amber-100 text-amber-800 border border-amber-300'
                  }`}
                >
                  {agentStatusInfo.data_sufficiency}
                </span>
              </div>
            </div>
          )}

          {/* Tab Specific Content */}
          {activeTab === 'workflow' ? (
            <div className="space-y-6">
              {/* Actionable Investigation Tasks */}
              <div>
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 mb-3 flex items-center space-x-2">
                  <CheckCircle2 className="w-4 h-4 text-brand-600" />
                  <span>Actionable Follow-up Tasks</span>
                </h4>
                {investigation.tasks && investigation.tasks.length > 0 ? (
                  <div className="space-y-2">
                    {investigation.tasks.map((task, idx) => (
                      <div
                        key={idx}
                        className="p-3.5 bg-slate-50 border border-slate-200 rounded-lg flex items-start justify-between gap-4"
                      >
                        <div className="space-y-1">
                          <div className="flex items-center space-x-2">
                            <span className="font-semibold text-xs text-slate-900">{task.title}</span>
                            <span className="px-1.5 py-0.2 bg-slate-200 text-slate-700 rounded text-[10px] font-mono">
                              {task.task_id}
                            </span>
                          </div>
                          <p className="text-xs text-slate-600 font-normal">{task.description}</p>
                        </div>
                        <div className="shrink-0 flex items-center space-x-2 text-xs">
                          <span className="px-2 py-0.5 bg-brand-50 text-brand-700 border border-brand-200 rounded font-medium">
                            Role: {task.assigned_role}
                          </span>
                          <span
                            className={`px-2 py-0.5 rounded font-bold text-[10px] uppercase ${
                              task.priority === 'CRITICAL' || task.priority === 'HIGH'
                                ? 'bg-rose-100 text-rose-800'
                                : 'bg-slate-200 text-slate-700'
                            }`}
                          >
                            {task.priority}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-slate-500 italic">No automated follow-up tasks required.</p>
                )}
              </div>

              {/* Draft Messages with Human Authorization Requirement */}
              <div className="pt-2">
                <div className="flex items-center justify-between mb-3">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center space-x-2">
                    <Send className="w-4 h-4 text-brand-600" />
                    <span>Prepared Draft Correspondence (Human Authorization Required)</span>
                  </h4>
                  <span className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-bold bg-amber-50 text-amber-800 border border-amber-300">
                    <Lock className="w-3 h-3 mr-1" />
                    DO NOT AUTO-SEND
                  </span>
                </div>

                {tabFindings
                  .filter((f) => f.finding_type === 'WORKFLOW_RESOLUTION_PLAN')
                  .map((plan, idx) => (
                    <div key={idx} className="p-4 bg-amber-50/50 border border-amber-200 rounded-lg space-y-3 mb-3">
                      <div className="flex justify-between items-center text-xs">
                        <span className="font-semibold text-slate-900">Recommended Routing:</span>
                        <span className="font-bold text-brand-700 font-mono">
                          {plan.evidence_citations?.recommendation} → {plan.evidence_citations?.recommended_role}
                        </span>
                      </div>
                      <p className="text-xs text-slate-700">{plan.description}</p>
                    </div>
                  ))}
              </div>
            </div>
          ) : (
            /* Standard Findings List for Domain Agents */
            <div className="space-y-3">
              {tabFindings.length === 0 ? (
                <div className="py-8 text-center text-slate-400 text-xs">
                  <CheckCircle2 className="w-8 h-8 text-emerald-400 mx-auto mb-2 opacity-60" />
                  No discrepancies or negative risk indicators recorded by {tabPersonaMap[activeTab]}.
                </div>
              ) : (
                tabFindings.map((finding) => (
                  <div
                    key={finding.finding_uuid}
                    className={`p-4 rounded-xl border text-xs space-y-2 transition-shadow ${
                      finding.severity === 'CRITICAL'
                        ? 'bg-rose-50/40 border-rose-200'
                        : finding.severity === 'ERROR'
                        ? 'bg-rose-50/20 border-rose-200'
                        : finding.severity === 'WARNING'
                        ? 'bg-amber-50/30 border-amber-200'
                        : 'bg-slate-50/80 border-slate-200'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div className="flex items-center space-x-2">
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${
                            finding.severity === 'CRITICAL'
                              ? 'bg-rose-600 text-white'
                              : finding.severity === 'ERROR'
                              ? 'bg-rose-500 text-white'
                              : finding.severity === 'WARNING'
                              ? 'bg-amber-500 text-white'
                              : 'bg-slate-500 text-white'
                          }`}
                        >
                          {finding.severity}
                        </span>
                        <span className="font-bold text-slate-900 text-xs">{finding.title}</span>
                      </div>
                      {finding.financial_impact !== null && finding.financial_impact !== undefined && finding.financial_impact !== 0 && (
                        <div className="shrink-0 font-mono font-bold text-xs text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                          {finding.financial_impact > 0 ? `-$${finding.financial_impact.toFixed(2)}` : `+$${Math.abs(finding.financial_impact).toFixed(2)}`}
                        </div>
                      )}
                    </div>

                    <p className="text-slate-700 leading-relaxed font-normal">{finding.description}</p>

                    {/* Auditable Evidence Citations */}
                    {finding.evidence_citations && Object.keys(finding.evidence_citations).length > 0 && (
                      <div className="pt-2 border-t border-slate-200/80 mt-2">
                        <p className="text-[10px] uppercase font-bold tracking-wider text-slate-500 mb-1">
                          Auditable Evidence & Deterministic Formula:
                        </p>
                        <pre className="p-2.5 bg-slate-900 text-slate-200 rounded-lg text-[11px] font-mono overflow-x-auto whitespace-pre-wrap">
                          {JSON.stringify(finding.evidence_citations, null, 2)}
                        </pre>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      </div>

      {/* Immutable Audit Trail Timeline */}
      <Card title="Chronological Audit Trail & Governance Log" subtitle="Cryptographically logged session progression">
        {investigation.audit_trail && investigation.audit_trail.length > 0 ? (
          <div className="relative border-l-2 border-slate-200 ml-3 space-y-4 py-2">
            {investigation.audit_trail.map((step, idx) => (
              <div key={idx} className="relative pl-6">
                <span className="absolute -left-1.5 top-1 w-3 h-3 rounded-full bg-brand-500 ring-4 ring-white" />
                <div className="flex flex-col sm:flex-row sm:items-center justify-between text-xs gap-1">
                  <span className="font-bold text-slate-900 font-mono">{step.step}</span>
                  <span className="text-[11px] text-slate-400 font-mono">
                    {new Date(step.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
                  </span>
                </div>
                {step.details && <p className="text-xs text-slate-600 mt-0.5">{step.details}</p>}
                {step.duration_ms && (
                  <span className="inline-block text-[10px] text-slate-400 mt-0.5">Duration: {step.duration_ms}ms</span>
                )}
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs text-slate-400 italic">No audit trail records logged.</p>
        )}
      </Card>

      {/* MODAL 1: Assign Reviewer */}
      {assignModalOpen && (
        <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl max-w-md w-full p-6 space-y-4">
            <h3 className="text-sm font-bold text-slate-900">Assign Investigation Reviewer</h3>
            <p className="text-xs text-slate-500">
              Select the responsible AP Specialist, Auditor, or Legal Counsel to review and resolve this case.
            </p>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Assigned User ID</label>
              <input
                type="number"
                min="1"
                value={assignedUserId}
                onChange={(e) => setAssignedUserId(Number(e.target.value))}
                className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:ring-1 focus:ring-brand-500"
              />
            </div>
            <div className="flex justify-end space-x-2 pt-2">
              <Button variant="outline" size="sm" onClick={() => setAssignModalOpen(false)}>
                Cancel
              </Button>
              <Button variant="primary" size="sm" onClick={handleAssign} isLoading={isSubmitting}>
                Save Assignment
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* MODAL 2: Request Review */}
      {reviewModalOpen && (
        <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl max-w-md w-full p-6 space-y-4">
            <h3 className="text-sm font-bold text-slate-900">Request Information or Documentation</h3>
            <p className="text-xs text-slate-500">
              Places this case in <strong className="text-amber-600">IN_REVIEW</strong> and records required items.
            </p>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Review Instructions / Notes</label>
              <textarea
                rows={3}
                value={reviewNotes}
                onChange={(e) => setReviewNotes(e.target.value)}
                placeholder="e.g. Please upload signed Goods Receipt Note from warehouse supervisor."
                className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:ring-1 focus:ring-brand-500"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Missing Document Tags (Comma separated)
              </label>
              <input
                type="text"
                value={missingDocsInput}
                onChange={(e) => setMissingDocsInput(e.target.value)}
                placeholder="e.g. GRN_SIGNED, REVISED_INVOICE"
                className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:ring-1 focus:ring-brand-500"
              />
            </div>
            <div className="flex justify-end space-x-2 pt-2">
              <Button variant="outline" size="sm" onClick={() => setReviewModalOpen(false)}>
                Cancel
              </Button>
              <Button
                variant="primary"
                size="sm"
                onClick={handleRequestReview}
                isLoading={isSubmitting}
                disabled={!reviewNotes.trim()}
              >
                Submit Request
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* MODAL 3: Formally Resolve Case */}
      {resolveModalOpen && (
        <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-2xl max-w-lg w-full p-6 space-y-4">
            <div className="flex items-center space-x-2 text-brand-700">
              <CheckCircle2 className="w-5 h-5 text-brand-600" />
              <h3 className="text-sm font-bold text-slate-900">Formal Human Resolution Decision</h3>
            </div>
            <div className="p-3 bg-amber-50 border border-amber-200 rounded-lg text-xs text-amber-800">
              <span className="font-bold">Enterprise Safety Policy:</span> Discrepancies and variances require explicit
              human decision recording. Automated payout release is strictly disallowed.
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Resolution Decision</label>
              <select
                value={resolveDecision}
                onChange={(e) => setResolveDecision(e.target.value as ResolutionDecision)}
                className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:ring-1 focus:ring-brand-500 bg-white"
              >
                <option value="APPROVE_MANUAL">APPROVE_MANUAL (Authorized exception approval)</option>
                <option value="REJECT">REJECT (Decline payment and return to vendor)</option>
                <option value="CREDIT_NOTE_REQUESTED">CREDIT_NOTE_REQUESTED (Wait for vendor credit memo)</option>
                <option value="DISPUTED">DISPUTED (Flagged for procurement contract arbitration)</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Auditor Justification & Notes <span className="text-rose-500">*</span>
              </label>
              <textarea
                rows={3}
                value={resolveNotes}
                onChange={(e) => setResolveNotes(e.target.value)}
                placeholder="Explain the rationale for this decision to satisfy internal SOX / AP compliance..."
                className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:ring-1 focus:ring-brand-500"
              />
            </div>

            <div className="flex justify-end space-x-2 pt-2">
              <Button variant="outline" size="sm" onClick={() => setResolveModalOpen(false)}>
                Cancel
              </Button>
              <Button
                variant="primary"
                size="sm"
                onClick={handleResolve}
                isLoading={isSubmitting}
                disabled={!resolveNotes.trim()}
              >
                Confirm Formal Resolution
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default InvestigationWorkspacePage;
