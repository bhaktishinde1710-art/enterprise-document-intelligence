import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Users2,
  Building,
  CheckCircle2,
  AlertTriangle,
  Search,
  Plus,
  RefreshCw,
  ExternalLink,
  ShieldCheck,
  HelpCircle,
  X,
  FileText,
  DollarSign,
  Info,
} from 'lucide-react';
import { apService } from '../../services/apService';
import { Vendor } from '../../types/ap';
import { Card } from '../../components/common/Card';
import { Button } from '../../components/common/Button';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';
import { EmptyState } from '../../components/common/EmptyState';

export const SuppliersPage: React.FC = () => {
  const navigate = useNavigate();

  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [totalCount, setTotalCount] = useState<number>(0);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [selectedVendor, setSelectedVendor] = useState<Vendor | null>(null);

  const fetchVendors = async () => {
    setIsLoading(true);
    try {
      const res = await apService.getVendors(0, 100);
      setVendors(res.items);
      setTotalCount(res.total);
    } catch {
      setVendors([]);
      setTotalCount(0);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchVendors();
  }, []);

  const filteredVendors = vendors.filter((v) => {
    // Status filter
    if (statusFilter === 'ACTIVE' && !v.is_active) return false;
    if (statusFilter === 'INACTIVE' && v.is_active) return false;

    // Search query
    if (!searchQuery.trim()) return true;
    const q = searchQuery.toLowerCase();
    return (
      v.name.toLowerCase().includes(q) ||
      v.vendor_code.toLowerCase().includes(q) ||
      (v.tax_id && v.tax_id.toLowerCase().includes(q))
    );
  });

  return (
    <div className="space-y-6 pb-12">
      {/* 1. Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <h1 className="text-xl font-bold text-slate-900 tracking-tight">Suppliers</h1>
          <p className="text-xs text-slate-500 mt-1">
            Supplier directory, verified tax credentials, commercial payment terms, and historical reliability.
          </p>
        </div>

        <div className="flex items-center space-x-2.5 shrink-0">
          <Button
            variant="outline"
            size="sm"
            onClick={fetchVendors}
            leftIcon={<RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />}
            disabled={isLoading}
          >
            Refresh
          </Button>
          <Button
            variant="primary"
            size="sm"
            onClick={() => navigate('/accounts-payable')}
            leftIcon={<Building className="w-3.5 h-3.5" />}
          >
            AP Reconciliation
          </Button>
        </div>
      </div>

      {/* 2. Search & Filters */}
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-2xs flex flex-col md:flex-row gap-3 items-center justify-between">
        <div className="relative w-full md:w-80">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            placeholder="Search suppliers by name, code, or tax ID..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-1 focus:ring-brand-500 focus:bg-white"
          />
        </div>

        <div className="flex items-center space-x-3 w-full md:w-auto justify-between md:justify-end">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="text-xs border border-slate-200 rounded-lg px-2.5 py-1.5 bg-slate-50 text-slate-700 focus:bg-white"
          >
            <option value="ALL">All Statuses</option>
            <option value="ACTIVE">Active Suppliers</option>
            <option value="INACTIVE">Inactive</option>
          </select>

          <span className="text-xs text-slate-500 font-medium">
            Showing {filteredVendors.length} of {totalCount} suppliers
          </span>
        </div>
      </div>

      {/* 3. Suppliers Table */}
      {isLoading ? (
        <div className="bg-white rounded-xl border border-slate-200 p-16 text-center flex flex-col items-center justify-center">
          <LoadingSpinner size="md" />
          <p className="text-xs text-slate-500 font-medium mt-3">Loading supplier profiles...</p>
        </div>
      ) : filteredVendors.length === 0 ? (
        <EmptyState
          icon={<Users2 className="w-8 h-8 text-slate-300" />}
          title="No Suppliers Found"
          description={
            searchQuery || statusFilter !== 'ALL'
              ? 'No suppliers match your search or filter criteria. Try clearing filters.'
              : 'No suppliers registered in the database yet.'
          }
        />
      ) : (
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-2xs">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50/80 text-[11px] font-bold uppercase tracking-wider text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="py-3 px-4">Vendor Code</th>
                  <th className="py-3 px-4">Supplier Name</th>
                  <th className="py-3 px-4">Tax / GSTIN ID</th>
                  <th className="py-3 px-4">Currency</th>
                  <th className="py-3 px-4">Payment Terms</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 font-normal">
                {filteredVendors.map((vendor) => (
                  <tr
                    key={vendor.id}
                    onClick={() => setSelectedVendor(vendor)}
                    className="hover:bg-slate-50/70 cursor-pointer transition-colors"
                  >
                    <td className="py-3.5 px-4 font-mono font-bold text-slate-900">
                      {vendor.vendor_code}
                    </td>

                    <td className="py-3.5 px-4">
                      <div className="flex flex-col">
                        <span className="font-semibold text-slate-900">{vendor.name}</span>
                        {vendor.contact_email && (
                          <span className="text-[11px] text-slate-400 font-normal">{vendor.contact_email}</span>
                        )}
                      </div>
                    </td>

                    <td className="py-3.5 px-4 font-mono text-slate-600">{vendor.tax_id || 'N/A'}</td>

                    <td className="py-3.5 px-4 font-mono font-semibold text-slate-800">{vendor.currency}</td>

                    <td className="py-3.5 px-4 font-medium text-slate-700">{vendor.payment_terms || 'NET 30'}</td>

                    <td className="py-3.5 px-4">
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                          vendor.is_active
                            ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                            : 'bg-slate-100 text-slate-600 border border-slate-200'
                        }`}
                      >
                        {vendor.is_active ? 'ACTIVE' : 'INACTIVE'}
                      </span>
                    </td>

                    <td className="py-3.5 px-4 text-right">
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedVendor(vendor);
                        }}
                        className="px-2.5 py-1 rounded text-xs font-medium text-brand-600 hover:bg-brand-50 transition-colors"
                      >
                        Inspect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 4. Supplier Profile Details Modal */}
      {selectedVendor && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-2xs z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-xl border border-slate-200 max-w-lg w-full p-6 space-y-5">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 font-mono">
                  {selectedVendor.vendor_code}
                </span>
                <h3 className="text-sm font-bold text-slate-900">{selectedVendor.name}</h3>
              </div>
              <button
                onClick={() => setSelectedVendor(null)}
                className="p-1 rounded-md text-slate-400 hover:text-slate-600 hover:bg-slate-100"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Verified Facts & Master Data */}
            <div className="space-y-3 text-xs">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">
                Verified Master Record
              </span>
              <div className="grid grid-cols-2 gap-3 p-3.5 bg-slate-50 rounded-lg border border-slate-100">
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Tax ID / GSTIN</span>
                  <span className="font-mono font-medium text-slate-900">{selectedVendor.tax_id || 'N/A'}</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Payment Terms</span>
                  <span className="font-medium text-slate-900">{selectedVendor.payment_terms || 'NET 30'}</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Currency</span>
                  <span className="font-mono font-medium text-slate-900">{selectedVendor.currency}</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-semibold">Contact Email</span>
                  <span className="font-medium text-slate-900 truncate block">{selectedVendor.contact_email || '—'}</span>
                </div>
              </div>
            </div>

            {/* Diagnostic Assessment Section (Distinguished from facts) */}
            <div className="space-y-2 text-xs">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">
                AI Diagnostic Assessment
              </span>
              <div className="p-3 bg-blue-50/60 border border-blue-100 rounded-lg space-y-1">
                <div className="flex items-center space-x-1.5 text-blue-900 font-semibold text-xs">
                  <ShieldCheck className="w-3.5 h-3.5 text-blue-600" />
                  <span>Continuous Discrepancy Monitoring Active</span>
                </div>
                <p className="text-[11px] text-blue-800 leading-relaxed">
                  The Supplier Intelligence Agent cross-checks invoice consistency against historical rates. Diagnostic signals reflect transaction variance and are not proof of bad faith.
                </p>
              </div>
            </div>

            <div className="pt-2 flex items-center justify-between border-t border-slate-100">
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setSelectedVendor(null);
                  navigate('/investigations');
                }}
              >
                Search Cases for Vendor
              </Button>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setSelectedVendor(null)}
              >
                Close
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default SuppliersPage;
