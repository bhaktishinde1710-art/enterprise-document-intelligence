import React, { useState } from 'react';
import { ShieldCheck, UserCheck, AlertCircle, Check, X, FileText } from 'lucide-react';
import { useAuth } from '../../../context/AuthContext';

interface ApprovalCaseCardProps {
  approvalCase: {
    id: number;
    case_number: string;
    invoice_id: number;
    status: string;
    approval_tier?: string | number | null;
    requested_action?: string | null;
    trigger_reasons_snapshot?: string | null;
  };
  onDecide?: (caseId: number, decision: 'APPROVE' | 'REJECT' | 'REQUEST_CREDIT_NOTE', comments: string) => Promise<void>;
}

export const ApprovalCaseCard: React.FC<ApprovalCaseCardProps> = ({ approvalCase, onDecide }) => {
  const { hasRole } = useAuth();
  const isReviewerOrAdmin = hasRole(['ADMIN', 'REVIEWER']);

  const [decisionMode, setDecisionMode] = useState<'APPROVE' | 'REJECT' | 'REQUEST_CREDIT_NOTE' | null>(null);
  const [comment, setComment] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async () => {
    if (!decisionMode || !onDecide) return;
    try {
      setIsSubmitting(true);
      await onDecide(approvalCase.id, decisionMode, comment);
      setDecisionMode(null);
      setComment('');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="bg-white rounded-xl border border-amber-200 shadow-sm p-4 bg-gradient-to-br from-amber-50/40 to-white">
      <div className="flex items-start justify-between gap-3 mb-2.5">
        <div className="flex items-center gap-2.5">
          <div className="p-2 bg-amber-100 text-amber-800 rounded-lg">
            <ShieldCheck className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h4 className="text-sm font-semibold text-slate-900">Case #{approvalCase.case_number}</h4>
              <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">
                Tier {approvalCase.approval_tier ?? 1}
              </span>
            </div>
            <p className="text-xs text-slate-500">Requested Action: {approvalCase.requested_action || 'APPROVE_VARIANCE'}</p>
          </div>
        </div>
        <span className="text-xs px-2.5 py-1 rounded-full font-semibold border bg-amber-50 text-amber-800 border-amber-300">
          {approvalCase.status}
        </span>
      </div>

      <div className="bg-amber-100/50 p-2.5 rounded-lg border border-amber-200 text-xs text-amber-900 mb-3 flex items-start gap-2">
        <AlertCircle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
        <div>
          <span className="font-semibold">Human Approval Required: </span>
          The operational agent cannot independently sign off or release funds. A designated manager must review and authorize.
        </div>
      </div>

      {isReviewerOrAdmin && approvalCase.status === 'PENDING_APPROVAL' && onDecide && (
        <div className="pt-2 border-t border-slate-200">
          {!decisionMode ? (
            <div className="flex items-center gap-2">
              <button
                onClick={() => setDecisionMode('APPROVE')}
                className="flex-1 flex items-center justify-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-700 rounded-lg transition-colors"
              >
                <Check className="w-3.5 h-3.5" />
                <span>Approve Variance</span>
              </button>
              <button
                onClick={() => setDecisionMode('REQUEST_CREDIT_NOTE')}
                className="flex-1 flex items-center justify-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-amber-700 bg-amber-100 hover:bg-amber-200 rounded-lg transition-colors"
              >
                <FileText className="w-3.5 h-3.5" />
                <span>Request Credit</span>
              </button>
              <button
                onClick={() => setDecisionMode('REJECT')}
                className="flex-1 flex items-center justify-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-rose-700 bg-rose-100 hover:bg-rose-200 rounded-lg transition-colors"
              >
                <X className="w-3.5 h-3.5" />
                <span>Reject</span>
              </button>
            </div>
          ) : (
            <div className="space-y-2 bg-slate-50 p-3 rounded-lg border border-slate-200">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-slate-800">
                  Confirm Decision: <span className="uppercase text-indigo-600">{decisionMode}</span>
                </span>
                <button
                  onClick={() => setDecisionMode(null)}
                  className="text-slate-400 hover:text-slate-600 text-xs"
                >
                  Cancel
                </button>
              </div>
              <textarea
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                placeholder="Enter mandatory managerial audit justification..."
                className="w-full text-xs p-2 rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-indigo-500 bg-white"
                rows={2}
              />
              <button
                onClick={handleSubmit}
                disabled={isSubmitting || !comment.trim()}
                className="w-full py-1.5 px-3 text-xs font-semibold text-white bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 rounded-lg transition-colors flex items-center justify-center gap-1.5"
              >
                <UserCheck className="w-3.5 h-3.5" />
                <span>{isSubmitting ? 'Recording Decision...' : 'Submit Sign-Off Decision'}</span>
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
