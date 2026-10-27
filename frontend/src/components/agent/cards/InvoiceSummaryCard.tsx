import React from 'react';
import { FileText, ArrowUpRight, Calendar, DollarSign, Tag } from 'lucide-react';

interface InvoiceSummaryCardProps {
  invoice: {
    invoice_number?: string | null;
    vendor_name?: string | null;
    total_amount?: number | string | null;
    currency?: string;
    invoice_date?: string | null;
    due_date?: string | null;
    reconciliation_status?: string | null;
    document_id: string;
    line_items_count?: number;
  };
  onInvestigate?: (documentId: string) => void;
}

export const InvoiceSummaryCard: React.FC<InvoiceSummaryCardProps> = ({ invoice, onInvestigate }) => {
  const statusColor = (status?: string | null) => {
    switch (status) {
      case 'MATCHED':
      case 'MATCHED_WITHIN_TOLERANCE':
        return 'bg-emerald-50 text-emerald-700 border-emerald-200';
      case 'REVIEW_REQUIRED':
        return 'bg-amber-50 text-amber-700 border-amber-200';
      case 'BLOCKED':
      case 'FAILED':
        return 'bg-rose-50 text-rose-700 border-rose-200';
      default:
        return 'bg-slate-50 text-slate-700 border-slate-200';
    }
  };

  return (
    <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4 hover:border-indigo-300 transition-all">
      <div className="flex items-start justify-between gap-3 mb-3">
        <div className="flex items-center gap-2.5">
          <div className="p-2 bg-indigo-50 text-indigo-600 rounded-lg">
            <FileText className="w-5 h-5" />
          </div>
          <div>
            <h4 className="text-sm font-semibold text-slate-900">
              {invoice.invoice_number ? `Invoice #${invoice.invoice_number}` : 'Invoice Record'}
            </h4>
            <p className="text-xs text-slate-500">{invoice.vendor_name || 'Vendor not specified'}</p>
          </div>
        </div>
        <span
          className={`text-xs px-2.5 py-1 rounded-full font-medium border ${statusColor(
            invoice.reconciliation_status
          )}`}
        >
          {invoice.reconciliation_status || 'PENDING_MATCH'}
        </span>
      </div>

      <div className="grid grid-cols-2 gap-2 text-xs text-slate-600 mb-3 bg-slate-50 p-2.5 rounded-lg border border-slate-100">
        <div className="flex items-center gap-1.5">
          <DollarSign className="w-3.5 h-3.5 text-slate-400" />
          <span className="font-semibold text-slate-800">
            {invoice.currency || 'INR'} {invoice.total_amount ? Number(invoice.total_amount).toLocaleString() : '0.00'}
          </span>
        </div>
        <div className="flex items-center gap-1.5">
          <Calendar className="w-3.5 h-3.5 text-slate-400" />
          <span>{invoice.invoice_date || 'No Date'}</span>
        </div>
        {invoice.line_items_count !== undefined && (
          <div className="flex items-center gap-1.5 col-span-2">
            <Tag className="w-3.5 h-3.5 text-slate-400" />
            <span>{invoice.line_items_count} line items extracted</span>
          </div>
        )}
      </div>

      {onInvestigate && (
        <button
          onClick={() => onInvestigate(invoice.document_id)}
          className="w-full flex items-center justify-center gap-1.5 px-3 py-1.5 text-xs font-medium text-indigo-600 bg-indigo-50 hover:bg-indigo-100 rounded-lg transition-colors"
        >
          <span>Open in Investigation Workspace</span>
          <ArrowUpRight className="w-3.5 h-3.5" />
        </button>
      )}
    </div>
  );
};
