import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  FileSearch,
  Plus,
  Search,
  Filter,
  CheckCircle2,
  Clock,
  AlertTriangle,
  RefreshCw,
  ArrowRight,
  ShieldAlert,
  X,
  Building,
} from 'lucide-react';
import { investigationService } from '../../services/investigationService';
import {
  InvestigationSessionSummary,
  RiskLevel,
  ResolutionStatus,
} from '../../types/investigation';
import { Card } from '../../components/common/Card';
import { Button } from '../../components/common/Button';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';
import { EmptyState } from '../../components/common/EmptyState';

export const InvestigationCenterPage: React.FC = () => {
  const navigate = useNavigate();

  const [investigations, setInvestigations] = useState<InvestigationSessionSummary[]>([]);
  const [totalCount, setTotalCount] = useState<number>(0);
  const [page, setPage] = useState<number>(1);
  const [pageSize] = useState<number>(15);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [riskFilter, setRiskFilter] = useState<string>('ALL');

  // Launch modal state
  const [launchModalOpen, setLaunchModalOpen] = useState<boolean>(false);
  const [targetInvoiceId, setTargetInvoiceId] = useState<string>('');
  const [strictness, setStrictness] = useState<'LENIENT' | 'STANDARD' | 'STRICT'>('STANDARD');
  const [priceTolerancePct, setPriceTolerancePct] = useState<number>(2.0);
  const [isLaunching, setIsLaunching] = useState<boolean>(false);

  const fetchInvestigations = async () => {
    setIsLoading(true);
    try {
      const data = await investigationService.listInvestigations({
        page,
        page_size: pageSize,
        risk_level: riskFilter !== 'ALL' ? riskFilter : undefined,
        resolution_status: statusFilter !== 'ALL' ? statusFilter : undefined,
      });
      setInvestigations(data.items);
      setTotalCount(data.total);
    } catch {
      setInvestigations([]);
      setTotalCount(0);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchInvestigations();
  }, [page, statusFilter, riskFilter]);

  const handleLaunchInvestigation = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLaunching(true);
    try {
      const newSession = await investigationService.createInvestigation({
        invoice_id: targetInvoiceId ? Number(targetInvoiceId) : undefined,
        strictness,
        price_tolerance_pct: Number(priceTolerancePct),
      });
      setLaunchModalOpen(false);
      setTargetInvoiceId('');
      navigate(`/investigations/${newSession.session_uuid}`);
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Failed to start multi-agent investigation.');
    } finally {
      setIsLaunching(false);
    }
  };

  // Client-side text filter
  const filteredItems = investigations.filter((item) => {
    if (!searchQuery.trim()) return true;
    const q = searchQuery.toLowerCase();
    return (
      item.session_uuid.toLowerCase().includes(q) ||
      item.recommendation.toLowerCase().includes(q) ||
      (item.executive_summary && item.executive_summary.toLowerCase().includes(q))
    );
  });

  return (
    <div className="space-y-6 pb-12">
      {/* 1. Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <h1 className="text-xl font-bold text-slate-900 tracking-tight">Investigations</h1>
          <p className="text-xs text-slate-500 mt-1">
            Reconcile invoices, purchase orders, and contracts with multi-agent consensus and discrepancy analysis.
          </p>
        </div>

        <div className="flex items-center space-x-2.5 shrink-0">
          <Button
            variant="outline"
            size="sm"
            onClick={fetchInvestigations}
            leftIcon={<RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />}
            disabled={isLoading}
          >
            Refresh
          </Button>
          <Button
            variant="primary"
            size="sm"
            onClick={() => setLaunchModalOpen(true)}
            leftIcon={<Plus className="w-3.5 h-3.5" />}
          >
            New Investigation
          </Button>
        </div>
      </div>

      {/* 2. Filters & Search */}
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-2xs flex flex-col md:flex-row gap-3 items-center justify-between">
        <div className="relative w-full md:w-80">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            placeholder="Search by case ID or summary..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-1 focus:ring-brand-500 focus:bg-white"
          />
        </div>

        <div className="flex items-center flex-wrap gap-2.5 w-full md:w-auto">
          {/* Status filter */}
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            className="text-xs border border-slate-200 rounded-lg px-2.5 py-1.5 bg-slate-50 text-slate-700 focus:bg-white"
          >
            <option value="ALL">All Statuses</option>
            <option value="OPEN">Open Cases</option>
            <option value="IN_REVIEW">In Review</option>
            <option value="RESOLVED">Resolved</option>
          </select>

          {/* Risk Level filter */}
          <select
            value={riskFilter}
            onChange={(e) => {
              setRiskFilter(e.target.value);
              setPage(1);
            }}
            className="text-xs border border-slate-200 rounded-lg px-2.5 py-1.5 bg-slate-50 text-slate-700 focus:bg-white"
          >
            <option value="ALL">All Risk Levels</option>
            <option value="CRITICAL">Critical Risk</option>
            <option value="HIGH">High Risk</option>
            <option value="MEDIUM">Medium Risk</option>
            <option value="LOW">Low Risk</option>
          </select>

          {(searchQuery || statusFilter !== 'ALL' || riskFilter !== 'ALL') && (
            <button
              onClick={() => {
                setSearchQuery('');
                setStatusFilter('ALL');
                setRiskFilter('ALL');
                setPage(1);
              }}
              className="text-xs text-rose-600 hover:underline px-2 py-1 font-medium"
            >
              Reset
            </button>
          )}
        </div>
      </div>

      {/* 3. Investigations Table */}
      {isLoading ? (
        <div className="bg-white rounded-xl border border-slate-200 p-16 text-center flex flex-col items-center justify-center">
          <LoadingSpinner size="md" />
          <p className="text-xs text-slate-500 font-medium mt-3">Loading investigations repository...</p>
        </div>
      ) : filteredItems.length === 0 ? (
        <EmptyState
          icon={<FileSearch className="w-8 h-8 text-slate-300" />}
          title={searchQuery || statusFilter !== 'ALL' || riskFilter !== 'ALL' ? 'No Matching Cases' : 'No Investigations Found'}
          description={
            searchQuery || statusFilter !== 'ALL' || riskFilter !== 'ALL'
              ? 'No cases matched the selected criteria. Reset filters to view all investigations.'
              : 'No discrepancy investigations logged yet. Launch a new investigation to audit invoice reconciliation.'
          }
          action={
            <Button
              variant="primary"
              size="sm"
              leftIcon={<Plus className="w-3.5 h-3.5" />}
              onClick={() => setLaunchModalOpen(true)}
            >
              New Investigation
            </Button>
          }
        />
      ) : (
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-2xs">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50/80 text-[11px] font-bold uppercase tracking-wider text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="py-3 px-4">Investigation ID</th>
                  <th className="py-3 px-4">Recommendation</th>
                  <th className="py-3 px-4">Risk Level</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Last Updated</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 font-normal">
                {filteredItems.map((inv) => (
                  <tr
                    key={inv.session_uuid}
                    onClick={() => navigate(`/investigations/${inv.session_uuid}`)}
                    className="hover:bg-slate-50/70 cursor-pointer transition-colors"
                  >
                    <td className="py-3.5 px-4">
                      <div className="flex flex-col">
                        <span className="font-mono font-bold text-slate-900">{inv.session_uuid}</span>
                        <span className="text-[10px] text-slate-400 font-mono">
                          Tenant: {inv.tenant_id}
                        </span>
                      </div>
                    </td>

                    <td className="py-3.5 px-4">
                      <span className="font-medium text-slate-800">
                        {inv.recommendation.replace(/_/g, ' ')}
                      </span>
                    </td>

                    <td className="py-3.5 px-4">
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider border ${
                          inv.risk_level === 'CRITICAL'
                            ? 'bg-rose-50 text-rose-700 border-rose-200'
                            : inv.risk_level === 'HIGH'
                            ? 'bg-amber-50 text-amber-700 border-amber-200'
                            : inv.risk_level === 'MEDIUM'
                            ? 'bg-slate-100 text-slate-700 border-slate-200'
                            : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                        }`}
                      >
                        <span className="w-1.5 h-1.5 rounded-full bg-current mr-1.5 opacity-80" />
                        {inv.risk_level} ({inv.composite_risk_score.toFixed(1)})
                      </span>
                    </td>

                    <td className="py-3.5 px-4">
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                          inv.resolution_status === 'RESOLVED'
                            ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                            : inv.resolution_status === 'IN_REVIEW'
                            ? 'bg-amber-50 text-amber-700 border border-amber-200'
                            : 'bg-blue-50 text-blue-700 border border-blue-200'
                        }`}
                      >
                        {inv.resolution_status || 'OPEN'}
                      </span>
                    </td>

                    <td className="py-3.5 px-4 font-mono text-slate-400">
                      {new Date(inv.created_at).toLocaleDateString(undefined, {
                        month: 'short',
                        day: 'numeric',
                        year: 'numeric',
                      })}
                    </td>

                    <td className="py-3.5 px-4 text-right">
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          navigate(`/investigations/${inv.session_uuid}`);
                        }}
                        className="px-2.5 py-1 rounded text-xs font-medium text-brand-600 hover:bg-brand-50 transition-colors"
                      >
                        View Dossier
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 4. Launch Investigation Modal */}
      {launchModalOpen && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-2xs z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-xl border border-slate-200 max-w-md w-full p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-sm font-bold text-slate-900">Start Multi-Agent Investigation</h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Orchestrate 6 specialist agents to analyze discrepancies.
                </p>
              </div>
              <button
                onClick={() => setLaunchModalOpen(false)}
                className="p-1 rounded-md text-slate-400 hover:text-slate-600 hover:bg-slate-100"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleLaunchInvestigation} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Target Invoice ID (Optional)
                </label>
                <input
                  type="number"
                  placeholder="Leave empty for synthetic/default invoice"
                  value={targetInvoiceId}
                  onChange={(e) => setTargetInvoiceId(e.target.value)}
                  className="w-full px-3 py-1.5 text-xs border border-slate-200 rounded-lg bg-slate-50 text-slate-800 focus:bg-white focus:outline-none focus:ring-1 focus:ring-brand-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Reconciliation Strictness
                </label>
                <select
                  value={strictness}
                  onChange={(e: any) => setStrictness(e.target.value)}
                  className="w-full px-3 py-1.5 text-xs border border-slate-200 rounded-lg bg-slate-50 text-slate-800 focus:bg-white focus:outline-none focus:ring-1 focus:ring-brand-500"
                >
                  <option value="STANDARD">Standard (2.0% variance tolerance)</option>
                  <option value="STRICT">Strict (Zero tolerance audit)</option>
                  <option value="LENIENT">Lenient (5.0% threshold)</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Price Variance Tolerance (%)
                </label>
                <input
                  type="number"
                  step="0.1"
                  min="0"
                  max="20"
                  value={priceTolerancePct}
                  onChange={(e) => setPriceTolerancePct(Number(e.target.value))}
                  className="w-full px-3 py-1.5 text-xs border border-slate-200 rounded-lg bg-slate-50 text-slate-800 focus:bg-white focus:outline-none focus:ring-1 focus:ring-brand-500"
                />
              </div>

              <div className="pt-2 flex items-center justify-end space-x-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setLaunchModalOpen(false)}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  isLoading={isLaunching}
                >
                  Launch Case
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default InvestigationCenterPage;
