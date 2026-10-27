import React from 'react';
import { Truck, Calendar, CheckCircle2, XCircle } from 'lucide-react';

interface GRNSummaryCardProps {
  grn: {
    grn_number: string;
    receipt_date?: string | null;
    status?: string | null;
    received_count?: number;
    accepted_count?: number;
    rejected_count?: number;
  };
}

export const GRNSummaryCard: React.FC<GRNSummaryCardProps> = ({ grn }) => {
  return (
    <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 hover:border-blue-300 transition-all">
      <div className="flex items-start justify-between gap-3 mb-2.5">
        <div className="flex items-center gap-2.5">
          <div className="p-2 bg-blue-50 text-blue-600 rounded-lg">
            <Truck className="w-5 h-5" />
          </div>
          <div>
            <h4 className="text-sm font-semibold text-slate-900">GRN #{grn.grn_number}</h4>
            <p className="text-xs text-slate-500">Warehouse Goods Receipt</p>
          </div>
        </div>
        <span className="text-xs px-2.5 py-0.5 rounded-full font-medium bg-blue-50 text-blue-700 border border-blue-200">
          {grn.status || 'RECEIVED'}
        </span>
      </div>

      <div className="grid grid-cols-2 gap-2 text-xs text-slate-600 bg-slate-50 p-2.5 rounded-lg border border-slate-100">
        <div className="flex items-center gap-1.5 col-span-2">
          <Calendar className="w-3.5 h-3.5 text-slate-400" />
          <span>Received on {grn.receipt_date || 'Date N/A'}</span>
        </div>
        <div className="flex items-center gap-1.5 text-emerald-700 font-medium">
          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />
          <span>{grn.accepted_count ?? 0} Accepted Items</span>
        </div>
        <div className="flex items-center gap-1.5 text-rose-700 font-medium">
          <XCircle className="w-3.5 h-3.5 text-rose-500" />
          <span>{grn.rejected_count ?? 0} Rejected Items</span>
        </div>
      </div>
    </div>
  );
};
