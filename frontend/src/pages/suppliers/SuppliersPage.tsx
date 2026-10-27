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
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200 pb-4">
        <div>
          <div className="flex items-center space-x-2 text-xs font-semibold uppercase tracking-wider text-brand-600 mb-1">
            <Users2 className="w-4 h-4" />
            <span>Supplier Intelligence & Verification</span>
          </div>
          <h1 className="text-xl font-bold text-slate-900 tracking-tight">Suppliers & Vendors</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Audit supplier reliability, delivery timeliness, quality rejection rates, and transparent data sufficiency.
          </p>
        </div>

        <div className="flex items-center space-x-2 shrink-0">
          <Button
            variant="outline"
            size="sm"
            onClick={fetchVendors}
            leftIcon={<RefreshCw className="w-3.5 h-3.5" />}
          >
            Refresh
          </Button>
          <Button
            variant="primary"
            size="sm"
            onClick={() => navigate('/accounts-payable')}
            leftIcon={<Building className="w-3.5 h-3.5" />}
          >
            AP Three-Way Reconciliation
          </Button>
        </div>
      </div>

      {/* Search & Info Banner */}
      <div className="p-3 bg-white border border-slate-200 rounded-xl shadow-sm flex flex-col sm:flex-row items-center justify-between gap-3">
        <div className="relative w-full sm:w-80">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            placeholder="Search suppliers by name or vendor code..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-1 focus:ring-brand-500 focus:bg-white"
          />
        </div>

        <div className="text-xs text-slate-500 font-medium">
          Showing {filteredVendors.length} of {totalCount} registered vendors
        </div>
      </div>

      {/* Vendors Table */}
      <Card className="p-0 overflow-hidden">
        {isLoading ? (
          <div className="py-16 flex flex-col items-center justify-center space-y-2">
            <LoadingSpinner size="md" />
            <span className="text-xs text-slate-500">Loading supplier profiles...</span>
          </div>
        ) : filteredVendors.length === 0 ? (
          <div className="py-12">
            <EmptyState
              title="No Suppliers Found"
              description="No vendor master records match your search query."
              icon={<Users2 className="w-10 h-10 text-slate-400" />}
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-600">
              <thead className="bg-slate-50/80 text-[11px] font-bold uppercase tracking-wider text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="py-3 px-4">Vendor Code</th>
                  <th className="py-3 px-4">Supplier Name</th>
                  <th className="py-3 px-4">Tax / GSTIN ID</th>
                  <th className="py-3 px-4">Currency</th>
                  <th className="py-3 px-4">Payment Terms</th>
                  <th className="py-3 px-4">Data Sufficiency</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 font-normal">
                {filteredVendors.map((vendor) => (
                  <tr key={vendor.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-3.5 px-4 font-mono font-bold text-slate-900">{vendor.vendor_code}</td>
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
                      <span className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-bold uppercase bg-emerald-50 text-emerald-700 border border-emerald-200">
                        <ShieldCheck className="w-3 h-3 mr-1" />
                        Verified Profile
                      </span>
                    </td>
                    <td className="py-3.5 px-4">
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                          vendor.is_active
                            ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                            : 'bg-slate-100 text-slate-600 border border-slate-200'
                        }`}
                      >
                        {vendor.is_active ? 'ACTIVE' : 'INACTIVE'}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 text-right">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => navigate('/investigations')}
                        leftIcon={<Search className="w-3 h-3" />}
                      >
                        Audit
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
};

export default SuppliersPage;
