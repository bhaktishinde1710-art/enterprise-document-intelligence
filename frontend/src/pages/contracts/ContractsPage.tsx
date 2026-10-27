import React, { useState } from 'react';
import {
  FileCheck2,
  Calendar,
  AlertCircle,
  Clock,
  Shield,
  Search,
} from 'lucide-react';
import { Card } from '../../components/common/Card';
import { Badge } from '../../components/common/Badge';
import { EmptyState } from '../../components/common/EmptyState';

export const ContractsPage: React.FC = () => {
  const [contracts, setContracts] = useState<any[]>([]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900">Contract Intelligence</h1>
        <p className="text-xs text-slate-500 mt-1">
          Automated extraction of counterparties, key clauses, termination provisions, and renewal milestones.
        </p>
      </div>

      {/* Expiry Tracking Alert Box */}
      <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-start space-x-3 shadow-sm">
        <Clock className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
        <div>
          <span className="font-semibold text-sm">Automated Renewal & Expiry Tracking</span>
          <p className="text-xs text-amber-700 mt-0.5">
            The platform proactively monitors upcoming contract expiration and notice windows (30-day, 15-day, 7-day alerts).
            <span className="italic block mt-1 text-[11px] text-amber-600">
              Note: This intelligence system highlights clauses for review and does not provide legal advice or definitive legal conclusions.
            </span>
          </p>
        </div>
      </div>

      {contracts.length === 0 ? (
        <EmptyState
          icon={<FileCheck2 className="w-8 h-8 text-slate-400" />}
          title="No Legal Contracts Indexed"
          description="Contracts uploaded to the platform will be automatically recognized, counterparty entities extracted, and governing law clauses categorized here."
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* Contracts list */}
        </div>
      )}
    </div>
  );
};
