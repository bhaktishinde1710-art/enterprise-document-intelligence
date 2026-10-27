import React from 'react';
import { AlertCircle, AlertTriangle, Info, ArrowRight } from 'lucide-react';

interface DiscrepancyCardProps {
  finding: {
    rule_id: string;
    severity: string;
    field_name?: string | null;
    expected_value?: string | null;
    actual_value?: string | null;
    variance_amount?: number | string | null;
    variance_percentage?: number | string | null;
    recommended_action?: string | null;
  };
}

export const DiscrepancyCard: React.FC<DiscrepancyCardProps> = ({ finding }) => {
  const getSeverityStyle = (sev: string) => {
    switch (sev.toUpperCase()) {
      case 'CRITICAL':
        return {
          icon: <AlertCircle className="w-4 h-4 text-rose-600" />,
          badge: 'bg-rose-50 text-rose-700 border-rose-200',
          border: 'border-l-rose-500',
        };
      case 'WARNING':
        return {
          icon: <AlertTriangle className="w-4 h-4 text-amber-600" />,
          badge: 'bg-amber-50 text-amber-700 border-amber-200',
          border: 'border-l-amber-500',
        };
      default:
        return {
          icon: <Info className="w-4 h-4 text-blue-600" />,
          badge: 'bg-blue-50 text-blue-700 border-blue-200',
          border: 'border-l-blue-500',
        };
    }
  };

  const style = getSeverityStyle(finding.severity);

  return (
    <div className={`bg-white rounded-xl border border-slate-200 shadow-sm p-4 border-l-4 ${style.border}`}>
      <div className="flex items-center justify-between gap-2 mb-2">
        <div className="flex items-center gap-1.5">
          {style.icon}
          <span className="text-xs font-bold text-slate-900 font-mono">{finding.rule_id}</span>
        </div>
        <span className={`text-[11px] px-2 py-0.5 rounded-full font-semibold border ${style.badge}`}>
          {finding.severity}
        </span>
      </div>

      <div className="text-xs text-slate-700 space-y-1.5 mb-2.5">
        {finding.field_name && (
          <p className="text-slate-500">
            Target Field: <span className="font-medium text-slate-800">{finding.field_name}</span>
          </p>
        )}
        <div className="grid grid-cols-2 gap-2 bg-slate-50 p-2 rounded-lg border border-slate-100 font-mono text-[11px]">
          <div>
            <span className="text-slate-400 block text-[10px] uppercase">Expected</span>
            <span className="text-slate-800 font-semibold">{finding.expected_value ?? 'N/A'}</span>
          </div>
          <div>
            <span className="text-slate-400 block text-[10px] uppercase">Actual</span>
            <span className="text-rose-700 font-semibold">{finding.actual_value ?? 'N/A'}</span>
          </div>
        </div>
      </div>

      {finding.recommended_action && (
        <div className="flex items-start gap-1.5 text-xs text-slate-600 bg-amber-50/50 p-2 rounded-lg border border-amber-100/60">
          <ArrowRight className="w-3.5 h-3.5 text-amber-600 shrink-0 mt-0.5" />
          <span><strong className="text-amber-900">Recommended Action:</strong> {finding.recommended_action}</span>
        </div>
      )}
    </div>
  );
};
