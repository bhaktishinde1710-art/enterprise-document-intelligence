import React from 'react';
import { ShoppingCart, Calendar, DollarSign, Layers } from 'lucide-react';

interface POSummaryCardProps {
  po: {
    po_number: string;
    vendor_name?: string | null;
    total_amount?: number | string | null;
    currency?: string;
    status?: string | null;
    order_date?: string | null;
    lines_count?: number;
  };
}

export const POSummaryCard: React.FC<POSummaryCardProps> = ({ po }) => {
  return (
    <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 hover:border-emerald-300 transition-all">
      <div className="flex items-start justify-between gap-3 mb-2.5">
        <div className="flex items-center gap-2.5">
          <div className="p-2 bg-emerald-50 text-emerald-600 rounded-lg">
            <ShoppingCart className="w-5 h-5" />
          </div>
          <div>
            <h4 className="text-sm font-semibold text-slate-900">PO #{po.po_number}</h4>
            <p className="text-xs text-slate-500">{po.vendor_name || 'Vendor PO'}</p>
          </div>
        </div>
        <span className="text-xs px-2.5 py-0.5 rounded-full font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
          {po.status || 'ISSUED'}
        </span>
      </div>

      <div className="grid grid-cols-2 gap-2 text-xs text-slate-600 bg-slate-50 p-2.5 rounded-lg border border-slate-100">
        <div className="flex items-center gap-1.5">
          <DollarSign className="w-3.5 h-3.5 text-slate-400" />
          <span className="font-semibold text-slate-800">
            {po.currency || 'INR'} {po.total_amount ? Number(po.total_amount).toLocaleString() : '0.00'}
          </span>
        </div>
        <div className="flex items-center gap-1.5">
          <Calendar className="w-3.5 h-3.5 text-slate-400" />
          <span>{po.order_date || 'Date N/A'}</span>
        </div>
        {po.lines_count !== undefined && (
          <div className="flex items-center gap-1.5 col-span-2">
            <Layers className="w-3.5 h-3.5 text-slate-400" />
            <span>{po.lines_count} lines on purchase order</span>
          </div>
        )}
      </div>
    </div>
  );
};
