import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Bot,
  Receipt,
  Users2,
  FileCheck2,
  ShieldAlert,
  TrendingUp,
  Scale,
  ArrowRight,
  RefreshCw,
  SlidersHorizontal,
  ChevronDown,
  ChevronUp,
  CheckCircle2,
  Clock,
  Send,
  HelpCircle,
  Sparkles,
} from 'lucide-react';
import { investigationService } from '../../services/investigationService';
import { AgentStatus } from '../../types/investigation';
import { Button } from '../../components/common/Button';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';

interface SpecialistAgentDefinition {
  persona: string;
  name: string;
  plainPurpose: string;
  dataAnalyzed: string[];
  workflowLabel: string;
  workflowLink: string;
  icon: React.ComponentType<{ className?: string }>;
}

const SPECIALIST_CATALOG: SpecialistAgentDefinition[] = [
  {
    persona: 'FINANCE_MATCHING',
    name: 'Finance Matching Agent',
    plainPurpose:
      'Cross-checks invoice line items against purchase orders and warehouse receipts to detect quantity, pricing, and total variances using deterministic arithmetic rules.',
    dataAnalyzed: ['Invoices', 'Purchase Orders (POs)', 'Goods Receipt Notes (GRNs)', 'Line-item unit prices', 'Tolerances'],
    workflowLabel: '3-Way AP Reconciliation',
    workflowLink: '/accounts-payable',
    icon: Receipt,
  },
  {
    persona: 'SUPPLIER_INTELLIGENCE',
    name: 'Supplier Intelligence Agent',
    plainPurpose:
      'Audits vendor reliability, historical delivery consistency, pricing drift, and master record data sufficiency.',
    dataAnalyzed: ['Vendor master records', 'Historical invoice trends', 'Delivery timeliness', 'Bank detail changes'],
    workflowLabel: 'Supplier Directory',
    workflowLink: '/suppliers',
    icon: Users2,
  },
  {
    persona: 'CONTRACT_COMPLIANCE',
    name: 'Contract Compliance Agent',
    plainPurpose:
      'Compares billed rates, payment milestones, discount terms, and service schedules against signed commercial contracts.',
    dataAnalyzed: ['Master Service Agreements (MSAs)', 'Statements of Work (SOWs)', 'Rate cards', 'Early payment discounts'],
    workflowLabel: 'Contract Intelligence',
    workflowLink: '/contracts',
    icon: FileCheck2,
  },
  {
    persona: 'FRAUD_DETECTION',
    name: 'Fraud & Anomaly Agent',
    plainPurpose:
      'Identifies identical or near-duplicate invoices, split-invoicing patterns below approval thresholds, and suspicious billing velocity.',
    dataAnalyzed: ['Document hashes', 'Remittance bank accounts', 'Fuzzy invoice numbers', 'Submission timestamps'],
    workflowLabel: 'Forensic Investigations',
    workflowLink: '/investigations',
    icon: ShieldAlert,
  },
  {
    persona: 'FORECASTING_BI',
    name: 'Forecasting & BI Agent',
    plainPurpose:
      'Calculates cash outflow schedules across aging buckets (0-30, 31-60, 61-90, 90+ days) and projects working capital requirements.',
    dataAnalyzed: ['Due dates', 'Payment terms', 'Open payables balance', 'Historical monthly run-rates'],
    workflowLabel: 'Financial Analytics',
    workflowLink: '/analytics',
    icon: TrendingUp,
  },
  {
    persona: 'RESOLUTION_SPECIALIST',
    name: 'Workflow Resolution Agent',
    plainPurpose:
      'Synthesizes multi-agent evidence into clear controller recommendations and drafts clarification notices for vendor inquiry.',
    dataAnalyzed: ['Multi-agent consensus', 'Composite risk score', 'Policy rules', 'Audit history'],
    workflowLabel: 'Investigation Center',
    workflowLink: '/investigations',
    icon: Scale,
  },
];

export const MultiAgentCommandCenterPage: React.FC = () => {
  const navigate = useNavigate();

  const [agentStatuses, setAgentStatuses] = useState<AgentStatus[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [showTechnicalDetails, setShowTechnicalDetails] = useState(false);

  // Quick Dispatch Test Form
  const [dispatchInvoiceId, setDispatchInvoiceId] = useState('');
  const [isDispatching, setIsDispatching] = useState(false);

  const fetchStatus = async () => {
    setIsLoading(true);
    try {
      const data = await investigationService.getAgentsStatus();
      setAgentStatuses(data);
    } catch {
      setAgentStatuses([]);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchStatus();
  }, []);

  const handleQuickDispatch = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsDispatching(true);
    try {
      const newSession = await investigationService.createInvestigation({
        invoice_id: dispatchInvoiceId ? Number(dispatchInvoiceId) : undefined,
        strictness: 'STANDARD',
        price_tolerance_pct: 2.0,
      });
      navigate(`/investigations/${newSession.session_uuid}`);
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Dispatch failed.');
    } finally {
      setIsDispatching(false);
    }
  };

  return (
    <div className="space-y-6 pb-12">
      {/* 1. Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <h1 className="text-xl font-bold text-slate-900 tracking-tight">AI Agents</h1>
          <p className="text-xs text-slate-500 mt-1">
            Autonomous specialist agents collaborating on finance matching, compliance, fraud detection, and workflow resolution.
          </p>
        </div>

        <div className="flex items-center space-x-2.5 shrink-0">
          <Button
            variant="outline"
            size="sm"
            onClick={fetchStatus}
            leftIcon={<RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />}
            disabled={isLoading}
          >
            Refresh Status
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => setShowTechnicalDetails(!showTechnicalDetails)}
            leftIcon={<SlidersHorizontal className="w-3.5 h-3.5" />}
          >
            {showTechnicalDetails ? 'Hide Technical Info' : 'Technical Details'}
          </Button>
          <Button
            variant="primary"
            size="sm"
            onClick={() => navigate('/investigations')}
            leftIcon={<Sparkles className="w-3.5 h-3.5" />}
          >
            Launch Investigation
          </Button>
        </div>
      </div>

      {/* 2. Compact List of 6 Specialist Agents */}
      <div className="space-y-3">
        {SPECIALIST_CATALOG.map((agent) => {
          const liveStatus = agentStatuses.find(
            (s) => s.persona === agent.persona || s.agent_name.toLowerCase().includes(agent.name.toLowerCase())
          );
          const Icon = agent.icon;
          const statusText = liveStatus ? liveStatus.status : 'ACTIVE';

          return (
            <div
              key={agent.persona}
              className="p-5 bg-white rounded-xl border border-slate-200 shadow-2xs hover:border-slate-300 transition-colors space-y-3"
            >
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
                <div className="flex items-center space-x-3">
                  <span className="p-2 rounded-lg bg-slate-50 border border-slate-200 text-slate-700 shrink-0">
                    <Icon className="w-4 h-4" />
                  </span>
                  <div>
                    <h3 className="text-xs font-bold text-slate-900">{agent.name}</h3>
                    <span className="text-[10px] text-slate-400 font-mono">{agent.persona}</span>
                  </div>
                </div>

                <div className="flex items-center space-x-3 shrink-0">
                  <span className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider bg-emerald-50 text-emerald-700 border border-emerald-200">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 mr-1.5" />
                    {statusText}
                  </span>

                  <button
                    onClick={() => navigate(agent.workflowLink)}
                    className="inline-flex items-center text-xs font-medium text-brand-600 hover:text-brand-700"
                  >
                    <span>{agent.workflowLabel}</span>
                    <ArrowRight className="w-3 h-3 ml-1" />
                  </button>
                </div>
              </div>

              {/* Purpose */}
              <p className="text-xs text-slate-600 leading-relaxed font-normal">
                {agent.plainPurpose}
              </p>

              {/* Analyzed Information Tags */}
              <div className="flex flex-wrap items-center gap-1.5 pt-1">
                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 mr-1">
                  Analyzes:
                </span>
                {agent.dataAnalyzed.map((item, idx) => (
                  <span
                    key={idx}
                    className="text-[10px] font-medium px-2 py-0.5 rounded bg-slate-50 text-slate-600 border border-slate-200"
                  >
                    {item}
                  </span>
                ))}
              </div>

              {/* Technical Information (Visible only when requested) */}
              {showTechnicalDetails && liveStatus && (
                <div className="mt-3 pt-3 border-t border-slate-100 text-[11px] text-slate-500 grid grid-cols-2 sm:grid-cols-4 gap-2 font-mono">
                  <div>
                    <span className="text-[9px] uppercase font-bold text-slate-400 block">Timeout</span>
                    <span>{liveStatus.timeout_seconds}s</span>
                  </div>
                  <div>
                    <span className="text-[9px] uppercase font-bold text-slate-400 block">Governance</span>
                    <span>{liveStatus.governance || 'GUARDRAILED'}</span>
                  </div>
                  <div>
                    <span className="text-[9px] uppercase font-bold text-slate-400 block">Execution Mode</span>
                    <span>Deterministic</span>
                  </div>
                  <div>
                    <span className="text-[9px] uppercase font-bold text-slate-400 block">Version</span>
                    <span>2.0.0</span>
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* 3. Quick Test Dispatch Drawer (when technical details are active) */}
      {showTechnicalDetails && (
        <div className="p-5 bg-white rounded-xl border border-slate-200 shadow-2xs space-y-3">
          <div className="flex items-center space-x-2">
            <Bot className="w-4 h-4 text-brand-600" />
            <h3 className="text-xs font-bold text-slate-900">Direct Agent Dispatch Test</h3>
          </div>
          <p className="text-xs text-slate-500">
            Dispatch the full multi-agent ensemble on an existing document record to generate an investigation dossier.
          </p>

          <form onSubmit={handleQuickDispatch} className="flex items-center gap-3 max-w-md pt-1">
            <input
              type="number"
              placeholder="Invoice ID (optional)"
              value={dispatchInvoiceId}
              onChange={(e) => setDispatchInvoiceId(e.target.value)}
              className="flex-1 px-3 py-1.5 text-xs border border-slate-200 rounded-lg bg-slate-50 text-slate-800 focus:bg-white"
            />
            <Button
              type="submit"
              variant="primary"
              size="sm"
              isLoading={isDispatching}
            >
              Run Agents
            </Button>
          </form>
        </div>
      )}
    </div>
  );
};

export default MultiAgentCommandCenterPage;
