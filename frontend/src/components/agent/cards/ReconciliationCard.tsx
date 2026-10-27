import React from 'react';
import { GitCompare, AlertTriangle, CheckCircle, ShieldAlert } from 'lucide-react';

interface ReconciliationCardProps {
  reconciliation: {
    run_id?: number | string;
    run_number?: string | null;
    status: string;
    match_mode: string;
    findings_count: number;
    variance_amount?: number | string | null;
  };
  onViewFindings?: (runId: number | string) => void;
}

export const ReconciliationCard: React.FC<ReconciliationCardProps> = ({ reconciliation, onViewFindings }) => {
  const getBadge = (status: string) => {
    switch (status) {
      case 'MATCHED':
      case 'MATCHED_WITHIN_TOLERANCE':
        return {
          icon: <CheckCircle className="w-4 h-4 text-emerald-600" />,
          classes: 'bg-emerald-50 text-emerald-800 border-emerald-200',
        };
      case 'REVIEW_REQUIRED':
        return {
          icon: <AlertTriangle className="w-4 h-4 text-amber-600" />,
          classes: 'bg-amber-50 text-amber-800 border-amber-200',
        };
      case 'BLOCKED':
      case 'FAILED':
        return {
          icon: <ShieldAlert className="w-4 h-4 text-rose-600" />,
          classes: 'bg-rose-50 text-rose-800 border-rose-200',
        };
      default:
        return {
          icon: <GitCompare className="w-4 h-4 text-slate-600" />,
          classes: 'bg-slate-50 text-slate-800 border-slate-200',
        };
    }
  };

  const badge = getBadge(reconciliation.status);

  return (
    <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 hover:border-violet-300 transition-all">
      <div className="flex items-center justify-between gap-3 mb-2.5">
        <div className="flex items-center gap-2">
          <div className="p-2 bg-violet-50 text-violet-600 rounded-lg">
            <GitCompare className="w-5 h-5" />
          </div>
          <div>
            <h4 className="text-sm font-semibold text-slate-900">
              {reconciliation.run_number || `Reconciliation #${reconciliation.run_id || 'Active'}`}
            </h4>
            <p className="text-xs text-slate-500">Mode: {reconciliation.match_mode}</p>
          </div>
        </div>
        <div className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border ${badge.classes}`}>
          {badge.icon}
          <span>{reconciliation.status}</span>
        </div>
      </div>

      <div className="flex items-center justify-between text-xs text-slate-600 bg-slate-50 p-2.5 rounded-lg border border-slate-100 mb-2">
        <span>Discrepancy Findings:</span>
        <span className="font-bold text-slate-900">{reconciliation.findings_count}</span>
      </div>

      {reconciliation.run_id && onViewFindings && (
        <button
          onClick={() => onViewFindings(reconciliation.run_id!)}
          className="w-full text-center px-3 py-1.5 text-xs font-medium text-violet-700 bg-violet-50 hover:bg-violet-100 rounded-lg transition-colors"
        >
          Inspect Detailed Findings
        </button>
      )}
    </div>
  );
};
