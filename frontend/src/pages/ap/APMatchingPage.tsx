import React, { useState, useEffect } from 'react';
import {
  FileCheck2,
  AlertTriangle,
  CheckCircle,
  XCircle,
  Clock,
  Layers,
  ArrowRight,
  ShieldAlert,
  Building2,
  Plus,
  RefreshCw,
  Search,
  Filter,
  Check,
  X,
  FileSpreadsheet,
} from 'lucide-react';
import { apService } from '../../services/apService';
import { documentService } from '../../services/documentService';
import {
  Vendor,
  PurchaseOrder,
  GoodsReceipt,
  ReconciliationRun,
  ReconciliationFinding,
  APApprovalCase,
  MatchMode,
} from '../../types/ap';
import { DocumentItem } from '../../types/document';

export const APMatchingPage: React.FC = () => {
  const [activeTab, setActiveTab] = useState<'workspace' | 'orders' | 'receipts' | 'approvals' | 'vendors'>('workspace');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Data states
  const [invoices, setInvoices] = useState<DocumentItem[]>([]);
  const [purchaseOrders, setPurchaseOrders] = useState<PurchaseOrder[]>([]);
  const [goodsReceipts, setGoodsReceipts] = useState<GoodsReceipt[]>([]);
  const [approvalCases, setApprovalCases] = useState<APApprovalCase[]>([]);
  const [vendors, setVendors] = useState<Vendor[]>([]);

  // Selected reconciliation inputs
  const [selectedInvoiceId, setSelectedInvoiceId] = useState<number | ''>('');
  const [selectedPoId, setSelectedPoId] = useState<number | ''>('');
  const [selectedGrnId, setSelectedGrnId] = useState<number | ''>('');
  const [matchMode, setMatchMode] = useState<MatchMode>('THREE_WAY');
  const [activeRun, setActiveRun] = useState<ReconciliationRun | null>(null);

  // Tolerance overrides
  const [priceTol, setPriceTol] = useState<number>(25.0);
  const [totalTol, setTotalTol] = useState<number>(1.0);

  // Approval decision modal state
  const [decisionModalCase, setDecisionModalCase] = useState<APApprovalCase | null>(null);
  const [decisionAction, setDecisionAction] = useState<string>('APPROVED');
  const [decisionComment, setDecisionComment] = useState<string>('');
  const [decisionJustification, setDecisionJustification] = useState<string>('PRICE_TOLERANCE_AUTHORIZED');

  useEffect(() => {
    loadInitialData();
  }, []);

  const loadInitialData = async () => {
    try {
      setLoading(true);
      setError(null);

      // Load documents for invoice selection
      const docsRes = await documentService.getDocuments({ page_size: 50, document_type: 'invoice' });
      setInvoices(docsRes.items);

      // Load AP datasets
      const [posRes, grnsRes, casesRes, vndsRes] = await Promise.all([
        apService.getPurchaseOrders(0, 50).catch(() => ({ items: [], total: 0 })),
        apService.getGoodsReceipts(0, 50).catch(() => ({ items: [], total: 0 })),
        apService.getApprovalCases(0, 50).catch(() => ({ items: [], total: 0 })),
        apService.getVendors(0, 50).catch(() => ({ items: [], total: 0 })),
      ]);

      setPurchaseOrders(posRes.items);
      setGoodsReceipts(grnsRes.items);
      setApprovalCases(casesRes.items);
      setVendors(vndsRes.items);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to load accounts payable data.');
    } finally {
      setLoading(false);
    }
  };

  const handleRunReconciliation = async () => {
    if (!selectedInvoiceId) {
      setError('Please select an invoice to reconcile.');
      return;
    }

    try {
      setLoading(true);
      setError(null);
      setSuccessMsg(null);

      const run = await apService.runReconciliation({
        invoice_id: Number(selectedInvoiceId),
        po_id: selectedPoId ? Number(selectedPoId) : undefined,
        grn_id: selectedGrnId ? Number(selectedGrnId) : undefined,
        match_mode: matchMode,
        custom_tolerances: {
          price_tolerance_absolute: priceTol,
          total_amount_tolerance_absolute: totalTol,
        },
      });

      setActiveRun(run);
      setSuccessMsg(`Reconciliation run ${run.run_number} finished with status: ${run.status}`);

      // Refresh approval cases
      const casesRes = await apService.getApprovalCases(0, 50);
      setApprovalCases(casesRes.items);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Reconciliation failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleRecordDecision = async () => {
    if (!decisionModalCase) return;
    try {
      setLoading(true);
      await apService.recordDecision(decisionModalCase.id, {
        action: decisionAction,
        comment: decisionComment || `${decisionAction} by AP clerk`,
        justification_category: decisionJustification,
      });

      setDecisionModalCase(null);
      setDecisionComment('');
      setSuccessMsg('Approval decision recorded successfully.');

      // Refresh approval cases
      const casesRes = await apService.getApprovalCases(0, 50);
      setApprovalCases(casesRes.items);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to record approval decision.');
    } finally {
      setLoading(false);
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'MATCHED':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-800">
            <CheckCircle className="w-3.5 h-3.5" /> 100% MATCHED
          </span>
        );
      case 'MATCHED_WITHIN_TOLERANCE':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-blue-100 text-blue-800">
            <CheckCircle className="w-3.5 h-3.5" /> MATCHED (TOLERANCE STP)
          </span>
        );
      case 'REVIEW_REQUIRED':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-100 text-amber-800">
            <AlertTriangle className="w-3.5 h-3.5" /> REVIEW REQUIRED
          </span>
        );
      case 'BLOCKED':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-100 text-rose-800">
            <ShieldAlert className="w-3.5 h-3.5" /> BLOCKED
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-100 text-slate-800">
            <Clock className="w-3.5 h-3.5" /> {status}
          </span>
        );
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Accounts Payable Three-Way Matching
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Autonomous financial reconciliation between Vendor Invoices, Purchase Orders, and Goods Receipts.
          </p>
        </div>
        <button
          onClick={loadInitialData}
          disabled={loading}
          className="inline-flex items-center gap-2 px-3.5 py-2 text-sm font-medium text-slate-700 bg-white border border-slate-300 rounded-lg shadow-sm hover:bg-slate-50 transition"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {/* Alerts */}
      {error && (
        <div className="p-4 bg-rose-50 border border-rose-200 rounded-lg text-rose-700 text-sm flex items-center justify-between">
          <div className="flex items-center gap-2">
            <XCircle className="w-5 h-5 flex-shrink-0" />
            <span>{error}</span>
          </div>
          <button onClick={() => setError(null)}>
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {successMsg && (
        <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-lg text-emerald-700 text-sm flex items-center justify-between">
          <div className="flex items-center gap-2">
            <CheckCircle className="w-5 h-5 flex-shrink-0" />
            <span>{successMsg}</span>
          </div>
          <button onClick={() => setSuccessMsg(null)}>
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Tabs */}
      <div className="border-b border-slate-200">
        <nav className="-mb-px flex space-x-8">
          <button
            onClick={() => setActiveTab('workspace')}
            className={`py-3 px-1 border-b-2 font-medium text-sm transition ${
              activeTab === 'workspace'
                ? 'border-indigo-600 text-indigo-600'
                : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
            }`}
          >
            Reconciliation Workspace
          </button>
          <button
            onClick={() => setActiveTab('orders')}
            className={`py-3 px-1 border-b-2 font-medium text-sm transition ${
              activeTab === 'orders'
                ? 'border-indigo-600 text-indigo-600'
                : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
            }`}
          >
            Purchase Orders ({purchaseOrders.length})
          </button>
          <button
            onClick={() => setActiveTab('receipts')}
            className={`py-3 px-1 border-b-2 font-medium text-sm transition ${
              activeTab === 'receipts'
                ? 'border-indigo-600 text-indigo-600'
                : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
            }`}
          >
            Goods Receipts ({goodsReceipts.length})
          </button>
          <button
            onClick={() => setActiveTab('approvals')}
            className={`py-3 px-1 border-b-2 font-medium text-sm transition ${
              activeTab === 'approvals'
                ? 'border-indigo-600 text-indigo-600'
                : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
            }`}
          >
            Discrepancy Cases ({approvalCases.length})
          </button>
          <button
            onClick={() => setActiveTab('vendors')}
            className={`py-3 px-1 border-b-2 font-medium text-sm transition ${
              activeTab === 'vendors'
                ? 'border-indigo-600 text-indigo-600'
                : 'border-transparent text-slate-500 hover:text-slate-700 hover:border-slate-300'
            }`}
          >
            Vendors ({vendors.length})
          </button>
        </nav>
      </div>

      {/* Tab: Reconciliation Workspace */}
      {activeTab === 'workspace' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Controls Panel */}
          <div className="lg:col-span-1 bg-white p-6 rounded-xl border border-slate-200 shadow-sm space-y-5">
            <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
              <Layers className="w-5 h-5 text-indigo-600" />
              Configure Reconciliation
            </h2>

            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Select Extracted Invoice
              </label>
              <select
                value={selectedInvoiceId}
                onChange={(e) => setSelectedInvoiceId(e.target.value ? Number(e.target.value) : '')}
                className="w-full text-sm border-slate-300 rounded-lg p-2.5 bg-slate-50 focus:bg-white focus:ring-indigo-500 focus:border-indigo-500 border"
              >
                <option value="">-- Choose Invoice --</option>
                {invoices.map((inv) => (
                  <option key={inv.id} value={inv.id}>
                    Doc #{inv.id} — {inv.original_filename}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Linked Purchase Order
              </label>
              <select
                value={selectedPoId}
                onChange={(e) => setSelectedPoId(e.target.value ? Number(e.target.value) : '')}
                className="w-full text-sm border-slate-300 rounded-lg p-2.5 bg-slate-50 focus:bg-white focus:ring-indigo-500 focus:border-indigo-500 border"
              >
                <option value="">-- Auto-detect from PO reference --</option>
                {purchaseOrders.map((po) => (
                  <option key={po.id} value={po.id}>
                    {po.po_number} — {po.vendor_name} ({po.currency} {po.total_amount})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Goods Receipt (GRN)
              </label>
              <select
                value={selectedGrnId}
                onChange={(e) => setSelectedGrnId(e.target.value ? Number(e.target.value) : '')}
                className="w-full text-sm border-slate-300 rounded-lg p-2.5 bg-slate-50 focus:bg-white focus:ring-indigo-500 focus:border-indigo-500 border"
              >
                <option value="">-- Auto-detect latest receipt --</option>
                {goodsReceipts.map((grn) => (
                  <option key={grn.id} value={grn.id}>
                    {grn.grn_number} ({grn.status})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Match Mode
              </label>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setMatchMode('THREE_WAY')}
                  className={`py-2 px-3 text-xs font-medium rounded-lg border text-center transition ${
                    matchMode === 'THREE_WAY'
                      ? 'bg-indigo-50 border-indigo-600 text-indigo-700 font-bold'
                      : 'border-slate-200 text-slate-600 hover:bg-slate-50'
                  }`}
                >
                  3-Way (PO + GRN)
                </button>
                <button
                  type="button"
                  onClick={() => setMatchMode('TWO_WAY')}
                  className={`py-2 px-3 text-xs font-medium rounded-lg border text-center transition ${
                    matchMode === 'TWO_WAY'
                      ? 'bg-indigo-50 border-indigo-600 text-indigo-700 font-bold'
                      : 'border-slate-200 text-slate-600 hover:bg-slate-50'
                  }`}
                >
                  2-Way (PO Only)
                </button>
              </div>
            </div>

            {/* Tolerances Configuration */}
            <div className="pt-2 border-t border-slate-100">
              <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2">
                Tolerances & STP Rules
              </h3>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs text-slate-600">Price Tol (Abs)</label>
                  <input
                    type="number"
                    value={priceTol}
                    onChange={(e) => setPriceTol(Number(e.target.value))}
                    className="w-full text-xs border rounded p-1.5"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-600">Total Tol (Abs)</label>
                  <input
                    type="number"
                    value={totalTol}
                    onChange={(e) => setTotalTol(Number(e.target.value))}
                    className="w-full text-xs border rounded p-1.5"
                  />
                </div>
              </div>
            </div>

            <button
              onClick={handleRunReconciliation}
              disabled={loading || !selectedInvoiceId}
              className="w-full py-2.5 px-4 bg-indigo-600 hover:bg-indigo-700 disabled:bg-slate-300 text-white font-medium text-sm rounded-lg shadow-sm transition flex items-center justify-center gap-2"
            >
              {loading ? (
                <>
                  <RefreshCw className="w-4 h-4 animate-spin" />
                  Running Engine...
                </>
              ) : (
                <>
                  <FileCheck2 className="w-4 h-4" />
                  Execute AP Reconciliation
                </>
              )}
            </button>
          </div>

          {/* Results Panel */}
          <div className="lg:col-span-2 space-y-6">
            {activeRun ? (
              <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm space-y-6">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-slate-100 pb-4">
                  <div>
                    <div className="flex items-center gap-3">
                      <h2 className="text-lg font-bold text-slate-900">{activeRun.run_number}</h2>
                      {getStatusBadge(activeRun.status)}
                    </div>
                    <p className="text-xs text-slate-500 mt-1">
                      Mode: <span className="font-semibold">{activeRun.match_mode}</span> | Engine: {activeRun.ruleset_version} | Latency: {activeRun.execution_duration_ms?.toFixed(1)}ms
                    </p>
                  </div>
                  <div className="text-right">
                    <span className="text-xs text-slate-500 block">Total Discrepancies</span>
                    <span className="text-base font-bold text-slate-800">
                      {activeRun.findings.length} findings
                    </span>
                  </div>
                </div>

                {/* Summary banner */}
                <div className="p-3.5 bg-slate-50 rounded-lg border border-slate-200 text-xs font-medium text-slate-700">
                  {activeRun.summary}
                </div>

                {/* Explainable Findings */}
                <div>
                  <h3 className="text-sm font-bold text-slate-900 mb-3">
                    Explainable Findings & Mathematical Variances
                  </h3>
                  {activeRun.findings.length === 0 ? (
                    <div className="p-8 text-center bg-emerald-50 rounded-lg border border-emerald-100">
                      <CheckCircle className="w-10 h-10 text-emerald-500 mx-auto mb-2" />
                      <p className="text-sm font-semibold text-emerald-900">Zero Discrepancies Detected</p>
                      <p className="text-xs text-emerald-600 mt-1">
                        Invoice is 100% mathematically balanced and cleared for payment.
                      </p>
                    </div>
                  ) : (
                    <div className="space-y-3">
                      {activeRun.findings.map((f, idx) => (
                        <div
                          key={idx}
                          className="p-4 rounded-lg border border-slate-200 bg-white hover:border-slate-300 transition space-y-2"
                        >
                          <div className="flex items-center justify-between">
                            <div className="flex items-center gap-2">
                              <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-slate-100 text-slate-800">
                                {f.rule_id}
                              </span>
                              <span className="text-sm font-bold text-slate-900">{f.title}</span>
                            </div>
                            <span
                              className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                                f.severity === 'CRITICAL'
                                  ? 'bg-rose-100 text-rose-800'
                                  : f.severity === 'ERROR'
                                  ? 'bg-amber-100 text-amber-800'
                                  : 'bg-blue-100 text-blue-800'
                              }`}
                            >
                              {f.severity}
                            </span>
                          </div>

                          <p className="text-xs text-slate-600 leading-relaxed">{f.description}</p>

                          {/* Variance details */}
                          {(f.expected_value || f.actual_value || f.variance_amount) && (
                            <div className="grid grid-cols-3 gap-2 bg-slate-50 p-2.5 rounded text-xs border border-slate-100 mt-2">
                              <div>
                                <span className="text-slate-400 block text-[10px] uppercase">Expected Value</span>
                                <span className="font-semibold text-slate-800">{f.expected_value || '—'}</span>
                              </div>
                              <div>
                                <span className="text-slate-400 block text-[10px] uppercase">Invoiced Value</span>
                                <span className="font-semibold text-slate-800">{f.actual_value || '—'}</span>
                              </div>
                              <div>
                                <span className="text-slate-400 block text-[10px] uppercase">Variance</span>
                                <span className="font-bold text-rose-600">
                                  {f.variance_amount ? `₹${f.variance_amount}` : '—'}
                                </span>
                              </div>
                            </div>
                          )}

                          {f.recommended_action && (
                            <div className="text-[11px] text-slate-500 italic mt-1">
                              Action: {f.recommended_action}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <div className="bg-white p-12 rounded-xl border border-slate-200 text-center text-slate-400 space-y-3">
                <FileSpreadsheet className="w-12 h-12 mx-auto text-slate-300" />
                <h3 className="text-base font-semibold text-slate-700">No Active Reconciliation Run</h3>
                <p className="text-xs text-slate-500 max-w-sm mx-auto">
                  Select an invoice and target purchase order on the left to execute deterministic 3-way matching.
                </p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Tab: Purchase Orders */}
      {activeTab === 'orders' && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="p-4 border-b border-slate-200 flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-800 uppercase tracking-wider">
              Purchase Orders Catalog
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50 text-slate-700 uppercase font-bold border-b border-slate-200">
                <tr>
                  <th className="p-3">PO Number</th>
                  <th className="p-3">Vendor</th>
                  <th className="p-3">Order Date</th>
                  <th className="p-3">Total Amount</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Lines</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {purchaseOrders.map((po) => (
                  <tr key={po.id} className="hover:bg-slate-50">
                    <td className="p-3 font-bold text-slate-900">{po.po_number}</td>
                    <td className="p-3">{po.vendor_name}</td>
                    <td className="p-3">{po.order_date}</td>
                    <td className="p-3 font-semibold text-slate-900">
                      {po.currency} {po.total_amount}
                    </td>
                    <td className="p-3">
                      <span className="px-2 py-0.5 rounded text-[11px] font-semibold bg-blue-50 text-blue-700">
                        {po.status}
                      </span>
                    </td>
                    <td className="p-3">{po.lines?.length || 0} items</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Tab: Goods Receipts */}
      {activeTab === 'receipts' && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="p-4 border-b border-slate-200 flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-800 uppercase tracking-wider">
              Goods Receipt Notes (Warehouse Verification)
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50 text-slate-700 uppercase font-bold border-b border-slate-200">
                <tr>
                  <th className="p-3">GRN Number</th>
                  <th className="p-3">Associated PO</th>
                  <th className="p-3">Receipt Date</th>
                  <th className="p-3">Inspection Status</th>
                  <th className="p-3">Lines Accepted</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {goodsReceipts.map((grn) => (
                  <tr key={grn.id} className="hover:bg-slate-50">
                    <td className="p-3 font-bold text-slate-900">{grn.grn_number}</td>
                    <td className="p-3">{grn.po_number || `PO ID ${grn.po_id}`}</td>
                    <td className="p-3">{grn.receipt_date}</td>
                    <td className="p-3">
                      <span className="px-2 py-0.5 rounded text-[11px] font-semibold bg-emerald-50 text-emerald-700">
                        {grn.status}
                      </span>
                    </td>
                    <td className="p-3">{grn.lines?.length || 0} line items</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Tab: Approval Cases */}
      {activeTab === 'approvals' && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="p-4 border-b border-slate-200 flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-800 uppercase tracking-wider">
              Discrepancy Investigation & Manager Approval Queue
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50 text-slate-700 uppercase font-bold border-b border-slate-200">
                <tr>
                  <th className="p-3">Case ID</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Approval Tier</th>
                  <th className="p-3">Required Role</th>
                  <th className="p-3">Total Variance</th>
                  <th className="p-3">Priority</th>
                  <th className="p-3">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {approvalCases.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50">
                    <td className="p-3 font-bold text-slate-900">{c.case_number}</td>
                    <td className="p-3">{getStatusBadge(c.status)}</td>
                    <td className="p-3">{c.approval_tier}</td>
                    <td className="p-3 font-semibold">{c.required_approver_role}</td>
                    <td className="p-3 font-bold text-rose-600">₹{c.total_variance_amount}</td>
                    <td className="p-3">
                      <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-100">
                        {c.priority}
                      </span>
                    </td>
                    <td className="p-3">
                      <button
                        onClick={() => setDecisionModalCase(c)}
                        className="px-2.5 py-1 text-xs font-semibold text-indigo-700 bg-indigo-50 border border-indigo-200 rounded hover:bg-indigo-100 transition"
                      >
                        Sign-Off
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Tab: Vendors */}
      {activeTab === 'vendors' && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="p-4 border-b border-slate-200 flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-800 uppercase tracking-wider">
              Vendor Master Records
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50 text-slate-700 uppercase font-bold border-b border-slate-200">
                <tr>
                  <th className="p-3">Vendor Code</th>
                  <th className="p-3">Legal Name</th>
                  <th className="p-3">Tax ID</th>
                  <th className="p-3">Currency</th>
                  <th className="p-3">Payment Terms</th>
                  <th className="p-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {vendors.map((v) => (
                  <tr key={v.id} className="hover:bg-slate-50">
                    <td className="p-3 font-bold text-slate-900">{v.vendor_code}</td>
                    <td className="p-3 font-semibold">{v.name}</td>
                    <td className="p-3">{v.tax_id || '—'}</td>
                    <td className="p-3">{v.currency}</td>
                    <td className="p-3">{v.payment_terms || 'NET30'}</td>
                    <td className="p-3">
                      <span className="px-2 py-0.5 rounded text-[11px] font-semibold bg-emerald-50 text-emerald-700">
                        {v.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Approval Decision Modal */}
      {decisionModalCase && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="bg-white rounded-xl shadow-xl max-w-md w-full p-6 space-y-4">
            <div className="flex items-center justify-between border-b pb-3">
              <h3 className="text-base font-bold text-slate-900">
                AP Approval Decision — {decisionModalCase.case_number}
              </h3>
              <button onClick={() => setDecisionModalCase(null)}>
                <X className="w-5 h-5 text-slate-400 hover:text-slate-600" />
              </button>
            </div>

            <div>
              <span className="text-xs text-slate-500 block">Total Unreconciled Variance:</span>
              <span className="text-lg font-bold text-rose-600">
                ₹{decisionModalCase.total_variance_amount}
              </span>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Decision Action
              </label>
              <select
                value={decisionAction}
                onChange={(e) => setDecisionAction(e.target.value)}
                className="w-full text-sm border rounded-lg p-2"
              >
                <option value="APPROVED">Approve (Override Discrepancy)</option>
                <option value="REJECTED">Reject Invoice Submission</option>
                <option value="ESCALATED">Escalate to CFO</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Justification Category
              </label>
              <select
                value={decisionJustification}
                onChange={(e) => setDecisionJustification(e.target.value)}
                className="w-full text-sm border rounded-lg p-2"
              >
                <option value="PRICE_TOLERANCE_AUTHORIZED">Vendor Price Surcharge Authorized</option>
                <option value="FREIGHT_CHARGE_ACCEPTED">Expedited Freight Authorized</option>
                <option value="PARTIAL_DELIVERY_ACCEPTED">Partial Delivery Approved</option>
                <option value="CREDIT_NOTE_PENDING">Credit Note Pending From Supplier</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 uppercase mb-1">
                Comment & Audit Trail Note
              </label>
              <textarea
                value={decisionComment}
                onChange={(e) => setDecisionComment(e.target.value)}
                rows={3}
                placeholder="Explain justification for managerial sign-off..."
                className="w-full text-sm border rounded-lg p-2"
              />
            </div>

            <div className="flex justify-end gap-2 pt-2 border-t">
              <button
                type="button"
                onClick={() => setDecisionModalCase(null)}
                className="px-3.5 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 rounded-lg"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleRecordDecision}
                disabled={loading}
                className="px-4 py-2 text-xs font-semibold text-white bg-indigo-600 hover:bg-indigo-700 rounded-lg shadow-sm"
              >
                Submit Sign-Off
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
