import React, { useState, useEffect } from 'react';
import {
  Sparkles,
  Bot,
  Shield,
  FileCheck2,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  HelpCircle,
  Search,
  Layers,
  ArrowRight,
  TrendingUp,
  DollarSign,
  Send,
  RefreshCw,
  Eye,
  Gavel,
  CheckSquare,
} from 'lucide-react';
import { multiAgentService } from '../../services/multiAgentService';
import {
  MultiAgentSession,
  SpecialistFinding,
  SpecialistCatalogItem,
  RiskLevel,
  RecommendationType,
} from '../../types/multiAgent';

export const MultiAgentCommandCenterPage: React.FC = () => {
  const [specialists, setSpecialists] = useState<SpecialistCatalogItem[]>([]);
  const [activeSession, setActiveSession] = useState<MultiAgentSession | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Investigation Form State
  const [invoiceNumber, setInvoiceNumber] = useState('INV-2026-9812');
  const [vendorCode, setVendorCode] = useState('VEND-APEX-01');
  const [strictness, setStrictness] = useState<'STANDARD' | 'STRICT' | 'RELAXED'>('STANDARD');
  const [focusAreas, setFocusAreas] = useState<string[]>(['RECONCILIATION', 'PROCUREMENT', 'FRAUD_RISK']);
  const [humanInstruction, setHumanInstruction] = useState('');

  // Active Findings Filter Tab
  const [activeTab, setActiveTab] = useState<'ALL' | 'RECONCILIATION' | 'PROCUREMENT' | 'FRAUD_RISK'>('ALL');

  // Interactive Ensemble Chat State
  const [chatMessage, setChatMessage] = useState('');
  const [chatTarget, setChatTarget] = useState<string>('CHIEF_CONTROLLER');
  const [chatSending, setChatSending] = useState(false);

  // Decision State
  const [decisionFeedback, setDecisionFeedback] = useState<string | null>(null);

  // Load specialists catalog on mount
  useEffect(() => {
    loadSpecialists();
  }, []);

  const loadSpecialists = async () => {
    try {
      const data = await multiAgentService.getSpecialists();
      setSpecialists(data);
    } catch (err: any) {
      console.error('Failed to load specialists catalog:', err);
    }
  };

  const handleLaunchInvestigation = async () => {
    setLoading(true);
    setError(null);
    setDecisionFeedback(null);
    try {
      const session = await multiAgentService.launchInvestigation({
        invoice_number: invoiceNumber,
        vendor_code: vendorCode,
        focus_areas: focusAreas,
        strictness_level: strictness,
        human_instruction: humanInstruction || undefined,
      });
      setActiveSession(session);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err.message || 'Failed to dispatch multi-agent investigation.');
    } finally {
      setLoading(false);
    }
  };

  const handleSendChatMessage = async () => {
    if (!chatMessage.trim()) return;
    setChatSending(true);
    try {
      const resp = await multiAgentService.collaborativeChat({
        session_uuid: activeSession?.session_uuid,
        message: chatMessage,
        target_persona: chatTarget,
      });
      if (activeSession) {
        // Append new delegation message to active session
        setActiveSession({
          ...activeSession,
          messages: [...activeSession.messages, ...resp.delegations],
        });
      }
      setChatMessage('');
    } catch (err: any) {
      console.error('Collaborative chat failed:', err);
    } finally {
      setChatSending(false);
    }
  };

  const toggleFocusArea = (area: string) => {
    if (focusAreas.includes(area)) {
      if (focusAreas.length > 1) {
        setFocusAreas(focusAreas.filter((a) => a !== area));
      }
    } else {
      setFocusAreas([...focusAreas, area]);
    }
  };

  const filteredFindings = (activeSession?.findings || []).filter((f) => {
    if (activeTab === 'ALL') return true;
    if (activeTab === 'RECONCILIATION') return f.persona === 'RECONCILIATION_SPECIALIST';
    if (activeTab === 'PROCUREMENT') return f.persona === 'PROCUREMENT_SPECIALIST';
    if (activeTab === 'FRAUD_RISK') return f.persona === 'FRAUD_RISK_SPECIALIST';
    return true;
  });

  const getRiskBadgeColor = (level?: RiskLevel) => {
    switch (level) {
      case 'CRITICAL':
        return 'bg-red-950 text-red-300 border-red-700';
      case 'HIGH':
        return 'bg-orange-950 text-orange-300 border-orange-700';
      case 'MEDIUM':
        return 'bg-amber-950 text-amber-300 border-amber-700';
      default:
        return 'bg-emerald-950 text-emerald-300 border-emerald-700';
    }
  };

  const getRecommendationBadge = (rec?: RecommendationType) => {
    switch (rec) {
      case 'AUTO_APPROVE':
        return {
          label: 'AUTO-APPROVE: Cleared for ERP Settlement',
          color: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
          icon: <CheckCircle2 className="w-5 h-5 text-emerald-400" />,
        };
      case 'REJECT_FRAUD':
        return {
          label: 'REJECT / FREEZE: Forensic Fraud Suspected',
          color: 'bg-red-500/20 text-red-300 border-red-500/40',
          icon: <XCircle className="w-5 h-5 text-red-400" />,
        };
      case 'ESCALATE_LEGAL':
        return {
          label: 'LEGAL ESCALATION: Contract Non-Compliance',
          color: 'bg-purple-500/20 text-purple-300 border-purple-500/40',
          icon: <Gavel className="w-5 h-5 text-purple-400" />,
        };
      default:
        return {
          label: 'HUMAN REVIEW REQUIRED: Discrepancy Clearance',
          color: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
          icon: <AlertTriangle className="w-5 h-5 text-amber-400" />,
        };
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 p-6 space-y-6">
      {/* 1. Header Banner */}
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center bg-slate-900/90 border border-slate-800 rounded-xl p-6 shadow-xl backdrop-blur-md gap-4">
        <div>
          <div className="flex items-center gap-3">
            <div className="p-2.5 bg-indigo-600/30 border border-indigo-500/40 rounded-lg text-indigo-400">
              <Sparkles className="w-6 h-6 animate-pulse" />
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-white flex items-center gap-2">
                Multi-Agent Intelligence Command Center
                <span className="text-xs px-2.5 py-0.5 rounded-full bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 uppercase tracking-wider font-semibold">
                  Enterprise Ensemble
                </span>
              </h1>
              <p className="text-sm text-slate-400 mt-1">
                Autonomous collaboration between Chief Controller, Accounts Payable, Procurement Legal, and Forensic Fraud Risk specialists.
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-slate-800/80 border border-slate-700 text-xs text-slate-300">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping" />
            <span>Ensemble Online: 4 Specialists Active</span>
          </div>
          <button
            onClick={handleLaunchInvestigation}
            disabled={loading}
            className="flex items-center gap-2 bg-gradient-to-r from-indigo-600 to-blue-600 hover:from-indigo-500 hover:to-blue-500 text-white font-medium px-4 py-2 rounded-lg text-sm shadow-lg transition-all duration-200 disabled:opacity-50"
          >
            {loading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
            {loading ? 'Investigating Ensemble...' : 'Run Investigation'}
          </button>
        </div>
      </div>

      {error && (
        <div className="bg-red-950/80 border border-red-800 text-red-200 px-4 py-3 rounded-lg text-sm flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-red-400 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* 2. Investigation Trigger & Parameter Bar */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-5 shadow-md">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400 mb-3 flex items-center gap-2">
          <Layers className="w-4 h-4 text-indigo-400" />
          Investigation Dispatch Controls
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div>
            <label className="block text-xs font-medium text-slate-400 mb-1">Target Invoice Reference</label>
            <input
              type="text"
              value={invoiceNumber}
              onChange={(e) => setInvoiceNumber(e.target.value)}
              placeholder="e.g. INV-2026-9812"
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-1.5 text-sm text-slate-200 focus:outline-none focus:border-indigo-500"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-400 mb-1">Vendor Master Reference</label>
            <input
              type="text"
              value={vendorCode}
              onChange={(e) => setVendorCode(e.target.value)}
              placeholder="e.g. VEND-APEX-01"
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-1.5 text-sm text-slate-200 focus:outline-none focus:border-indigo-500"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-400 mb-1">Strictness Profile</label>
            <select
              value={strictness}
              onChange={(e: any) => setStrictness(e.target.value)}
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-1.5 text-sm text-slate-200 focus:outline-none focus:border-indigo-500"
            >
              <option value="STANDARD">Standard Enterprise (2.0% Tolerance)</option>
              <option value="STRICT">Strict Zero-Variance (0.5% Tolerance)</option>
              <option value="RELAXED">Relaxed Bulk Spend (5.0% Tolerance)</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-400 mb-1">Specialists Focus</label>
            <div className="flex gap-1.5 flex-wrap">
              {[
                { id: 'RECONCILIATION', label: 'Recon' },
                { id: 'PROCUREMENT', label: 'Contracts' },
                { id: 'FRAUD_RISK', label: 'Fraud' },
              ].map((area) => (
                <button
                  key={area.id}
                  onClick={() => toggleFocusArea(area.id)}
                  className={`px-2.5 py-1 rounded text-xs font-medium border transition-colors ${
                    focusAreas.includes(area.id)
                      ? 'bg-indigo-600/30 border-indigo-500 text-indigo-300'
                      : 'bg-slate-950 border-slate-800 text-slate-500 hover:text-slate-400'
                  }`}
                >
                  {area.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* 3. Multi-Agent Ensemble Topology Diagram */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-md">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400 mb-4 flex items-center gap-2">
          <Bot className="w-4 h-4 text-blue-400" />
          Multi-Agent Ensemble Architecture & Active Topology
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          {/* Chief Controller */}
          <div className="p-4 rounded-xl bg-gradient-to-br from-indigo-950/60 to-slate-900 border border-indigo-500/40 relative overflow-hidden">
            <div className="absolute top-2 right-2 px-2 py-0.5 rounded text-[10px] font-bold bg-indigo-500/30 text-indigo-300">
              ORCHESTRATOR
            </div>
            <div className="w-10 h-10 rounded-lg bg-indigo-600/30 border border-indigo-500/50 flex items-center justify-center text-indigo-300 mb-3">
              <Bot className="w-5 h-5" />
            </div>
            <h3 className="font-semibold text-white text-sm">Chief Controller Agent</h3>
            <p className="text-xs text-slate-400 mt-1">
              Decomposes audit directives, manages inter-agent challenges, and synthesizes consensus.
            </p>
            <div className="mt-3 pt-3 border-t border-slate-800/80 flex items-center justify-between text-xs">
              <span className="text-slate-500">Weight</span>
              <span className="font-semibold text-indigo-400">Master Arbiter</span>
            </div>
          </div>

          {/* Reconciliation Specialist */}
          <div className="p-4 rounded-xl bg-slate-950/80 border border-blue-500/30 hover:border-blue-500/50 transition-all">
            <div className="w-10 h-10 rounded-lg bg-blue-600/30 border border-blue-500/50 flex items-center justify-center text-blue-300 mb-3">
              <CheckSquare className="w-5 h-5" />
            </div>
            <h3 className="font-semibold text-white text-sm">AP & Matching Specialist</h3>
            <p className="text-xs text-slate-400 mt-1">
              Line-item arithmetic cross-check, PO price variances, and GRN quantity matching.
            </p>
            <div className="mt-3 pt-3 border-t border-slate-800/80 flex items-center justify-between text-xs">
              <span className="text-slate-500">Risk Score</span>
              <span className="font-semibold text-blue-400">
                {activeSession ? `${(activeSession.reconciliation_risk_score ?? activeSession.risk_breakdown?.reconciliation_risk ?? 0).toFixed(1)}%` : 'Ready'}
              </span>
            </div>
          </div>

          {/* Procurement Specialist */}
          <div className="p-4 rounded-xl bg-slate-950/80 border border-purple-500/30 hover:border-purple-500/50 transition-all">
            <div className="w-10 h-10 rounded-lg bg-purple-600/30 border border-purple-500/50 flex items-center justify-center text-purple-300 mb-3">
              <FileCheck2 className="w-5 h-5" />
            </div>
            <h3 className="font-semibold text-white text-sm">Procurement Specialist</h3>
            <p className="text-xs text-slate-400 mt-1">
              Master agreement validity, contract ceiling enforcement, and 2/10 Net 30 discount capture.
            </p>
            <div className="mt-3 pt-3 border-t border-slate-800/80 flex items-center justify-between text-xs">
              <span className="text-slate-500">Risk Score</span>
              <span className="font-semibold text-purple-400">
                {activeSession ? `${(activeSession.procurement_risk_score ?? activeSession.risk_breakdown?.procurement_risk ?? 0).toFixed(1)}%` : 'Ready'}
              </span>
            </div>
          </div>

          {/* Fraud Risk Specialist */}
          <div className="p-4 rounded-xl bg-slate-950/80 border border-red-500/30 hover:border-red-500/50 transition-all">
            <div className="w-10 h-10 rounded-lg bg-red-600/30 border border-red-500/50 flex items-center justify-center text-red-300 mb-3">
              <Shield className="w-5 h-5" />
            </div>
            <h3 className="font-semibold text-white text-sm">Fraud Risk Specialist</h3>
            <p className="text-xs text-slate-400 mt-1">
              Anti-structuring (invoice splitting), duplicate billing, and altered remittance detection.
            </p>
            <div className="mt-3 pt-3 border-t border-slate-800/80 flex items-center justify-between text-xs">
              <span className="text-slate-500">Risk Score</span>
              <span className="font-semibold text-red-400">
                {activeSession ? `${(activeSession.fraud_risk_score ?? activeSession.risk_breakdown?.fraud_risk ?? 0).toFixed(1)}%` : 'Ready'}
              </span>
            </div>
          </div>
        </div>
      </div>

      {activeSession ? (
        <>
          {/* 4. Executive Decision Banner & Composite Risk Overview */}
          <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-md space-y-4">
            <div className="flex flex-col lg:flex-row justify-between items-start lg:items-center gap-4 border-b border-slate-800 pb-4">
              <div>
                <span className="text-xs text-slate-400 uppercase tracking-wider font-semibold">Executive Verdict</span>
                <div className="flex items-center gap-3 mt-1">
                  <div
                    className={`flex items-center gap-2 px-3 py-1.5 rounded-lg border text-sm font-semibold ${
                      getRecommendationBadge(activeSession.recommendation).color
                    }`}
                  >
                    {getRecommendationBadge(activeSession.recommendation).icon}
                    <span>{getRecommendationBadge(activeSession.recommendation).label}</span>
                  </div>
                  <div className={`px-2.5 py-1 rounded-md border text-xs font-bold ${getRiskBadgeColor(activeSession.risk_level)}`}>
                    RISK LEVEL: {activeSession.risk_level}
                  </div>
                </div>
              </div>

              {/* Action Decision Bar */}
              <div className="flex items-center gap-2 flex-wrap">
                <button
                  onClick={() => setDecisionFeedback('Invoice cleared for straight-through automated ERP disbursement.')}
                  className="px-3 py-1.5 rounded-lg bg-emerald-600/20 hover:bg-emerald-600/30 text-emerald-300 border border-emerald-500/40 text-xs font-medium transition-colors"
                >
                  Approve for Settlement
                </button>
                <button
                  onClick={() => setDecisionFeedback('Case escalated to Human Senior AP Reviewer with specialist findings.')}
                  className="px-3 py-1.5 rounded-lg bg-amber-600/20 hover:bg-amber-600/30 text-amber-300 border border-amber-500/40 text-xs font-medium transition-colors"
                >
                  Escalate to Human Review
                </button>
                <button
                  onClick={() => setDecisionFeedback('Legal notice prepared for contractual non-compliance.')}
                  className="px-3 py-1.5 rounded-lg bg-purple-600/20 hover:bg-purple-600/30 text-purple-300 border border-purple-500/40 text-xs font-medium transition-colors"
                >
                  Legal Escalation
                </button>
                <button
                  onClick={() => setDecisionFeedback('Vendor disbursement frozen. Case referred to Forensic Internal Audit.')}
                  className="px-3 py-1.5 rounded-lg bg-red-600/20 hover:bg-red-600/30 text-red-300 border border-red-500/40 text-xs font-medium transition-colors"
                >
                  Reject & Freeze (Fraud)
                </button>
              </div>
            </div>

            {decisionFeedback && (
              <div className="bg-indigo-950/80 border border-indigo-700/60 text-indigo-200 px-4 py-2.5 rounded-lg text-xs flex items-center justify-between">
                <span>{decisionFeedback}</span>
                <button onClick={() => setDecisionFeedback(null)} className="text-slate-400 hover:text-white text-xs">
                  Dismiss
                </button>
              </div>
            )}

            {/* 4-Axis Risk Breakdown Cards */}
            <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
              <div className="p-4 rounded-xl bg-slate-950 border border-slate-800">
                <div className="text-xs text-slate-400 font-medium">Composite Risk Score</div>
                <div className="text-2xl font-bold text-white mt-1">
                  {activeSession.composite_risk_score.toFixed(1)}%
                </div>
                <div className="w-full bg-slate-800 rounded-full h-1.5 mt-2">
                  <div
                    className={`h-1.5 rounded-full ${
                      activeSession.composite_risk_score >= 70
                        ? 'bg-red-500'
                        : activeSession.composite_risk_score >= 35
                        ? 'bg-amber-500'
                        : 'bg-emerald-500'
                    }`}
                    style={{ width: `${activeSession.composite_risk_score}%` }}
                  />
                </div>
              </div>

              <div className="p-4 rounded-xl bg-slate-950 border border-slate-800">
                <div className="text-xs text-slate-400 font-medium">Reconciliation Risk</div>
                <div className="text-2xl font-bold text-blue-400 mt-1">
                  {(activeSession.reconciliation_risk_score ?? activeSession.risk_breakdown?.reconciliation_risk ?? 0).toFixed(1)}%
                </div>
                <div className="text-[11px] text-slate-500 mt-1">Math & 3-Way Match</div>
              </div>

              <div className="p-4 rounded-xl bg-slate-950 border border-slate-800">
                <div className="text-xs text-slate-400 font-medium">Procurement Risk</div>
                <div className="text-2xl font-bold text-purple-400 mt-1">
                  {(activeSession.procurement_risk_score ?? activeSession.risk_breakdown?.procurement_risk ?? 0).toFixed(1)}%
                </div>
                <div className="text-[11px] text-slate-500 mt-1">Contracts & Terms</div>
              </div>

              <div className="p-4 rounded-xl bg-slate-950 border border-slate-800">
                <div className="text-xs text-slate-400 font-medium">Fraud & Forensic Risk</div>
                <div className="text-2xl font-bold text-red-400 mt-1">
                  {(activeSession.fraud_risk_score ?? activeSession.risk_breakdown?.fraud_risk ?? 0).toFixed(1)}%
                </div>
                <div className="text-[11px] text-slate-500 mt-1">Splitting & Duplicates</div>
              </div>

              <div className="p-4 rounded-xl bg-slate-950 border border-slate-800">
                <div className="text-xs text-slate-400 font-medium">Top Risk Driver</div>
                <div className="text-base font-bold text-indigo-300 mt-1 uppercase truncate">
                  {activeSession.risk_breakdown?.top_risk_driver || 'None'}
                </div>
                <div className="text-[11px] text-slate-500 mt-1">
                  Total Findings: {activeSession.findings_count}
                </div>
              </div>
            </div>

            {/* Executive Summary Narrative */}
            {activeSession.executive_summary && (
              <div className="bg-slate-950/60 border border-slate-800/80 rounded-lg p-4 text-xs text-slate-300 leading-relaxed">
                <span className="font-semibold text-slate-200">Executive Synthesis: </span>
                {activeSession.executive_summary}
              </div>
            )}
          </div>

          {/* 5. Specialist Findings Explorer & Live Debate Stream */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Left 2 Cols: Specialist Findings */}
            <div className="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-md space-y-4">
              <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-3">
                <h2 className="text-base font-bold text-white flex items-center gap-2">
                  <Shield className="w-5 h-5 text-indigo-400" />
                  Specialist Evidence & Findings ({filteredFindings.length})
                </h2>

                {/* Tabs */}
                <div className="flex gap-1 bg-slate-950 p-1 rounded-lg border border-slate-800 text-xs">
                  {(['ALL', 'RECONCILIATION', 'PROCUREMENT', 'FRAUD_RISK'] as const).map((tab) => (
                    <button
                      key={tab}
                      onClick={() => setActiveTab(tab)}
                      className={`px-2.5 py-1 rounded font-medium transition-colors ${
                        activeTab === tab ? 'bg-indigo-600 text-white shadow-sm' : 'text-slate-400 hover:text-white'
                      }`}
                    >
                      {tab === 'ALL'
                        ? 'All'
                        : tab === 'RECONCILIATION'
                        ? 'Recon'
                        : tab === 'PROCUREMENT'
                        ? 'Procurement'
                        : 'Fraud'}
                    </button>
                  ))}
                </div>
              </div>

              {filteredFindings.length === 0 ? (
                <div className="py-12 text-center text-slate-500 text-sm">
                  No findings reported for this category. All validation criteria satisfied.
                </div>
              ) : (
                <div className="space-y-3">
                  {filteredFindings.map((finding) => (
                    <div
                      key={finding.finding_uuid}
                      className="p-4 rounded-xl bg-slate-950 border border-slate-800/90 hover:border-slate-700 transition-colors space-y-2"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${
                              finding.severity === 'CRITICAL'
                                ? 'bg-red-950 text-red-300 border border-red-800'
                                : finding.severity === 'ERROR'
                                ? 'bg-orange-950 text-orange-300 border border-orange-800'
                                : finding.severity === 'WARNING'
                                ? 'bg-amber-950 text-amber-300 border border-amber-800'
                                : 'bg-blue-950 text-blue-300 border border-blue-800'
                            }`}
                          >
                            {finding.severity}
                          </span>
                          <span className="text-xs font-semibold text-slate-300">{finding.persona.replace('_', ' ')}</span>
                          <span className="text-xs text-slate-500">• {finding.finding_type}</span>
                        </div>

                        {finding.financial_impact !== undefined && finding.financial_impact > 0 && (
                          <div className="flex items-center gap-1 text-xs font-semibold text-amber-400 bg-amber-950/40 px-2 py-0.5 rounded border border-amber-800/40">
                            <DollarSign className="w-3 h-3" />
                            {finding.financial_impact.toLocaleString(undefined, { minimumFractionDigits: 2 })} at risk
                          </div>
                        )}
                      </div>

                      <h4 className="font-semibold text-slate-100 text-sm">{finding.title}</h4>
                      <p className="text-xs text-slate-400 leading-relaxed">{finding.description}</p>

                      {/* Evidence Citations */}
                      {finding.evidence_citations && finding.evidence_citations.length > 0 && (
                        <div className="pt-2 border-t border-slate-900 mt-2">
                          <div className="text-[11px] font-medium text-slate-500 mb-1">Citations & Audit Evidence:</div>
                          <div className="space-y-1">
                            {finding.evidence_citations.map((cite, idx) => (
                              <div
                                key={idx}
                                className="text-[11px] bg-slate-900/80 px-2.5 py-1 rounded border border-slate-800 text-slate-400 font-mono"
                              >
                                {cite.snippet || JSON.stringify(cite)}
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Right 1 Col: Live Inter-Agent Debate & Collaboration Transcript */}
            <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-md flex flex-col h-[650px]">
              <div className="border-b border-slate-800 pb-3 mb-3">
                <h2 className="text-base font-bold text-white flex items-center gap-2">
                  <Bot className="w-5 h-5 text-blue-400" />
                  Inter-Agent Debate Stream
                </h2>
                <p className="text-xs text-slate-400 mt-0.5">Real-time delegation, challenge, and consensus logs.</p>
              </div>

              {/* Message Feed */}
              <div className="flex-1 overflow-y-auto space-y-3 pr-1 text-xs">
                {(activeSession.messages || []).map((msg) => (
                  <div
                    key={msg.message_uuid}
                    className={`p-3 rounded-lg border leading-relaxed ${
                      msg.message_type === 'CHALLENGE'
                        ? 'bg-red-950/30 border-red-800/60 text-red-200'
                        : msg.message_type === 'CONSENSUS'
                        ? 'bg-emerald-950/30 border-emerald-800/60 text-emerald-200'
                        : msg.message_type === 'RESPONSE'
                        ? 'bg-slate-950 border-slate-800 text-slate-300'
                        : 'bg-indigo-950/30 border-indigo-800/50 text-indigo-200'
                    }`}
                  >
                    <div className="flex items-center justify-between text-[10px] mb-1 opacity-75">
                      <span className="font-semibold uppercase">
                        {msg.from_persona.replace('_', ' ')} → {msg.to_persona.replace('_', ' ')}
                      </span>
                      <span className="px-1.5 py-0.5 rounded bg-slate-900 text-slate-400 font-mono">{msg.message_type}</span>
                    </div>
                    <div>{msg.content}</div>
                  </div>
                ))}
              </div>

              {/* Collaborative Inquiry Box */}
              <div className="pt-3 border-t border-slate-800 mt-3 space-y-2">
                <div className="flex items-center gap-2">
                  <span className="text-[11px] text-slate-400">Target:</span>
                  <select
                    value={chatTarget}
                    onChange={(e) => setChatTarget(e.target.value)}
                    className="bg-slate-950 border border-slate-800 text-[11px] rounded px-2 py-1 text-slate-300 focus:outline-none"
                  >
                    <option value="CHIEF_CONTROLLER">Chief Controller</option>
                    <option value="RECONCILIATION_SPECIALIST">Reconciliation Specialist</option>
                    <option value="PROCUREMENT_SPECIALIST">Procurement Specialist</option>
                    <option value="FRAUD_RISK_SPECIALIST">Fraud Risk Specialist</option>
                  </select>
                </div>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={chatMessage}
                    onChange={(e) => setChatMessage(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && handleSendChatMessage()}
                    placeholder="Ask ensemble or request cross-examination..."
                    className="flex-1 bg-slate-950 border border-slate-800 rounded-lg px-3 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-indigo-500"
                  />
                  <button
                    onClick={handleSendChatMessage}
                    disabled={chatSending || !chatMessage.trim()}
                    className="px-3 py-1.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-lg text-xs font-medium disabled:opacity-50 transition-colors"
                  >
                    <Send className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            </div>
          </div>
        </>
      ) : (
        <div className="bg-slate-900/60 border border-slate-800/80 rounded-xl p-12 text-center space-y-3">
          <div className="w-12 h-12 rounded-xl bg-indigo-600/20 text-indigo-400 flex items-center justify-center mx-auto border border-indigo-500/30">
            <Sparkles className="w-6 h-6" />
          </div>
          <h3 className="text-lg font-bold text-white">Multi-Agent Ensemble Ready</h3>
          <p className="text-sm text-slate-400 max-w-lg mx-auto">
            Click &quot;Run Investigation&quot; above to dispatch concurrent work packages across Reconciliation, Procurement Legal, and Forensic Fraud Risk specialists.
          </p>
        </div>
      )}
    </div>
  );
};

export default MultiAgentCommandCenterPage;
