import React, { useState, useEffect, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  CheckCircle,
  XCircle,
  AlertTriangle,
  Clock,
  UserCheck,
  FileText,
  ShieldAlert,
  Edit3,
  MessageSquare,
  History,
  Check,
  X,
  ExternalLink,
  ChevronRight,
  Database,
  Search,
  Scale,
  Building,
  Calendar,
  DollarSign,
  Tag,
  AlertOctagon,
} from 'lucide-react';
import { Card } from '../../components/common/Card';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';
import { formatDate } from '../../utils/formatters';
import reviewService from '../../services/reviewService';
import {
  ReviewDetailResponse,
  ReviewCorrectionItem,
  ReviewHistoryItem,
  ReviewPriority,
} from '../../types/review';
import { useAuth } from '../../context/AuthContext';

export const ReviewWorkspacePage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { user } = useAuth();

  const [detail, setDetail] = useState<ReviewDetailResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<'fields' | 'ocr' | 'validation' | 'history' | 'pii'>('fields');

  // Modals state
  const [correctionModalOpen, setCorrectionModalOpen] = useState<boolean>(false);
  const [selectedField, setSelectedField] = useState<{ name: string; value: string } | null>(null);
  const [correctionValue, setCorrectionValue] = useState<string>('');
  const [correctionReason, setCorrectionReason] = useState<string>('');
  const [isTrainingCandidate, setIsTrainingCandidate] = useState<boolean>(true);
  const [correctionSubmitting, setCorrectionSubmitting] = useState<boolean>(false);
  const [correctionError, setCorrectionError] = useState<string | null>(null);

  // Approval modal state
  const [approveModalOpen, setApproveModalOpen] = useState<boolean>(false);
  const [approvalNotes, setApprovalNotes] = useState<string>('');
  const [approvalComments, setApprovalComments] = useState<string>('');
  const [approving, setApproving] = useState<boolean>(false);
  const [approvalError, setApprovalError] = useState<string | null>(null);

  // Rejection modal state
  const [rejectModalOpen, setRejectModalOpen] = useState<boolean>(false);
  const [rejectionReason, setRejectionReason] = useState<string>('');
  const [rejectionComments, setRejectionComments] = useState<string>('');
  const [rejecting, setRejecting] = useState<boolean>(false);
  const [rejectionError, setRejectionError] = useState<string | null>(null);

  // Comment state
  const [newComment, setNewComment] = useState<string>('');
  const [commentSubmitting, setCommentSubmitting] = useState<boolean>(false);

  const fetchReviewDetail = useCallback(async () => {
    if (!id) return;
    try {
      setError(null);
      const data = await reviewService.getReviewDetail(Number(id));
      setDetail(data);
    } catch (err: any) {
      console.error('Failed to load review workspace:', err);
      setError(err?.response?.data?.detail || err?.response?.data?.error?.message || 'Failed to load review workspace.');
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    fetchReviewDetail();
  }, [fetchReviewDetail]);

  const handleSelfAssign = async () => {
    if (!detail) return;
    try {
      await reviewService.assignReview(detail.review.id, { self_assign: true });
      fetchReviewDetail();
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Failed to assign review.');
    }
  };

  const openCorrectionModal = (fieldName: string, currentValue: any) => {
    setSelectedField({
      name: fieldName,
      value: currentValue !== null && currentValue !== undefined ? String(currentValue) : '',
    });
    setCorrectionValue(currentValue !== null && currentValue !== undefined ? String(currentValue) : '');
    setCorrectionReason('');
    setIsTrainingCandidate(true);
    setCorrectionError(null);
    setCorrectionModalOpen(true);
  };

  const handleApplyCorrection = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail || !selectedField) return;
    setCorrectionSubmitting(true);
    setCorrectionError(null);

    try {
      await reviewService.applyCorrection(detail.review.id, {
        field_name: selectedField.name,
        original_value: selectedField.value || null,
        corrected_value: correctionValue,
        reason: correctionReason || undefined,
        is_training_candidate: isTrainingCandidate,
      });
      setCorrectionModalOpen(false);
      fetchReviewDetail();
    } catch (err: any) {
      setCorrectionError(err?.response?.data?.detail || 'Failed to apply field correction.');
    } finally {
      setCorrectionSubmitting(false);
    }
  };

  const handleAddComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail || !newComment.trim()) return;
    setCommentSubmitting(true);
    try {
      await reviewService.addComment(detail.review.id, newComment.trim());
      setNewComment('');
      fetchReviewDetail();
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Failed to post comment.');
    } finally {
      setCommentSubmitting(false);
    }
  };

  const handleApprove = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail) return;
    setApproving(true);
    setApprovalError(null);

    try {
      await reviewService.approveReview(detail.review.id, {
        comments: approvalComments || undefined,
        resolution_notes: approvalNotes || undefined,
      });
      setApproveModalOpen(false);
      fetchReviewDetail();
    } catch (err: any) {
      setApprovalError(err?.response?.data?.detail || 'Failed to approve review.');
    } finally {
      setApproving(false);
    }
  };

  const handleReject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail) return;
    if (!rejectionReason.trim()) {
      setRejectionError('Rejection reason is required.');
      return;
    }
    setRejecting(true);
    setRejectionError(null);

    try {
      await reviewService.rejectReview(detail.review.id, {
        rejection_reason: rejectionReason.trim(),
        comments: rejectionComments || undefined,
      });
      setRejectModalOpen(false);
      fetchReviewDetail();
    } catch (err: any) {
      setRejectionError(err?.response?.data?.detail || 'Failed to reject review.');
    } finally {
      setRejecting(false);
    }
  };

  if (loading) {
    return (
      <div className="py-24 flex justify-center">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  if (error || !detail) {
    return (
      <div className="max-w-xl mx-auto py-12 text-center">
        <AlertTriangle className="w-12 h-12 text-rose-500 mx-auto mb-3" />
        <h2 className="text-lg font-bold text-slate-900">Review Item Unavailable</h2>
        <p className="text-xs text-slate-500 mt-1">{error || 'Review queue item not found.'}</p>
        <Button variant="outline" size="sm" className="mt-4" onClick={() => navigate('/reviews')}>
          Back to Review Queue
        </Button>
      </div>
    );
  }

  const { review, document: doc, classification, extraction, validation, corrections, history } = detail;
  const hasCriticalValidationErrors = validation?.error_rules && validation.error_rules > 0;
  const isFinalized = review.status === 'APPROVED' || review.status === 'REJECTED';

  return (
    <div className="space-y-6">
      {/* Top Breadcrumb & Navigation */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center space-x-3">
          <Button
            variant="outline"
            size="sm"
            onClick={() => navigate('/reviews')}
            leftIcon={<ArrowLeft className="w-3.5 h-3.5" />}
          >
            Queue
          </Button>
          <div>
            <div className="flex items-center space-x-2">
              <h1 className="text-lg font-bold text-slate-900 truncate max-w-md">{doc.filename}</h1>
              <Badge variant="status" statusValue={review.status}>
                {review.status}
              </Badge>
              <span
                className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${
                  review.priority === 'CRITICAL'
                    ? 'bg-rose-50 text-rose-700 border-rose-300'
                    : review.priority === 'HIGH'
                    ? 'bg-amber-50 text-amber-700 border-amber-300'
                    : 'bg-blue-50 text-blue-700 border-blue-300'
                }`}
              >
                {review.priority}
              </span>
            </div>
            <p className="text-xs text-slate-500 mt-0.5 font-mono">
              ID: {doc.document_id} • Type: <span className="uppercase font-semibold">{review.document_type}</span>
            </p>
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex items-center space-x-2">
          {!review.assigned_to_id && !isFinalized && (
            <Button
              variant="outline"
              size="sm"
              onClick={handleSelfAssign}
              leftIcon={<UserCheck className="w-3.5 h-3.5" />}
            >
              Assign to Me
            </Button>
          )}

          {!isFinalized && (
            <>
              <Button
                variant="danger"
                size="sm"
                onClick={() => setRejectModalOpen(true)}
                leftIcon={<XCircle className="w-3.5 h-3.5" />}
              >
                Reject
              </Button>
              <Button
                variant="primary"
                size="sm"
                onClick={() => setApproveModalOpen(true)}
                leftIcon={<CheckCircle className="w-3.5 h-3.5" />}
              >
                Approve
              </Button>
            </>
          )}
        </div>
      </div>

      {/* Flag Alert Banner */}
      <div className="bg-amber-50 border border-amber-200 rounded-xl p-3.5 text-xs text-amber-800 flex items-start justify-between gap-3">
        <div className="flex items-start space-x-2.5">
          <AlertTriangle className="w-4 h-4 text-amber-600 mt-0.5 shrink-0" />
          <div>
            <span className="font-semibold">Review Trigger: {review.trigger_type || 'SYSTEM'}</span>
            <p className="text-amber-700 mt-0.5">{review.reason}</p>
          </div>
        </div>
        {review.confidence_score !== null && review.confidence_score !== undefined && (
          <div className="text-right shrink-0">
            <span className="text-[10px] text-amber-600 block">Overall Score</span>
            <span className="font-bold text-amber-900 text-sm">{(review.confidence_score * 100).toFixed(1)}%</span>
          </div>
        )}
      </div>

      {/* Workspace Tabs */}
      <div className="flex border-b border-slate-200 text-xs font-medium">
        <button
          onClick={() => setActiveTab('fields')}
          className={`px-4 py-2.5 border-b-2 flex items-center space-x-1.5 ${
            activeTab === 'fields'
              ? 'border-brand-600 text-brand-600 font-semibold'
              : 'border-transparent text-slate-500 hover:text-slate-700'
          }`}
        >
          <FileText className="w-3.5 h-3.5" />
          <span>Extracted Fields & Corrections ({corrections.length})</span>
        </button>
        <button
          onClick={() => setActiveTab('validation')}
          className={`px-4 py-2.5 border-b-2 flex items-center space-x-1.5 ${
            activeTab === 'validation'
              ? 'border-brand-600 text-brand-600 font-semibold'
              : 'border-transparent text-slate-500 hover:text-slate-700'
          }`}
        >
          <ShieldAlert className="w-3.5 h-3.5" />
          <span>Validation Rules ({validation?.results?.length ?? 0})</span>
        </button>
        <button
          onClick={() => setActiveTab('ocr')}
          className={`px-4 py-2.5 border-b-2 flex items-center space-x-1.5 ${
            activeTab === 'ocr'
              ? 'border-brand-600 text-brand-600 font-semibold'
              : 'border-transparent text-slate-500 hover:text-slate-700'
          }`}
        >
          <Search className="w-3.5 h-3.5" />
          <span>OCR Evidence Text</span>
        </button>
        <button
          onClick={() => setActiveTab('history')}
          className={`px-4 py-2.5 border-b-2 flex items-center space-x-1.5 ${
            activeTab === 'history'
              ? 'border-brand-600 text-brand-600 font-semibold'
              : 'border-transparent text-slate-500 hover:text-slate-700'
          }`}
        >
          <History className="w-3.5 h-3.5" />
          <span>Audit Trail ({history.length})</span>
        </button>
        <button
          onClick={() => setActiveTab('pii')}
          className={`px-4 py-2.5 border-b-2 flex items-center space-x-1.5 ${
            activeTab === 'pii'
              ? 'border-brand-600 text-brand-600 font-semibold'
              : 'border-transparent text-slate-500 hover:text-slate-700'
          }`}
        >
          <ShieldAlert className="w-3.5 h-3.5 text-rose-500" />
          <span>PII & Redaction ({detail?.pii_detections?.length ?? 0})</span>
        </button>
      </div>

      {/* Main Workspace Body */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left 2 Columns: Tab Content */}
        <div className="lg:col-span-2 space-y-4">
          {/* TAB 1: EXTRACTED FIELDS & CORRECTIONS */}
          {activeTab === 'fields' && (
            <Card title="Structured Fields & Verification">
              <div className="space-y-4">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold">
                      <tr>
                        <th className="py-2.5 px-3">Field Name</th>
                        <th className="py-2.5 px-3">Extracted / Corrected Value</th>
                        <th className="py-2.5 px-2">Confidence</th>
                        <th className="py-2.5 px-3 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {/* Check if Invoice details */}
                      {review.document_type.toLowerCase() === 'invoice' && extraction?.details && (
                        <>
                          {[
                            { key: 'invoice_number', label: 'Invoice Number', val: extraction.details.invoice_number },
                            { key: 'vendor_name', label: 'Vendor Name', val: extraction.details.vendor_name },
                            { key: 'vendor_address', label: 'Vendor Address', val: extraction.details.vendor_address },
                            { key: 'invoice_date', label: 'Invoice Date', val: extraction.details.invoice_date },
                            { key: 'due_date', label: 'Due Date', val: extraction.details.due_date },
                            { key: 'subtotal', label: 'Subtotal', val: extraction.details.subtotal },
                            { key: 'tax_amount', label: 'Tax Amount', val: extraction.details.tax_amount },
                            { key: 'total_amount', label: 'Total Amount', val: extraction.details.total_amount },
                            { key: 'currency', label: 'Currency', val: extraction.details.currency },
                            { key: 'payment_terms', label: 'Payment Terms', val: extraction.details.payment_terms },
                          ].map((field) => (
                            <tr key={field.key} className="hover:bg-slate-50">
                              <td className="py-2.5 px-3 font-medium text-slate-800">{field.label}</td>
                              <td className="py-2.5 px-3 font-mono text-slate-900">
                                {field.val !== null && field.val !== undefined ? (
                                  <span>{String(field.val)}</span>
                                ) : (
                                  <span className="text-rose-500 italic">Missing</span>
                                )}
                              </td>
                              <td className="py-2.5 px-2">
                                <span className="font-mono text-slate-500">
                                  {extraction?.fields?.find((f) => f.field_name === field.key)?.confidence
                                    ? `${(extraction.fields.find((f) => f.field_name === field.key)!.confidence! * 100).toFixed(0)}%`
                                    : '—'}
                                </span>
                              </td>
                              <td className="py-2.5 px-3 text-right">
                                {!isFinalized && (
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    onClick={() => openCorrectionModal(field.key, field.val)}
                                    leftIcon={<Edit3 className="w-3 h-3" />}
                                  >
                                    Correct
                                  </Button>
                                )}
                              </td>
                            </tr>
                          ))}
                        </>
                      )}

                      {/* Check if Contract details */}
                      {review.document_type.toLowerCase() === 'contract' && extraction?.details && (
                        <>
                          {[
                            { key: 'contract_title', label: 'Contract Title', val: extraction.details.contract_title },
                            { key: 'effective_date', label: 'Effective Date', val: extraction.details.effective_date },
                            { key: 'expiration_date', label: 'Expiration Date', val: extraction.details.expiration_date },
                            { key: 'total_value', label: 'Total Value', val: extraction.details.total_value },
                            { key: 'governing_law', label: 'Governing Law', val: extraction.details.governing_law },
                          ].map((field) => (
                            <tr key={field.key} className="hover:bg-slate-50">
                              <td className="py-2.5 px-3 font-medium text-slate-800">{field.label}</td>
                              <td className="py-2.5 px-3 font-mono text-slate-900">
                                {field.val !== null && field.val !== undefined ? (
                                  <span>{String(field.val)}</span>
                                ) : (
                                  <span className="text-rose-500 italic">Missing</span>
                                )}
                              </td>
                              <td className="py-2.5 px-2">
                                <span className="font-mono text-slate-500">—</span>
                              </td>
                              <td className="py-2.5 px-3 text-right">
                                {!isFinalized && (
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    onClick={() => openCorrectionModal(field.key, field.val)}
                                    leftIcon={<Edit3 className="w-3 h-3" />}
                                  >
                                    Correct
                                  </Button>
                                )}
                              </td>
                            </tr>
                          ))}
                        </>
                      )}

                      {/* Check if Form details */}
                      {review.document_type.toLowerCase() === 'form' && extraction?.details && (
                        <>
                          {[
                            { key: 'form_name', label: 'Form Name', val: extraction.details.form_name },
                            { key: 'form_number', label: 'Form Number', val: extraction.details.form_number },
                            { key: 'organization_name', label: 'Organization', val: extraction.details.organization_name },
                            { key: 'person_name', label: 'Applicant / Person', val: extraction.details.person_name },
                            { key: 'email', label: 'Email Address', val: extraction.details.email },
                            { key: 'phone', label: 'Phone', val: extraction.details.phone },
                            { key: 'completion_status', label: 'Completion Status', val: extraction.details.completion_status },
                          ].map((field) => (
                            <tr key={field.key} className="hover:bg-slate-50">
                              <td className="py-2.5 px-3 font-medium text-slate-800">{field.label}</td>
                              <td className="py-2.5 px-3 font-mono text-slate-900">
                                {field.val !== null && field.val !== undefined ? (
                                  <span>{String(field.val)}</span>
                                ) : (
                                  <span className="text-rose-500 italic">Missing</span>
                                )}
                              </td>
                              <td className="py-2.5 px-2">
                                <span className="font-mono text-slate-500">—</span>
                              </td>
                              <td className="py-2.5 px-3 text-right">
                                {!isFinalized && (
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    onClick={() => openCorrectionModal(field.key, field.val)}
                                    leftIcon={<Edit3 className="w-3 h-3" />}
                                  >
                                    Correct
                                  </Button>
                                )}
                              </td>
                            </tr>
                          ))}
                        </>
                      )}
                    </tbody>
                  </table>
                </div>

                {/* Applied Corrections List */}
                {corrections.length > 0 && (
                  <div className="mt-4 pt-4 border-t border-slate-100">
                    <h4 className="text-xs font-semibold text-slate-700 mb-2 flex items-center space-x-1.5">
                      <Database className="w-3.5 h-3.5 text-indigo-600" />
                      <span>Reviewer Corrections Applied ({corrections.length})</span>
                    </h4>
                    <div className="space-y-2">
                      {corrections.map((c) => (
                        <div
                          key={c.id}
                          className="p-2.5 bg-slate-50 border border-slate-200 rounded-lg text-xs space-y-1"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-bold text-slate-800 font-mono">{c.field_name}</span>
                            <span className="text-[10px] text-slate-400">{formatDate(c.created_at)}</span>
                          </div>
                          <div className="text-[11px] text-slate-600 flex items-center space-x-2">
                            <span className="line-through text-slate-400">{c.original_value || 'None'}</span>
                            <ChevronRight className="w-3 h-3 text-slate-400" />
                            <span className="font-semibold text-emerald-700">{c.corrected_value}</span>
                          </div>
                          {c.reason && <p className="text-[10px] text-slate-500 italic">Reason: {c.reason}</p>}
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </Card>
          )}

          {/* TAB 2: VALIDATION RULES */}
          {activeTab === 'validation' && (
            <Card title="Cross-Document Validation Rules">
              <div className="space-y-3">
                {validation?.results && validation.results.length > 0 ? (
                  validation.results.map((rule, idx) => (
                    <div
                      key={idx}
                      className={`p-3 rounded-lg border text-xs flex items-start justify-between gap-3 ${
                        rule.status === 'PASS'
                          ? 'bg-emerald-50/50 border-emerald-200'
                          : rule.severity === 'ERROR'
                          ? 'bg-rose-50 border-rose-200'
                          : 'bg-amber-50 border-amber-200'
                      }`}
                    >
                      <div className="space-y-1">
                        <div className="flex items-center space-x-2">
                          <span className="font-bold font-mono text-slate-800">{rule.rule_code}</span>
                          <span className="text-[10px] text-slate-500">({rule.rule_name})</span>
                          <span
                            className={`px-1.5 py-0.2 rounded text-[10px] font-bold ${
                              rule.status === 'PASS'
                                ? 'bg-emerald-100 text-emerald-800'
                                : rule.severity === 'ERROR'
                                ? 'bg-rose-100 text-rose-800'
                                : 'bg-amber-100 text-amber-800'
                            }`}
                          >
                            {rule.status}
                          </span>
                        </div>
                        <p className="text-slate-700">{rule.message}</p>
                        {rule.field_name && (
                          <div className="text-[11px] text-slate-500 font-mono">
                            Field: {rule.field_name} • Actual: {rule.actual_value ?? '—'}
                          </div>
                        )}
                      </div>
                    </div>
                  ))
                ) : (
                  <p className="text-xs text-slate-500 italic">No validation rule results recorded.</p>
                )}
              </div>
            </Card>
          )}

          {/* TAB 3: OCR RAW TEXT */}
          {activeTab === 'ocr' && (
            <Card title="Extracted OCR Text & Coordinates">
              <div className="space-y-3">
                <div className="flex items-center justify-between text-xs text-slate-500 border-b border-slate-100 pb-2">
                  <span>Pages: {doc.ocr_page_count || 1}</span>
                  <span>
                    Confidence:{' '}
                    {doc.ocr_confidence ? `${(doc.ocr_confidence * 100).toFixed(1)}%` : '—'}
                  </span>
                </div>
                <div className="bg-slate-900 text-slate-100 p-4 rounded-lg font-mono text-xs overflow-x-auto max-h-96 whitespace-pre-wrap leading-relaxed">
                  {detail.ocr_raw_text || 'No OCR text available for this document.'}
                </div>
              </div>
            </Card>
          )}

          {/* TAB 4: CHRONOLOGICAL AUDIT HISTORY */}
          {activeTab === 'history' && (
            <Card title="Review Audit Trail">
              <div className="relative border-l-2 border-slate-200 ml-4 pl-4 space-y-4">
                {history.map((h) => (
                  <div key={h.id} className="relative text-xs">
                    <div className="absolute -left-[23px] top-0.5 w-3 h-3 rounded-full bg-brand-500 ring-4 ring-white" />
                    <div className="flex items-center space-x-2">
                      <span className="font-bold text-slate-800 font-mono">{h.action}</span>
                      <span className="text-[10px] text-slate-400">{formatDate(h.created_at)}</span>
                    </div>
                    {h.performed_by_name && (
                      <span className="text-[11px] text-slate-500">By {h.performed_by_name}</span>
                    )}
                    {h.notes && <p className="text-slate-600 mt-0.5">{h.notes}</p>}
                  </div>
                ))}
              </div>
            </Card>
          )}

          {/* TAB 5: PII & REDACTION FINDINGS */}
          {activeTab === 'pii' && (
            <Card title="PII Findings & Redaction Integrity">
              <div className="space-y-4">
                <div className="flex items-center justify-between p-3 bg-slate-50 border border-slate-200 rounded-lg text-xs">
                  <div>
                    <span className="font-semibold text-slate-800">
                      PII Status: {detail?.pii_status || (detail?.has_pii ? 'DETECTED' : 'CLEAN')}
                    </span>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      {detail?.pii_detections && detail.pii_detections.length > 0
                        ? `${detail.pii_detections.length} sensitive entities discovered across multi-modal analysis.`
                        : 'No PII findings flagged for this document.'}
                    </p>
                  </div>
                  <Badge statusValue={detail?.has_pii ? 'REVIEW_REQUIRED' : 'APPROVED'}>
                    {detail?.has_pii ? 'PII Detected' : 'Clean'}
                  </Badge>
                </div>

                {detail?.pii_detections && detail.pii_detections.length > 0 ? (
                  <div className="border border-slate-200 rounded-lg overflow-hidden">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold">
                        <tr>
                          <th className="py-2.5 px-3">Category</th>
                          <th className="py-2.5 px-3">Entity Text / Preview</th>
                          <th className="py-2.5 px-2">Confidence</th>
                          <th className="py-2.5 px-2">Page / BBox</th>
                          <th className="py-2.5 px-2">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {detail.pii_detections.map((p, pIdx) => (
                          <tr key={p.id || pIdx} className="hover:bg-slate-50">
                            <td className="py-2.5 px-3">
                              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-100 text-slate-800 border border-slate-200">
                                {p.pii_type}
                              </span>
                            </td>
                            <td className="py-2.5 px-3 font-mono font-medium text-slate-900">
                              {p.original_text || p.mask_preview || p.redacted_text}
                            </td>
                            <td className="py-2.5 px-2">
                              <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                                p.confidence >= 0.85
                                  ? 'bg-emerald-50 text-emerald-700'
                                  : 'bg-amber-50 text-amber-700'
                              }`}>
                                {(p.confidence * 100).toFixed(0)}%
                              </span>
                            </td>
                            <td className="py-2.5 px-2 font-mono text-[10px] text-slate-500">
                              P{p.page_number} {p.bounding_box ? `[${p.bounding_box.map((n: number) => Math.round(n)).join(',')}]` : '(Unmapped)'}
                            </td>
                            <td className="py-2.5 px-2">
                              <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                                p.status === 'FALSE_POSITIVE'
                                  ? 'bg-slate-200 text-slate-600 line-through'
                                  : p.status === 'UNCERTAIN'
                                  ? 'bg-amber-100 text-amber-800'
                                  : 'bg-rose-100 text-rose-800'
                              }`}>
                                {p.status}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="text-xs text-slate-400 py-6 text-center italic">
                    No PII detections exist for this document.
                  </p>
                )}
              </div>
            </Card>
          )}
        </div>

        {/* Right Column: Review Details & Comments */}
        <div className="space-y-4">
          {/* Assignment & Status Card */}
          <Card title="Reviewer Assignment">
            <div className="space-y-3 text-xs">
              <div>
                <span className="text-slate-400 block text-[11px]">Assigned Reviewer</span>
                <span className="font-semibold text-slate-800">
                  {review.assigned_to_name || 'Unassigned'}
                </span>
              </div>
              <div>
                <span className="text-slate-400 block text-[11px]">Resolution Details</span>
                {review.reviewed_at ? (
                  <p className="text-slate-700">
                    Resolved by {review.reviewed_by_name} at {formatDate(review.reviewed_at)}
                  </p>
                ) : (
                  <span className="text-slate-500 italic">Pending human decision</span>
                )}
              </div>
              {review.resolution_notes && (
                <div className="bg-emerald-50 border border-emerald-200 rounded p-2 text-emerald-800">
                  <span className="font-semibold block text-[10px] uppercase">Resolution Notes:</span>
                  <p>{review.resolution_notes}</p>
                </div>
              )}
              {review.rejection_reason && (
                <div className="bg-rose-50 border border-rose-200 rounded p-2 text-rose-800">
                  <span className="font-semibold block text-[10px] uppercase">Rejection Reason:</span>
                  <p>{review.rejection_reason}</p>
                </div>
              )}
            </div>
          </Card>

          {/* Comments Thread */}
          <Card title="Reviewer Discussion">
            <div className="space-y-3 text-xs">
              {review.reviewer_comments ? (
                <div className="bg-slate-50 p-2.5 rounded border border-slate-200 text-slate-700 whitespace-pre-line">
                  {review.reviewer_comments}
                </div>
              ) : (
                <p className="text-slate-400 italic">No comments yet.</p>
              )}

              {!isFinalized && (
                <form onSubmit={handleAddComment} className="pt-2 border-t border-slate-100 space-y-2">
                  <textarea
                    rows={2}
                    value={newComment}
                    onChange={(e) => setNewComment(e.target.value)}
                    placeholder="Add an internal reviewer comment..."
                    className="w-full text-xs p-2 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-brand-500"
                  />
                  <Button
                    type="submit"
                    size="sm"
                    variant="outline"
                    isLoading={commentSubmitting}
                    disabled={!newComment.trim()}
                  >
                    Post Comment
                  </Button>
                </form>
              )}
            </div>
          </Card>
        </div>
      </div>

      {/* CORRECTION MODAL */}
      {correctionModalOpen && selectedField && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-xs p-4">
          <div className="bg-white rounded-xl shadow-xl max-w-md w-full p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="text-sm font-bold text-slate-900">
                Correct Field: <span className="font-mono text-brand-600">{selectedField.name}</span>
              </h3>
              <button
                onClick={() => setCorrectionModalOpen(false)}
                className="text-slate-400 hover:text-slate-600"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleApplyCorrection} className="space-y-3 text-xs">
              {correctionError && (
                <div className="p-2.5 bg-rose-50 border border-rose-200 text-rose-700 rounded-lg">
                  {correctionError}
                </div>
              )}

              <div>
                <label className="block text-slate-500 mb-1">Original Extracted Value</label>
                <input
                  type="text"
                  disabled
                  value={selectedField.value || 'None'}
                  className="w-full p-2 bg-slate-100 border border-slate-200 rounded-lg font-mono text-slate-600"
                />
              </div>

              <div>
                <label className="block text-slate-700 font-semibold mb-1">Corrected Value *</label>
                <input
                  type="text"
                  required
                  value={correctionValue}
                  onChange={(e) => setCorrectionValue(e.target.value)}
                  className="w-full p-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-1 focus:ring-brand-500 font-mono text-slate-900"
                  placeholder="Enter verified value..."
                />
              </div>

              <div>
                <label className="block text-slate-700 font-semibold mb-1">Reason for Correction</label>
                <input
                  type="text"
                  value={correctionReason}
                  onChange={(e) => setCorrectionReason(e.target.value)}
                  className="w-full p-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-1 focus:ring-brand-500 text-slate-900"
                  placeholder="e.g. Corrected vendor name based on OCR header block"
                />
              </div>

              <div className="flex items-center space-x-2 pt-2">
                <input
                  type="checkbox"
                  id="isTrainingCandidate"
                  checked={isTrainingCandidate}
                  onChange={(e) => setIsTrainingCandidate(e.target.checked)}
                  className="rounded text-brand-600 focus:ring-brand-500"
                />
                <label htmlFor="isTrainingCandidate" className="text-slate-700">
                  Mark as training candidate for model fine-tuning
                </label>
              </div>

              <div className="flex justify-end space-x-2 pt-3 border-t border-slate-100">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setCorrectionModalOpen(false)}
                >
                  Cancel
                </Button>
                <Button type="submit" variant="primary" size="sm" isLoading={correctionSubmitting}>
                  Save Correction
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* APPROVE MODAL */}
      {approveModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-xs p-4">
          <div className="bg-white rounded-xl shadow-xl max-w-md w-full p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="text-sm font-bold text-slate-900 flex items-center space-x-2">
                <CheckCircle className="w-4 h-4 text-emerald-600" />
                <span>Approve Document Review</span>
              </h3>
              <button
                onClick={() => setApproveModalOpen(false)}
                className="text-slate-400 hover:text-slate-600"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleApprove} className="space-y-3 text-xs">
              {approvalError && (
                <div className="p-2.5 bg-rose-50 border border-rose-200 text-rose-700 rounded-lg">
                  {approvalError}
                </div>
              )}

              {hasCriticalValidationErrors && (
                <div className="p-3 bg-amber-50 border border-amber-300 rounded-lg text-amber-800 space-y-1">
                  <span className="font-bold flex items-center space-x-1">
                    <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />
                    <span>Unresolved Validation Errors Detected!</span>
                  </span>
                  <p className="text-[11px]">
                    To approve this document with active errors, an explicit, auditable resolution explanation is mandatory.
                  </p>
                </div>
              )}

              {hasCriticalValidationErrors && (
                <div>
                  <label className="block text-slate-700 font-semibold mb-1">
                    Resolution Override Explanation * (Min 10 characters)
                  </label>
                  <textarea
                    required
                    rows={3}
                    value={approvalNotes}
                    onChange={(e) => setApprovalNotes(e.target.value)}
                    className="w-full p-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-1 focus:ring-brand-500 text-slate-900"
                    placeholder="Document why this error was accepted (e.g., Verified rounding tolerance)..."
                  />
                </div>
              )}

              <div>
                <label className="block text-slate-700 font-semibold mb-1">Review Comments (Optional)</label>
                <textarea
                  rows={2}
                  value={approvalComments}
                  onChange={(e) => setApprovalComments(e.target.value)}
                  className="w-full p-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-1 focus:ring-brand-500 text-slate-900"
                  placeholder="Optional final audit remarks..."
                />
              </div>

              <div className="flex justify-end space-x-2 pt-3 border-t border-slate-100">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setApproveModalOpen(false)}
                >
                  Cancel
                </Button>
                <Button type="submit" variant="primary" size="sm" isLoading={approving}>
                  Confirm Approval
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* REJECT MODAL */}
      {rejectModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-xs p-4">
          <div className="bg-white rounded-xl shadow-xl max-w-md w-full p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="text-sm font-bold text-slate-900 flex items-center space-x-2 text-rose-600">
                <XCircle className="w-4 h-4 text-rose-600" />
                <span>Reject Document</span>
              </h3>
              <button
                onClick={() => setRejectModalOpen(false)}
                className="text-slate-400 hover:text-slate-600"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleReject} className="space-y-3 text-xs">
              {rejectionError && (
                <div className="p-2.5 bg-rose-50 border border-rose-200 text-rose-700 rounded-lg">
                  {rejectionError}
                </div>
              )}

              <div>
                <label className="block text-slate-700 font-semibold mb-1">
                  Rejection Reason * (Required, min 5 characters)
                </label>
                <textarea
                  required
                  rows={3}
                  value={rejectionReason}
                  onChange={(e) => setRejectionReason(e.target.value)}
                  className="w-full p-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-1 focus:ring-rose-500 text-slate-900"
                  placeholder="Detail the failure reasons (e.g., Unacceptable liability clause or corrupted invoice)..."
                />
              </div>

              <div>
                <label className="block text-slate-700 font-semibold mb-1">Internal Comments (Optional)</label>
                <textarea
                  rows={2}
                  value={rejectionComments}
                  onChange={(e) => setRejectionComments(e.target.value)}
                  className="w-full p-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-1 focus:ring-slate-400 text-slate-900"
                  placeholder="Additional guidance for document uploader..."
                />
              </div>

              <div className="flex justify-end space-x-2 pt-3 border-t border-slate-100">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setRejectModalOpen(false)}
                >
                  Cancel
                </Button>
                <Button type="submit" variant="danger" size="sm" isLoading={rejecting}>
                  Confirm Rejection
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
