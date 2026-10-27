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
  Sparkles,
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
import { apService } from '../../services/apService';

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
      // Gracefully handle empty or error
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

  // Filter client-side by search query if text entered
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
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200 pb-4">
        <div>
          <div className="flex items-center space-x-2 text-xs font-semibold uppercase tracking-wider text-brand-600 mb-1">
            <FileSearch className="w-4 h-4" />
            <span>Autonomous Risk Orchestration</span>
          </div>
          <h1 className="text-xl font-bold text-slate-900 tracking-tight">Investigation Center</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Audit, investigate, and resolve complex invoice discrepancies with 6 specialist agents.
          </p>
        </div>

        <div className="flex items-center space-x-2 shrink-0">
          <Button
            variant="outline"
            size="sm"
            onClick={fetchInvestigations}
            leftIcon={<RefreshCw className="w-3.5 h-3.5" />}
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

      {/* Filter and Search Bar */}
      <div className="p-3 bg-white border border-slate-200 rounded-xl shadow-sm flex flex-col sm:flex-row items-center justify-between gap-3">
        <div className="relative w-full sm:w-80">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            placeholder="Search by UUID or summary..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-1 focus:ring-brand-500 focus:bg-white"
          />
        </div>

        <div className="flex items-center space-x-2 w-full sm:w-auto">
          {/* Status Filter */}
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-lg bg-slate-50 text-slate-700 focus:ring-1 focus:ring-brand-500 font-medium"
          >
            <option value="ALL">All Statuses</option>
            <option value="OPEN">Status: OPEN</option>
            <option value="IN_REVIEW">Status: IN_REVIEW</option>
            <option value="RESOLVED">Status: RESOLVED</option>
          </select>

          {/* Risk Filter */}
          <select
            value={riskFilter}
            onChange={(e) => {
              setRiskFilter(e.target.value);
              setPage(1);
            }}
            className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-lg bg-slate-50 text-slate-700 focus:ring-1 focus:ring-brand-500 font-medium"
          >
            <option value="ALL">All Risks</option>
            <option value="CRITICAL">Risk: CRITICAL</option>
            <option value="HIGH">Risk: HIGH</option>
            <option value="MEDIUM">Risk: MEDIUM</option>
            <option value="LOW">Risk: LOW</option>
          </select>
        </div>
      </div>

      {/* Cases Table */}
      <Card className="p-0 overflow-hidden">
        {isLoading ? (
          <div className="py-16 flex flex-col items-center justify-center space-y-2">
            <LoadingSpinner size="md" />
            <span className="text-xs text-slate-500">Loading active investigations...</span>
          </div>
        ) : filteredItems.length === 0 ? (
          <div className="py-12">
            <EmptyState
              title="No Investigations Found"
              description="No investigation cases match your active filters or search criteria."
              icon={<FileSearch className="w-10 h-10 text-slate-400" />}
              action={
                <Button variant="primary" size="sm" onClick={() => setLaunchModalOpen(true)}>
                  Launch First Investigation
                </Button>
              }
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50/80 text-[11px] font-bold uppercase tracking-wider text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="py-3 px-4">Case / Session ID</th>
                  <th className="py-3 px-4">Composite Risk</th>
                  <th className="py-3 px-4">Recommendation</th>
                  <th className="py-3 px-4">4-Axis Breakdown</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Created At</th>
                  <th className="py-3 px-4 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 font-normal">
                {filteredItems.map((item) => (
                  <tr
                    key={item.session_uuid}
                    onClick={() => navigate(`/investigations/${item.session_uuid}`)}
                    className="hover:bg-slate-50/80 cursor-pointer transition-colors"
                  >
                    <td className="py-3.5 px-4">
                      <div className="flex flex-col">
                        <span className="font-mono font-bold text-slate-900">{item.session_uuid}</span>
                        <span className="text-[10px] text-slate-400 font-mono">Tenant: {item.tenant_id}</span>
                      </div>
                    </td>

                    <td className="py-3.5 px-4">
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider border ${
                          item.risk_level === 'CRITICAL'
                            ? 'bg-rose-100 text-rose-800 border-rose-300'
                            : item.risk_level === 'HIGH'
                            ? 'bg-orange-100 text-orange-800 border-orange-300'
                            : item.risk_level === 'MEDIUM'
                            ? 'bg-amber-100 text-amber-800 border-amber-300'
                            : 'bg-emerald-100 text-emerald-800 border-emerald-300'
                        }`}
                      >
                        {item.risk_level} ({item.composite_risk_score.toFixed(1)})
                      </span>
                    </td>

                    <td className="py-3.5 px-4 font-mono font-semibold text-slate-800 text-[11px]">
                      {item.recommendation}
                    </td>

                    <td className="py-3.5 px-4">
                      <div className="flex items-center space-x-2 text-[10px] font-mono text-slate-500">
                        <span title="Reconciliation Risk">R:{item.reconciliation_risk_score.toFixed(0)}</span>
                        <span>•</span>
                        <span title="Procurement Risk">P:{item.procurement_risk_score.toFixed(0)}</span>
                        <span>•</span>
                        <span title="Fraud Risk">F:{item.fraud_risk_score.toFixed(0)}</span>
                        <span>•</span>
                        <span title="Operational Risk">O:{item.operational_risk_score.toFixed(0)}</span>
                      </div>
                    </td>

                    <td className="py-3.5 px-4">
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                          item.resolution_status === 'RESOLVED'
                            ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                            : item.resolution_status === 'IN_REVIEW'
                            ? 'bg-amber-50 text-amber-700 border border-amber-200'
                            : 'bg-blue-50 text-blue-700 border border-blue-200'
                        }`}
                      >
                        {item.resolution_status}
                      </span>
                    </td>

                    <td className="py-3.5 px-4 text-slate-500 font-mono text-[11px]">
                      {new Date(item.created_at).toLocaleDateString()}
                    </td>

                    <td className="py-3.5 px-4 text-right">
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          navigate(`/investigations/${item.session_uuid}`);
                        }}
                        className="p-1 rounded text-slate-400 hover:text-brand-600 hover:bg-slate-100"
                        title="Open Investigation Dossier"
                      >
                        <ArrowRight className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Pagination */}
        {totalCount > pageSize && (
          <div className="p-3 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
            <span>
              Showing {(page - 1) * pageSize + 1} to {Math.min(page * pageSize, totalCount)} of {totalCount} cases
            </span>
            <div className="flex space-x-1">
              <Button
                variant="outline"
                size="sm"
                disabled={page <= 1}
                onClick={() => setPage(page - 1)}
              >
                Previous
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={page * pageSize >= totalCount}
                onClick={() => setPage(page + 1)}
              >
                Next
              </Button>
            </div>
          </div>
        )}
      </Card>

      {/* Launch New Investigation Modal */}
      {launchModalOpen && (
        <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <form
            onSubmit={handleLaunchInvestigation}
            className="bg-white rounded-xl shadow-2xl max-w-md w-full p-6 space-y-4"
          >
            <div className="flex items-center space-x-2 text-brand-700">
              <Sparkles className="w-5 h-5 text-brand-600" />
              <h3 className="text-sm font-bold text-slate-900">Start Multi-Agent Investigation</h3>
            </div>
            <p className="text-xs text-slate-500">
              Dispatches 6 specialist agents to analyze PO variances, warehouse receipts, contracts, and fraud anomalies.
            </p>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Target Invoice ID (Optional)
              </label>
              <input
                type="number"
                min="1"
                placeholder="e.g. 1 (Leave blank to audit latest available invoice)"
                value={targetInvoiceId}
                onChange={(e) => setTargetInvoiceId(e.target.value)}
                className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:ring-1 focus:ring-brand-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Audit Strictness Profile</label>
              <select
                value={strictness}
                onChange={(e) => setStrictness(e.target.value as any)}
                className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:ring-1 focus:ring-brand-500 bg-white"
              >
                <option value="STANDARD">STANDARD (2% price tolerance, dual-threshold splitting checks)</option>
                <option value="STRICT">STRICT (0% price tolerance, zero threshold deviation)</option>
                <option value="LENIENT">LENIENT (5% price tolerance, advisory alerts only)</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Unit Price Tolerance (%)
              </label>
              <input
                type="number"
                step="0.5"
                min="0"
                max="20"
                value={priceTolerancePct}
                onChange={(e) => setPriceTolerancePct(Number(e.target.value))}
                className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:ring-1 focus:ring-brand-500"
              />
            </div>

            <div className="flex justify-end space-x-2 pt-2">
              <Button
                variant="outline"
                size="sm"
                type="button"
                onClick={() => setLaunchModalOpen(false)}
              >
                Cancel
              </Button>
              <Button variant="primary" size="sm" type="submit" isLoading={isLaunching}>
                Dispatch Agents
              </Button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};

export default InvestigationCenterPage;
