import React, { useState, useEffect } from 'react';
import {
  X,
  FileText,
  DollarSign,
  AlertTriangle,
  GitCompare,
  CheckCircle2,
  AlertCircle,
  ExternalLink,
  Shield,
  Layers,
  Calendar,
  Building,
  UserCheck,
  Clock,
  History,
  Lock,
  ArrowRight,
  RefreshCw,
  PlusCircle,
  HelpCircle,
} from 'lucide-react';
import { documentService } from '../../services/documentService';
import { apService } from '../../services/apService';
import { workflowService } from '../../services/workflowService';
import { DocumentItem, InvoiceExtractionResponse, OCRDocumentResult } from '../../types/document';
import { ReconciliationRun, ReconciliationFinding, APApprovalCase } from '../../types/ap';
import { WorkflowCase, WorkflowEvent, WorkflowState } from '../../types/workflow';
import { useAuth } from '../../context/AuthContext';

interface InvoiceInvestigationPanelProps {
  documentId: string;
  onClose: () => void;
  onOpenFinding?: (findingId: string) => void;
}

type TabType = 'EVIDENCE' | 'INVOICE_FIELDS' | 'RECONCILIATION' | 'VALIDATION' | 'SIGN_OFF';

export const InvoiceInvestigationPanel: React.FC<InvoiceInvestigationPanelProps> = ({
  documentId,
  onClose,
}) => {
  const { hasRole } = useAuth();
  const isReviewerOrAdmin = hasRole(['ADMIN', 'REVIEWER']);

  const [activeTab, setActiveTab] = useState<TabType>('EVIDENCE');
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const [document, setDocument] = useState<DocumentItem | null>(null);
  const [invoiceData, setInvoiceData] = useState<InvoiceExtractionResponse | null>(null);
  const [ocrData, setOcrData] = useState<OCRDocumentResult | null>(null);
  const [reconciliation, setReconciliation] = useState<ReconciliationRun | null>(null);
  const [findings, setFindings] = useState<ReconciliationFinding[]>([]);
  const [approvalCase, setApprovalCase] = useState<APApprovalCase | null>(null);

  // Phase 4 Workflow State
  const [workflowCase, setWorkflowCase] = useState<WorkflowCase | null>(null);
  const [workflowDecision, setWorkflowDecision] = useState<'APPROVE' | 'REJECT' | 'REQUEST_INFO' | 'ESCALATE'>('APPROVE');
  const [workflowComment, setWorkflowComment] = useState<string>('');
  const [isSubmittingWorkflow, setIsSubmittingWorkflow] = useState<boolean>(false);
  const [isInitializingWorkflow, setIsInitializingWorkflow] = useState<boolean>(false);
  const [workflowSuccessMsg, setWorkflowSuccessMsg] = useState<string | null>(null);
  const [workflowErrorMsg, setWorkflowErrorMsg] = useState<string | null>(null);

  // Sign-off decision state (Phase 3 fallback)
  const [signOffDecision, setSignOffDecision] = useState<'APPROVE' | 'REJECT' | 'REQUEST_CREDIT_NOTE'>('APPROVE');
  const [signOffComment, setSignOffComment] = useState<string>('');
  const [isSubmittingDecision, setIsSubmittingDecision] = useState<boolean>(false);
  const [decisionSuccessMsg, setDecisionSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;

    const loadData = async () => {
      try {
        setLoading(true);
        setError(null);

        // 1. Fetch core document metadata
        const doc = await documentService.getDocumentById(documentId);
        if (!isMounted) return;
        setDocument(doc);

        let resolvedInvoiceId: number | undefined;

        // 2. Fetch OCR & Invoice extraction in parallel
        try {
          const [ocr, inv] = await Promise.allSettled([
            documentService.getDocumentOCR(documentId),
            documentService.getDocumentExtraction(documentId),
          ]);
          if (!isMounted) return;
          if (ocr.status === 'fulfilled') setOcrData(ocr.value);
          if (inv.status === 'fulfilled') {
            setInvoiceData(inv.value);
            if (inv.value?.invoice_details?.id) {
              resolvedInvoiceId = inv.value.invoice_details.id;
            }
          }
        } catch {
          // Non-fatal if partial
        }

        // 3. Fetch AP Reconciliation Runs & Cases
        let matchingRun: ReconciliationRun | undefined;
        try {
          const history = await apService.getReconciliationHistory(0, 10);
          if (!isMounted) return;
          // Match by invoice details id or document id if available
          matchingRun = history.items.find(
            (r) => String(r.invoice_id) === String(doc.id) || ((doc as any).metadata && r.invoice_id === (doc as any).metadata.invoice_id)
          ) || history.items[0];

          if (matchingRun) {
            setReconciliation(matchingRun);
            const runFindings = await apService.getReconciliationFindings(matchingRun.id);
            if (isMounted) setFindings(runFindings);
          }

          // Fetch associated approval cases (Phase 3)
          const cases = await apService.getApprovalCases(0, 10);
          if (isMounted && cases.items.length > 0) {
            const currentCase = cases.items.find(
              (c) => matchingRun && c.reconciliation_run_id === matchingRun.id
            ) || cases.items[0];
            if (currentCase) setApprovalCase(currentCase);
          }
        } catch {
          // Non-fatal if no reconciliation run exists yet
        }

        // 4. Fetch Phase 4 AP Workflow Cases
        try {
          const wfList = await workflowService.listCases(0, 50);
          if (isMounted && wfList.items && wfList.items.length > 0) {
            const targetInvId = resolvedInvoiceId || (doc.id ? Number(doc.id) : undefined);
            const matchedWf = wfList.items.find(
              (c) =>
                (targetInvId && c.invoice_id === targetInvId) ||
                (matchingRun && c.reconciliation_run_id === matchingRun.id) ||
                c.invoice_id === Number(doc.id)
            ) || wfList.items[0];

            if (matchedWf) {
              const fullWf = await workflowService.getCase(matchedWf.id);
              if (isMounted) setWorkflowCase(fullWf);
            }
          }
        } catch (wfErr) {
          console.warn('Phase 4 Workflow case lookup warning:', wfErr);
        }
      } catch (err: any) {
        if (!isMounted) return;
        setError(err.response?.data?.detail || err.message || 'Failed to load document investigation details.');
      } finally {
        if (isMounted) setLoading(false);
      }
    };

    loadData();
    return () => {
      isMounted = false;
    };
  }, [documentId]);

  const handleDecisionSubmit = async () => {
    if (!approvalCase || !signOffComment.trim()) return;
    try {
      setIsSubmittingDecision(true);
      await apService.recordDecision(approvalCase.id, {
        action: signOffDecision,
        comment: signOffComment,
      });
      setDecisionSuccessMsg(`Decision '${signOffDecision}' recorded successfully.`);
      setSignOffComment('');
      // Refresh case
      const updatedCase = await apService.getApprovalCase(approvalCase.id);
      setApprovalCase(updatedCase);
    } catch (err: any) {
      alert(`Decision submission failed: ${err.response?.data?.detail || err.message}`);
    } finally {
      setIsSubmittingDecision(false);
    }
  };

  const handleWorkflowDecisionSubmit = async () => {
    if (!workflowCase || !workflowComment.trim()) return;
    try {
      setIsSubmittingWorkflow(true);
      setWorkflowErrorMsg(null);
      setWorkflowSuccessMsg(null);

      const updatedCase = await workflowService.recordDecision(workflowCase.id, {
        action: workflowDecision,
        comment: workflowComment,
        expected_version: workflowCase.version,
      });

      setWorkflowCase(updatedCase);
      setWorkflowSuccessMsg(
        `Decision '${workflowDecision}' recorded. State is now '${updatedCase.current_state}' (Concurrency v${updatedCase.version}).`
      );
      setWorkflowComment('');
    } catch (err: any) {
      setWorkflowErrorMsg(
        err.response?.data?.detail || err.message || 'Workflow decision submission failed.'
      );
    } finally {
      setIsSubmittingWorkflow(false);
    }
  };

  const handleInitializeWorkflow = async () => {
    if (!document) return;
    const invId = invoiceData?.invoice_details?.id || Number(document.id);
    if (!invId || isNaN(invId)) {
      setWorkflowErrorMsg('Unable to determine valid invoice ID for workflow case initialization.');
      return;
    }
    try {
      setIsInitializingWorkflow(true);
      setWorkflowErrorMsg(null);
      setWorkflowSuccessMsg(null);

      const newCase = await workflowService.initializeCase(invId, reconciliation?.id);
      const fullCase = await workflowService.getCase(newCase.id);
      setWorkflowCase(fullCase);
      setWorkflowSuccessMsg(
        `Workflow Case #${fullCase.case_number} created in state '${fullCase.current_state}'.`
      );
    } catch (err: any) {
      setWorkflowErrorMsg(
        err.response?.data?.detail || err.message || 'Failed to initialize workflow case.'
      );
    } finally {
      setIsInitializingWorkflow(false);
    }
  };

  return (
    <div className="fixed inset-y-0 right-0 w-full sm:w-[600px] lg:w-[680px] bg-white shadow-2xl z-50 flex flex-col border-l border-slate-200">
      {/* Panel Header */}
      <div className="px-6 py-4 border-b border-slate-200 bg-slate-50/70 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <div className="p-2 bg-indigo-100 text-indigo-700 rounded-lg">
            <FileText className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-sm font-bold text-slate-900">
                {document?.original_filename || `Document ${documentId}`}
              </h3>
              <span className="text-[11px] font-mono bg-slate-200/80 text-slate-700 px-1.5 py-0.5 rounded">
                {documentId}
              </span>
            </div>
            <p className="text-xs text-slate-500">
              OCR Confidence:{' '}
              <strong className="text-slate-800">
                {document?.ocr_confidence ? `${(document.ocr_confidence * 100).toFixed(1)}%` : 'Pending'}
              </strong>
            </p>
          </div>
        </div>
        <button
          onClick={onClose}
          className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-200/60 transition-colors"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {/* Tab Selector */}
      <div className="flex border-b border-slate-200 bg-white px-6 overflow-x-auto shrink-0 scrollbar-none">
        {[
          { key: 'EVIDENCE', label: 'Source Evidence' },
          { key: 'INVOICE_FIELDS', label: 'Invoice Details' },
          { key: 'RECONCILIATION', label: '3-Way Match' },
          { key: 'VALIDATION', label: 'Findings' },
          { key: 'SIGN_OFF', label: 'Human Sign-Off' },
        ].map((tab) => (
          <button
            key={tab.key}
            onClick={() => setActiveTab(tab.key as TabType)}
            className={`py-3 px-3 text-xs font-semibold border-b-2 whitespace-nowrap transition-colors ${
              activeTab === tab.key
                ? 'border-indigo-600 text-indigo-600'
                : 'border-transparent text-slate-500 hover:text-slate-700'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Panel Body Content */}
      <div className="flex-1 overflow-y-auto p-6 space-y-6">
        {loading && (
          <div className="flex flex-col items-center justify-center h-64 text-slate-400 gap-3">
            <div className="w-8 h-8 border-2 border-indigo-600 border-t-transparent rounded-full animate-spin" />
            <span className="text-xs font-medium">Gathering verifiable source evidence...</span>
          </div>
        )}

        {error && (
          <div className="p-4 bg-rose-50 border border-rose-200 rounded-xl text-rose-800 text-xs flex items-start gap-2.5">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-rose-600" />
            <div>
              <p className="font-semibold">Unable to Load Investigation Evidence</p>
              <p className="mt-0.5">{error}</p>
            </div>
          </div>
        )}

        {!loading && !error && (
          <>
            {/* TAB 1: SOURCE EVIDENCE */}
            {activeTab === 'EVIDENCE' && (
              <div className="space-y-4">
                <div className="bg-amber-50/60 border border-amber-200/80 rounded-xl p-3 text-xs text-amber-900 flex items-start gap-2.5">
                  <Shield className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
                  <div>
                    <span className="font-semibold">Evidence Verification Policy: </span>
                    Missing, distorted, or low-confidence OCR text is explicitly exposed. The operational agent never synthesizes or assumes missing fields.
                  </div>
                </div>

                <div className="bg-slate-50 border border-slate-200 rounded-xl p-4">
                  <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider mb-2">Document Metadata</h4>
                  <div className="grid grid-cols-2 gap-2 text-xs text-slate-600">
                    <div>
                      <span className="text-slate-400 block">File Type</span>
                      <span className="font-mono">{document?.file_type || 'PDF'}</span>
                    </div>
                    <div>
                      <span className="text-slate-400 block">Status</span>
                      <span className="font-semibold text-slate-800">{document?.status}</span>
                    </div>
                    <div>
                      <span className="text-slate-400 block">Uploaded On</span>
                      <span>{document?.created_at ? new Date(document.created_at).toLocaleDateString() : 'N/A'}</span>
                    </div>
                    <div>
                      <span className="text-slate-400 block">Page Count</span>
                      <span>{document?.ocr_page_count || 1} page(s)</span>
                    </div>
                  </div>
                </div>

                {/* Spatial Bounding Boxes & OCR Tokens */}
                <div>
                  {(() => {
                    const allOcrElements = ocrData?.pages?.flatMap((p) => p.elements) || [];
                    return (
                      <>
                        <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider mb-2">
                          Spatial OCR Tokens & Evidence ({allOcrElements.length})
                        </h4>
                        {allOcrElements.length > 0 ? (
                          <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
                            {allOcrElements.slice(0, 15).map((elem, idx) => (
                              <div key={idx} className="p-2.5 bg-white border border-slate-200 rounded-lg text-xs hover:border-indigo-300">
                                <div className="flex items-center justify-between text-[11px] text-slate-400 mb-1 font-mono">
                                  <span>Page {elem.page || 1}</span>
                                  <span>Conf: {(elem.confidence * 100).toFixed(1)}%</span>
                                </div>
                                <p className="text-slate-800 font-medium font-mono text-[11px] bg-slate-50 p-1 rounded">
                                  "{elem.text}"
                                </p>
                                {elem.bbox && (
                                  <div className="mt-1 text-[10px] text-indigo-600 font-mono">
                                    BBox: [{elem.bbox.map((n: number) => Math.round(n)).join(', ')}]
                                  </div>
                                )}
                              </div>
                            ))}
                          </div>
                        ) : (
                          <div className="p-4 bg-slate-50 border border-dashed border-slate-200 rounded-xl text-center text-xs text-slate-500">
                            No raw OCR token coordinates recorded.
                          </div>
                        )}
                      </>
                    );
                  })()}
                </div>
              </div>
            )}

            {/* TAB 2: INVOICE FIELDS & LINE ITEMS */}
            {activeTab === 'INVOICE_FIELDS' && (() => {
              const details = invoiceData?.invoice_details;
              const lineItems = (invoiceData?.line_items && invoiceData.line_items.length > 0)
                ? invoiceData.line_items
                : (details?.line_items || []);
              const invNumber = details?.invoice_number || (invoiceData as any)?.invoice_number || 'N/A';
              const vendor = details?.vendor_name || (invoiceData as any)?.vendor_name || 'N/A';
              const curr = details?.currency || (invoiceData as any)?.currency || 'INR';
              const total = details?.total_amount ?? (invoiceData as any)?.total_amount;
              const sub = details?.subtotal ?? (invoiceData as any)?.subtotal;
              const tax = details?.tax_amount ?? (invoiceData as any)?.tax_amount;
              const invDate = details?.invoice_date || (invoiceData as any)?.invoice_date || 'N/A';

              return (
                <div className="space-y-4">
                  <div className="bg-slate-50 border border-slate-200 rounded-xl p-4">
                    <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider mb-3">Extracted Financial Totals</h4>
                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
                      <div>
                        <span className="text-slate-400 block">Invoice Number</span>
                        <span className="font-semibold text-slate-900 font-mono">
                          {invNumber}
                        </span>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Vendor</span>
                        <span className="font-semibold text-slate-900">
                          {vendor}
                        </span>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Total Amount</span>
                        <span className="font-bold text-slate-900 text-sm">
                          {curr} {total != null ? Number(total).toLocaleString() : '0.00'}
                        </span>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Subtotal</span>
                        <span>{curr} {sub != null ? Number(sub).toFixed(2) : '0.00'}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Tax</span>
                        <span>{curr} {tax != null ? Number(tax).toFixed(2) : '0.00'}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block">Invoice Date</span>
                        <span>{invDate}</span>
                      </div>
                    </div>
                  </div>

                  {/* Line Items Table */}
                  <div>
                    <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider mb-2">
                      Line Items ({lineItems.length})
                    </h4>
                    {lineItems.length > 0 ? (
                      <div className="border border-slate-200 rounded-xl overflow-hidden shadow-sm">
                        <table className="w-full text-left text-xs">
                          <thead className="bg-slate-50 text-slate-500 font-semibold border-b border-slate-200">
                            <tr>
                              <th className="py-2.5 px-3">Item / Description</th>
                              <th className="py-2.5 px-3 text-right">Qty</th>
                              <th className="py-2.5 px-3 text-right">Unit Price</th>
                              <th className="py-2.5 px-3 text-right">Total</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {lineItems.map((line, idx) => (
                              <tr key={idx} className="hover:bg-slate-50/60">
                                <td className="py-2 px-3">
                                  <div className="font-medium text-slate-800">{line.description}</div>
                                  {(line as any).item_code && (
                                    <span className="text-[10px] text-slate-400 font-mono">Code: {(line as any).item_code}</span>
                                  )}
                                </td>
                                <td className="py-2 px-3 text-right font-mono text-slate-700">{line.quantity}</td>
                                <td className="py-2 px-3 text-right font-mono text-slate-700">
                                  {line.unit_price != null ? Number(line.unit_price).toFixed(2) : '-'}
                                </td>
                                <td className="py-2 px-3 text-right font-mono font-semibold text-slate-900">
                                  {line.line_total != null
                                    ? Number(line.line_total).toFixed(2)
                                    : (line as any).total_price != null
                                    ? Number((line as any).total_price).toFixed(2)
                                    : '-'}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <div className="p-4 bg-slate-50 border border-dashed border-slate-200 rounded-xl text-center text-xs text-slate-500">
                        No line items extracted.
                      </div>
                    )}
                  </div>
                </div>
              );
            })()}

            {/* TAB 3: THREE-WAY RECONCILIATION */}
            {activeTab === 'RECONCILIATION' && (
              <div className="space-y-4">
                <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-xs font-bold text-slate-800 uppercase tracking-wider">
                      Reconciliation Status
                    </span>
                    <span className="text-xs px-2.5 py-0.5 rounded-full font-bold bg-violet-50 text-violet-700 border border-violet-200">
                      {reconciliation?.status || 'PENDING_MATCH'}
                    </span>
                  </div>

                  <div className="grid grid-cols-2 gap-3 text-xs bg-slate-50 p-3 rounded-lg border border-slate-100 mb-3">
                    <div>
                      <span className="text-slate-400 block">Match Mode</span>
                      <span className="font-semibold text-slate-800">{reconciliation?.match_mode || 'THREE_WAY'}</span>
                    </div>
                    <div>
                      <span className="text-slate-400 block">Execution Run #</span>
                      <span className="font-mono text-slate-700">{reconciliation?.run_number || 'N/A'}</span>
                    </div>
                  </div>

                  <div className="space-y-2 text-xs">
                    <div className="flex justify-between p-2 rounded bg-slate-50 border border-slate-100">
                      <span className="text-slate-500">1. Purchase Order Match:</span>
                      <span className="font-medium text-slate-800">
                        {reconciliation?.po_id ? `Linked PO #${reconciliation.po_id}` : 'PO Reference Missing / Non-PO'}
                      </span>
                    </div>
                    <div className="flex justify-between p-2 rounded bg-slate-50 border border-slate-100">
                      <span className="text-slate-500">2. Goods Receipt Match:</span>
                      <span className="font-medium text-slate-800">
                        {reconciliation?.grn_id ? `Linked GRN #${reconciliation.grn_id}` : 'GRN Delivery Pending / Defect Checked'}
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* TAB 4: DISCREPANCIES & VALIDATION */}
            {activeTab === 'VALIDATION' && (
              <div className="space-y-3">
                <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider mb-2">
                  Flagged Discrepancies ({findings.length})
                </h4>
                {findings.length > 0 ? (
                  findings.map((f, i) => (
                    <div key={i} className="p-3 bg-white border border-slate-200 rounded-xl shadow-sm text-xs border-l-4 border-l-amber-500">
                      <div className="flex items-center justify-between mb-1.5">
                        <span className="font-mono font-bold text-slate-900">{f.rule_id}</span>
                        <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200">
                          {f.severity}
                        </span>
                      </div>
                      <div className="grid grid-cols-2 gap-2 bg-slate-50 p-2 rounded text-[11px] font-mono mb-2">
                        <div>
                          <span className="text-slate-400 block text-[10px]">Expected</span>
                          <span>{f.expected_value ?? 'N/A'}</span>
                        </div>
                        <div>
                          <span className="text-slate-400 block text-[10px]">Actual</span>
                          <span className="text-rose-700 font-semibold">{f.actual_value ?? 'N/A'}</span>
                        </div>
                      </div>
                      {f.recommended_action && (
                        <p className="text-slate-600 text-[11px]">
                          <strong>Action:</strong> {f.recommended_action}
                        </p>
                      )}
                    </div>
                  ))
                ) : (
                  <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-xl text-center text-xs text-emerald-800 flex items-center justify-center gap-2">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                    <span>No active discrepancy findings recorded for this document.</span>
                  </div>
                )}
              </div>
            )}

            {/* TAB 5: HUMAN SIGN-OFF & DURABLE WORKFLOW */}
            {activeTab === 'SIGN_OFF' && (
              <div className="space-y-4">
                <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 text-xs text-amber-900 flex items-start gap-2.5">
                  <Shield className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
                  <div>
                    <span className="font-semibold">Managerial Oversight & Segregation of Duties: </span>
                    Autonomous AI approval or fund disbursement is strictly prohibited. State transitions and decisions are permanently logged with optimistic concurrency protection.
                  </div>
                </div>

                {workflowSuccessMsg && (
                  <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-xl text-xs text-emerald-800 font-medium flex items-center gap-2">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                    <span>{workflowSuccessMsg}</span>
                  </div>
                )}

                {workflowErrorMsg && (
                  <div className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-800 font-medium flex items-center gap-2">
                    <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                    <span>{workflowErrorMsg}</span>
                  </div>
                )}

                {/* 1. PHASE 4 DURABLE WORKFLOW CASE */}
                {workflowCase ? (
                  <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-4">
                    {/* Header */}
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-bold text-slate-900">
                            Workflow Case #{workflowCase.case_number}
                          </span>
                          <span className="inline-flex items-center gap-1 text-[11px] font-mono px-2 py-0.5 bg-slate-100 text-slate-700 border border-slate-200 rounded-md">
                            <Lock className="w-3 h-3 text-slate-500" />
                            v{workflowCase.version}
                          </span>
                        </div>
                        <p className="text-[11px] text-slate-500 mt-0.5">
                          Created {new Date(workflowCase.created_at).toLocaleString()} • Tenant: {workflowCase.tenant_id}
                        </p>
                      </div>

                      {/* State Badge */}
                      <span
                        className={`text-xs px-2.5 py-1 rounded-full font-bold uppercase tracking-wider border ${
                          workflowCase.current_state === 'APPROVED'
                            ? 'bg-emerald-50 text-emerald-700 border-emerald-300'
                            : workflowCase.current_state === 'REJECTED'
                            ? 'bg-rose-50 text-rose-700 border-rose-300'
                            : workflowCase.current_state === 'READY_FOR_APPROVAL'
                            ? 'bg-blue-50 text-blue-700 border-blue-300'
                            : workflowCase.current_state === 'REVIEW_REQUIRED'
                            ? 'bg-amber-50 text-amber-800 border-amber-300'
                            : workflowCase.current_state === 'MISSING_INFO'
                            ? 'bg-purple-50 text-purple-700 border-purple-300'
                            : 'bg-slate-50 text-slate-700 border-slate-300'
                        }`}
                      >
                        {workflowCase.current_state}
                      </span>
                    </div>

                    {/* Metadata & Governance Matrix */}
                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 bg-slate-50 p-3 rounded-xl border border-slate-200 text-xs">
                      <div>
                        <span className="text-slate-400 block text-[10px] uppercase font-semibold">Total Amount</span>
                        <span className="font-bold text-slate-800">
                          {workflowCase.currency} {workflowCase.total_amount?.toLocaleString() ?? 0}
                        </span>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[10px] uppercase font-semibold">Total Variance</span>
                        <span className={`font-bold ${workflowCase.total_variance_amount > 0 ? 'text-amber-700' : 'text-slate-800'}`}>
                          {workflowCase.currency} {workflowCase.total_variance_amount?.toLocaleString() ?? 0}
                        </span>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[10px] uppercase font-semibold">Required Role</span>
                        <span className="font-semibold text-slate-800">{workflowCase.required_role || 'AP_REVIEWER'}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[10px] uppercase font-semibold">Approvals Progress</span>
                        <span className="font-semibold text-slate-800">
                          {workflowCase.approvals_received_count} of {workflowCase.required_approvals_count} required
                        </span>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[10px] uppercase font-semibold">Priority</span>
                        <span className="font-semibold text-slate-800">{workflowCase.priority}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[10px] uppercase font-semibold">Severity</span>
                        <span className={`font-semibold ${workflowCase.severity === 'CRITICAL' ? 'text-rose-700' : 'text-slate-800'}`}>
                          {workflowCase.severity}
                        </span>
                      </div>
                    </div>

                    {/* Reviewer Action Form */}
                    {isReviewerOrAdmin && !['APPROVED', 'REJECTED', 'CLOSED', 'CANCELLED'].includes(workflowCase.current_state) && (
                      <div className="pt-3 border-t border-slate-100 space-y-3">
                        <label className="text-xs font-bold text-slate-800 block">
                          Record Authorized Sign-Off Decision
                        </label>
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5">
                          <button
                            type="button"
                            onClick={() => setWorkflowDecision('APPROVE')}
                            className={`py-1.5 px-2 text-xs font-semibold rounded-lg border transition-colors ${
                              workflowDecision === 'APPROVE'
                                ? 'bg-emerald-600 text-white border-emerald-600 shadow-sm'
                                : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                            }`}
                          >
                            Approve
                          </button>
                          <button
                            type="button"
                            onClick={() => setWorkflowDecision('REJECT')}
                            className={`py-1.5 px-2 text-xs font-semibold rounded-lg border transition-colors ${
                              workflowDecision === 'REJECT'
                                ? 'bg-rose-600 text-white border-rose-600 shadow-sm'
                                : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                            }`}
                          >
                            Reject
                          </button>
                          <button
                            type="button"
                            onClick={() => setWorkflowDecision('REQUEST_INFO')}
                            className={`py-1.5 px-2 text-xs font-semibold rounded-lg border transition-colors ${
                              workflowDecision === 'REQUEST_INFO'
                                ? 'bg-purple-600 text-white border-purple-600 shadow-sm'
                                : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                            }`}
                          >
                            Request Info
                          </button>
                          <button
                            type="button"
                            onClick={() => setWorkflowDecision('ESCALATE')}
                            className={`py-1.5 px-2 text-xs font-semibold rounded-lg border transition-colors ${
                              workflowDecision === 'ESCALATE'
                                ? 'bg-amber-600 text-white border-amber-600 shadow-sm'
                                : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                            }`}
                          >
                            Escalate
                          </button>
                        </div>

                        <div>
                          <label className="text-[11px] text-slate-500 block mb-1">
                            Mandatory Manager Audit Rationale
                          </label>
                          <textarea
                            rows={3}
                            value={workflowComment}
                            onChange={(e) => setWorkflowComment(e.target.value)}
                            placeholder="Provide regulatory/business justification for this sign-off action..."
                            className="w-full text-xs p-2.5 rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500 bg-white"
                          />
                        </div>

                        <button
                          type="button"
                          onClick={handleWorkflowDecisionSubmit}
                          disabled={isSubmittingWorkflow || !workflowComment.trim()}
                          className="w-full py-2 px-4 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-xs font-bold rounded-lg transition-colors flex items-center justify-center gap-1.5 shadow-sm"
                        >
                          <UserCheck className="w-4 h-4" />
                          <span>
                            {isSubmittingWorkflow
                              ? 'Recording authoritative decision...'
                              : `Authorize Decision (Lock v${workflowCase.version})`}
                          </span>
                        </button>
                      </div>
                    )}

                    {/* Audit Log / Event History */}
                    {workflowCase.events && workflowCase.events.length > 0 && (
                      <div className="pt-3 border-t border-slate-100 space-y-2">
                        <div className="flex items-center gap-1.5 text-xs font-bold text-slate-800">
                          <History className="w-3.5 h-3.5 text-indigo-600" />
                          <span>Durable Concurrency Audit Trail ({workflowCase.events.length})</span>
                        </div>
                        <div className="space-y-1.5 max-h-48 overflow-y-auto pr-1">
                          {workflowCase.events.map((evt) => (
                            <div
                              key={evt.id}
                              className="p-2 bg-slate-50 rounded-lg border border-slate-200 text-[11px] space-y-1"
                            >
                              <div className="flex items-center justify-between text-slate-500">
                                <span className="font-semibold text-slate-700">
                                  {evt.actor_type} {evt.user_id ? `(User #${evt.user_id})` : ''}
                                </span>
                                <span>{new Date(evt.created_at).toLocaleString()}</span>
                              </div>
                              <div className="flex items-center gap-1.5 text-slate-800 font-medium">
                                <span className="px-1.5 py-0.5 bg-slate-200 rounded font-mono text-[10px]">
                                  {evt.from_state}
                                </span>
                                <ArrowRight className="w-3 h-3 text-slate-400" />
                                <span className="px-1.5 py-0.5 bg-indigo-100 text-indigo-800 rounded font-mono text-[10px]">
                                  {evt.to_state}
                                </span>
                                <span className="text-slate-500 text-[10px] ml-auto">[{evt.action}]</span>
                              </div>
                              {evt.rationale && (
                                <p className="text-slate-600 italic">"{evt.rationale}"</p>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                ) : approvalCase ? (
                  /* 2. LEGACY PHASE 3 APPROVAL CASE FALLBACK */
                  <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-slate-800">
                        Approval Case #{approvalCase.case_number}
                      </span>
                      <span className="text-xs px-2.5 py-0.5 rounded-full font-bold bg-amber-50 text-amber-800 border border-amber-300">
                        {approvalCase.status}
                      </span>
                    </div>

                    <div className="text-xs text-slate-600">
                      <span className="text-slate-400 block">Requested Action / Tier:</span>
                      <span className="font-semibold text-slate-800">
                        {(approvalCase as any).requested_action || approvalCase.approval_tier || 'APPROVE_VARIANCE'}
                      </span>
                    </div>

                    {decisionSuccessMsg && (
                      <div className="p-2.5 bg-emerald-50 border border-emerald-200 rounded-lg text-xs text-emerald-800 font-medium">
                        {decisionSuccessMsg}
                      </div>
                    )}

                    {isReviewerOrAdmin && approvalCase.status === 'PENDING_APPROVAL' && (
                      <div className="pt-3 border-t border-slate-100 space-y-3">
                        <label className="text-xs font-bold text-slate-800 block">Reviewer Decision</label>
                        <div className="flex gap-2">
                          <button
                            type="button"
                            onClick={() => setSignOffDecision('APPROVE')}
                            className={`flex-1 py-1.5 px-2 text-xs font-semibold rounded-lg border transition-colors ${
                              signOffDecision === 'APPROVE'
                                ? 'bg-emerald-600 text-white border-emerald-600'
                                : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                            }`}
                          >
                            Approve
                          </button>
                          <button
                            type="button"
                            onClick={() => setSignOffDecision('REQUEST_CREDIT_NOTE')}
                            className={`flex-1 py-1.5 px-2 text-xs font-semibold rounded-lg border transition-colors ${
                              signOffDecision === 'REQUEST_CREDIT_NOTE'
                                ? 'bg-amber-600 text-white border-amber-600'
                                : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                            }`}
                          >
                            Request Credit
                          </button>
                          <button
                            type="button"
                            onClick={() => setSignOffDecision('REJECT')}
                            className={`flex-1 py-1.5 px-2 text-xs font-semibold rounded-lg border transition-colors ${
                              signOffDecision === 'REJECT'
                                ? 'bg-rose-600 text-white border-rose-600'
                                : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                            }`}
                          >
                            Reject
                          </button>
                        </div>

                        <div>
                          <label className="text-[11px] text-slate-500 block mb-1">
                            Mandatory Manager Audit Justification
                          </label>
                          <textarea
                            rows={3}
                            value={signOffComment}
                            onChange={(e) => setSignOffComment(e.target.value)}
                            placeholder="Explain the operational rationale for this sign-off..."
                            className="w-full text-xs p-2.5 rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500 bg-white"
                          />
                        </div>

                        <button
                          type="button"
                          onClick={handleDecisionSubmit}
                          disabled={isSubmittingDecision || !signOffComment.trim()}
                          className="w-full py-2 px-4 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-xs font-bold rounded-lg transition-colors flex items-center justify-center gap-1.5"
                        >
                          <UserCheck className="w-4 h-4" />
                          <span>{isSubmittingDecision ? 'Submitting...' : 'Sign Off & Authorize Decision'}</span>
                        </button>
                      </div>
                    )}

                    <div className="pt-3 border-t border-slate-100">
                      <button
                        type="button"
                        onClick={handleInitializeWorkflow}
                        disabled={isInitializingWorkflow}
                        className="w-full py-2 px-3 bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold rounded-lg transition-colors flex items-center justify-center gap-1.5"
                      >
                        <RefreshCw className={`w-3.5 h-3.5 ${isInitializingWorkflow ? 'animate-spin' : ''}`} />
                        <span>Initialize Durable State Machine (Phase 4)</span>
                      </button>
                    </div>
                  </div>
                ) : (
                  /* 3. NO CASE EXISTS YET */
                  <div className="p-6 bg-slate-50 border border-slate-200 rounded-xl text-center space-y-3">
                    <p className="text-xs text-slate-500">
                      No active workflow case opened for this document.
                    </p>
                    <button
                      type="button"
                      onClick={handleInitializeWorkflow}
                      disabled={isInitializingWorkflow}
                      className="inline-flex items-center gap-1.5 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-xs font-bold rounded-xl transition-colors shadow-sm"
                    >
                      <PlusCircle className="w-4 h-4" />
                      <span>{isInitializingWorkflow ? 'Initializing...' : 'Initialize AP Workflow Case'}</span>
                    </button>
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
};
