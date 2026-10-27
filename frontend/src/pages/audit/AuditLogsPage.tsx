import React, { useState, useEffect } from 'react';
import {
  Shield,
  Filter,
  Search,
  Clock,
  User,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Activity,
  RefreshCw,
  Eye,
  X,
  FileText,
  Calendar,
} from 'lucide-react';
import { Card } from '../../components/common/Card';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { EmptyState } from '../../components/common/EmptyState';
import { auditService } from '../../services/auditService';
import {
  AuditLogItem,
  AuditLogSummaryResponse,
} from '../../types/audit';

export const AuditLogsPage: React.FC = () => {
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [summary, setSummary] = useState<AuditLogSummaryResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [total, setTotal] = useState<number>(0);
  const [page, setPage] = useState<number>(1);
  const [pageSize] = useState<number>(25);
  const [totalPages, setTotalPages] = useState<number>(1);

  // Filters
  const [searchTerm, setSearchTerm] = useState<string>('');
  const [actionFilter, setActionFilter] = useState<string>('ALL');
  const [outcomeFilter, setOutcomeFilter] = useState<string>('ALL');
  const [resourceTypeFilter, setResourceTypeFilter] = useState<string>('ALL');
  const [dateFrom, setDateFrom] = useState<string>('');
  const [dateTo, setDateTo] = useState<string>('');

  // Selected Log for Modal
  const [selectedLog, setSelectedLog] = useState<AuditLogItem | null>(null);

  const fetchLogs = async () => {
    try {
      setLoading(true);
      const [listRes, sumRes] = await Promise.all([
        auditService.getAuditLogs({
          page,
          page_size: pageSize,
          search: searchTerm.trim() || undefined,
          action: actionFilter !== 'ALL' ? actionFilter : undefined,
          outcome: outcomeFilter !== 'ALL' ? outcomeFilter : undefined,
          resource_type: resourceTypeFilter !== 'ALL' ? resourceTypeFilter : undefined,
          date_from: dateFrom ? new Date(dateFrom).toISOString() : undefined,
          date_to: dateTo ? new Date(dateTo).toISOString() : undefined,
        }),
        auditService.getSummary(),
      ]);

      setLogs(listRes.items || []);
      setTotal(listRes.total);
      setTotalPages(listRes.total_pages || 1);
      setSummary(sumRes);
    } catch (err) {
      console.error('Failed to fetch audit logs:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLogs();
  }, [page, actionFilter, outcomeFilter, resourceTypeFilter]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    fetchLogs();
  };

  const handleClearFilters = () => {
    setSearchTerm('');
    setActionFilter('ALL');
    setOutcomeFilter('ALL');
    setResourceTypeFilter('ALL');
    setDateFrom('');
    setDateTo('');
    setPage(1);
  };

  const formatTimestamp = (iso: string) => {
    try {
      const d = new Date(iso);
      return d.toLocaleString(undefined, {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
      });
    } catch {
      return iso;
    }
  };

  const getOutcomeBadge = (outcome: string) => {
    switch (outcome.toUpperCase()) {
      case 'SUCCESS':
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
            <CheckCircle2 className="w-3 h-3 mr-1" />
            SUCCESS
          </span>
        );
      case 'FAILURE':
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold bg-rose-50 text-rose-700 border border-rose-200">
            <XCircle className="w-3 h-3 mr-1" />
            FAILURE
          </span>
        );
      case 'DENIED':
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold bg-amber-50 text-amber-700 border border-amber-200">
            <AlertTriangle className="w-3 h-3 mr-1" />
            DENIED
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold bg-slate-100 text-slate-700 border border-slate-200">
            {outcome}
          </span>
        );
    }
  };

  const parseDetailsJson = (detailsStr?: string | null) => {
    if (!detailsStr) return null;
    try {
      return JSON.parse(detailsStr);
    } catch {
      return detailsStr;
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2">
            <h1 className="text-xl font-bold text-slate-900">Immutable Audit Trail & Compliance</h1>
            <Badge variant="role">AUDIT & ADMIN</Badge>
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Tamper-evident activity stream recording authentication, document lifecycles, OCR, human corrections, and administrative configurations.
          </p>
        </div>

        <Button
          variant="outline"
          size="sm"
          onClick={fetchLogs}
          leftIcon={<RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />}
        >
          Refresh Stream
        </Button>
      </div>

      {/* Summary KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="p-4 rounded-xl border border-slate-200 bg-white shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between text-slate-600">
            <span className="text-xs font-semibold uppercase tracking-wider">Total Recorded Events</span>
            <Shield className="w-4 h-4 text-brand-500" />
          </div>
          <div className="mt-2">
            <span className="text-2xl font-bold text-slate-900">{summary?.total_events ?? total}</span>
            <p className="text-[10px] text-slate-500 mt-0.5">Append-only compliance log</p>
          </div>
        </div>

        <div className="p-4 rounded-xl border border-emerald-200 bg-emerald-50/50 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between text-emerald-700">
            <span className="text-xs font-semibold uppercase tracking-wider">Successful Actions</span>
            <CheckCircle2 className="w-4 h-4" />
          </div>
          <div className="mt-2">
            <span className="text-2xl font-bold text-emerald-900">
              {summary?.outcomes?.['SUCCESS'] ?? 0}
            </span>
            <p className="text-[10px] text-emerald-600 mt-0.5">Authorized operations</p>
          </div>
        </div>

        <div className="p-4 rounded-xl border border-rose-200 bg-rose-50/50 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between text-rose-700">
            <span className="text-xs font-semibold uppercase tracking-wider">Failures & Denied</span>
            <AlertTriangle className="w-4 h-4" />
          </div>
          <div className="mt-2">
            <span className="text-2xl font-bold text-rose-900">
              {summary?.recent_failures ?? 0}
            </span>
            <p className="text-[10px] text-rose-600 mt-0.5">Security alerts & failed logins</p>
          </div>
        </div>

        <div className="p-4 rounded-xl border border-blue-200 bg-blue-50/50 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between text-blue-700">
            <span className="text-xs font-semibold uppercase tracking-wider">Top Event Type</span>
            <Activity className="w-4 h-4" />
          </div>
          <div className="mt-2">
            <span className="text-sm font-bold text-blue-900 truncate block">
              {summary?.top_actions?.[0]?.action || 'None'}
            </span>
            <p className="text-[10px] text-blue-600 mt-0.5">
              {summary?.top_actions?.[0]?.count ? `${summary.top_actions[0].count} events` : 'No events'}
            </p>
          </div>
        </div>
      </div>

      {/* Filter Toolbar */}
      <Card>
        <form onSubmit={handleSearchSubmit} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            {/* Search Input */}
            <div className="relative">
              <Search className="w-3.5 h-3.5 absolute left-3 top-2.5 text-slate-400" />
              <input
                type="text"
                placeholder="Search action, resource, metadata..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="w-full pl-9 pr-3 py-1.5 text-xs rounded-lg border border-slate-300 focus:outline-none focus:ring-1 focus:ring-brand-500"
              />
            </div>

            {/* Action Filter */}
            <div>
              <select
                value={actionFilter}
                onChange={(e) => {
                  setActionFilter(e.target.value);
                  setPage(1);
                }}
                className="w-full px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 bg-white text-slate-700 focus:outline-none focus:ring-1 focus:ring-brand-500"
              >
                <option value="ALL">All Event Actions</option>
                <option value="USER_LOGIN">USER_LOGIN</option>
                <option value="USER_LOGIN_FAILED">USER_LOGIN_FAILED</option>
                <option value="USER_LOGOUT">USER_LOGOUT</option>
                <option value="DOCUMENT_UPLOADED">DOCUMENT_UPLOADED</option>
                <option value="DOCUMENT_DELETED">DOCUMENT_DELETED</option>
                <option value="OCR_COMPLETED">OCR_COMPLETED</option>
                <option value="PII_DETECTION_RUN">PII_DETECTION_RUN</option>
                <option value="REVIEW_CORRECTION_SUBMITTED">REVIEW_CORRECTION_SUBMITTED</option>
                <option value="REVIEW_APPROVED">REVIEW_APPROVED</option>
                <option value="REVIEW_REJECTED">REVIEW_REJECTED</option>
                <option value="DEADLINE_COMPLETED">DEADLINE_COMPLETED</option>
                <option value="SEARCH_QUERY_EXECUTED">SEARCH_QUERY_EXECUTED</option>
                <option value="SYSTEM_CONFIGURATION_UPDATED">SYSTEM_CONFIGURATION_UPDATED</option>
              </select>
            </div>

            {/* Outcome Filter */}
            <div>
              <select
                value={outcomeFilter}
                onChange={(e) => {
                  setOutcomeFilter(e.target.value);
                  setPage(1);
                }}
                className="w-full px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 bg-white text-slate-700 focus:outline-none focus:ring-1 focus:ring-brand-500"
              >
                <option value="ALL">All Outcomes</option>
                <option value="SUCCESS">SUCCESS</option>
                <option value="FAILURE">FAILURE</option>
                <option value="DENIED">DENIED</option>
                <option value="ERROR">ERROR</option>
              </select>
            </div>

            {/* Resource Type Filter */}
            <div>
              <select
                value={resourceTypeFilter}
                onChange={(e) => {
                  setResourceTypeFilter(e.target.value);
                  setPage(1);
                }}
                className="w-full px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 bg-white text-slate-700 focus:outline-none focus:ring-1 focus:ring-brand-500"
              >
                <option value="ALL">All Resource Types</option>
                <option value="document">Document</option>
                <option value="USER">User / Auth</option>
                <option value="review_queue">Review Queue</option>
                <option value="document_field">Field Corrections</option>
                <option value="search">Search</option>
                <option value="system_settings">System Settings</option>
              </select>
            </div>

            {/* Action Buttons */}
            <div className="flex items-center space-x-2">
              <Button type="submit" variant="primary" size="sm" className="w-full">
                Apply Search
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleClearFilters}
                className="shrink-0"
              >
                Clear
              </Button>
            </div>
          </div>
        </form>
      </Card>

      {/* Audit Logs Table */}
      {loading ? (
        <Card>
          <div className="py-12 flex flex-col items-center justify-center text-slate-400">
            <RefreshCw className="w-6 h-6 animate-spin mb-2" />
            <p className="text-xs">Loading compliance audit stream...</p>
          </div>
        </Card>
      ) : logs.length === 0 ? (
        <EmptyState
          icon={<Shield className="w-8 h-8 text-slate-400" />}
          title="No Audit Logs Found"
          description="No activity matches your active search and filter criteria."
        />
      ) : (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 font-semibold border-b border-slate-200">
                <tr>
                  <th className="py-3 px-4">Timestamp</th>
                  <th className="py-3 px-4">Action</th>
                  <th className="py-3 px-4">Outcome</th>
                  <th className="py-3 px-4">Actor</th>
                  <th className="py-3 px-4">Resource</th>
                  <th className="py-3 px-4">Correlation ID</th>
                  <th className="py-3 px-4 text-right">Payload</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {logs.map((item) => (
                  <tr key={item.id} className="hover:bg-slate-50/70 transition-colors">
                    {/* Timestamp */}
                    <td className="py-3 px-4 whitespace-nowrap text-slate-600 font-mono text-[11px]">
                      {formatTimestamp(item.timestamp)}
                    </td>

                    {/* Action */}
                    <td className="py-3 px-4">
                      <span className="font-semibold text-slate-900 bg-slate-100 px-2 py-0.5 rounded border border-slate-200 font-mono text-[11px]">
                        {item.action}
                      </span>
                    </td>

                    {/* Outcome */}
                    <td className="py-3 px-4 whitespace-nowrap">
                      {getOutcomeBadge(item.outcome)}
                    </td>

                    {/* Actor */}
                    <td className="py-3 px-4 whitespace-nowrap">
                      <div className="flex items-center space-x-1.5">
                        <User className="w-3.5 h-3.5 text-slate-400" />
                        <span className="font-medium text-slate-800">
                          {item.actor_username || (item.user_id ? `User #${item.user_id}` : 'System')}
                        </span>
                      </div>
                    </td>

                    {/* Resource */}
                    <td className="py-3 px-4">
                      <div className="font-medium text-slate-800">{item.resource_type}</div>
                      {item.resource_id && (
                        <div className="text-[10px] text-slate-500 font-mono truncate max-w-[150px]">
                          {item.resource_id}
                        </div>
                      )}
                    </td>

                    {/* Correlation ID */}
                    <td className="py-3 px-4 whitespace-nowrap">
                      {item.correlation_id ? (
                        <span className="text-[10px] font-mono bg-blue-50 text-blue-700 px-1.5 py-0.5 rounded border border-blue-200">
                          {item.correlation_id}
                        </span>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>

                    {/* Action View */}
                    <td className="py-3 px-4 text-right whitespace-nowrap">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => setSelectedLog(item)}
                        className="text-xs px-2 py-1 text-slate-600 hover:text-slate-900"
                        leftIcon={<Eye className="w-3 h-3" />}
                      >
                        Inspect
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          <div className="px-4 py-3 border-t border-slate-200 flex items-center justify-between text-xs text-slate-500">
            <div>
              Showing <span className="font-semibold text-slate-700">{(page - 1) * pageSize + 1}</span> to{' '}
              <span className="font-semibold text-slate-700">
                {Math.min(page * pageSize, total)}
              </span>{' '}
              of <span className="font-semibold text-slate-700">{total}</span> events
            </div>

            <div className="flex items-center space-x-2">
              <Button
                variant="outline"
                size="sm"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                Previous
              </Button>
              <span className="px-2 text-xs font-semibold text-slate-700">
                Page {page} of {totalPages}
              </span>
              <Button
                variant="outline"
                size="sm"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </Button>
            </div>
          </div>
        </Card>
      )}

      {/* Details Inspector Modal */}
      {selectedLog && (
        <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-2xl w-full shadow-2xl border border-slate-200 overflow-hidden animate-in fade-in zoom-in-95 duration-150">
            {/* Modal Header */}
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between bg-slate-50">
              <div className="flex items-center space-x-2.5">
                <Shield className="w-5 h-5 text-brand-600" />
                <div>
                  <h3 className="text-sm font-bold text-slate-900">Audit Event Inspector</h3>
                  <p className="text-[11px] text-slate-500">Log Entry #{selectedLog.id}</p>
                </div>
              </div>
              <button
                onClick={() => setSelectedLog(null)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-200/50"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Modal Content */}
            <div className="p-6 space-y-4 max-h-[75vh] overflow-y-auto text-xs">
              <div className="grid grid-cols-2 gap-3 bg-slate-50 p-3.5 rounded-xl border border-slate-200">
                <div>
                  <span className="text-[10px] uppercase font-bold text-slate-400">Action</span>
                  <p className="font-semibold text-slate-800 font-mono mt-0.5">{selectedLog.action}</p>
                </div>
                <div>
                  <span className="text-[10px] uppercase font-bold text-slate-400">Outcome</span>
                  <div className="mt-0.5">{getOutcomeBadge(selectedLog.outcome)}</div>
                </div>
                <div>
                  <span className="text-[10px] uppercase font-bold text-slate-400">Actor</span>
                  <p className="font-medium text-slate-800 mt-0.5">
                    {selectedLog.actor_username || `User #${selectedLog.user_id}`}
                  </p>
                </div>
                <div>
                  <span className="text-[10px] uppercase font-bold text-slate-400">Resource</span>
                  <p className="font-medium text-slate-800 mt-0.5">
                    {selectedLog.resource_type} ({selectedLog.resource_id || 'N/A'})
                  </p>
                </div>
                <div>
                  <span className="text-[10px] uppercase font-bold text-slate-400">IP Address</span>
                  <p className="font-mono text-slate-600 mt-0.5">{selectedLog.ip_address || 'Internal'}</p>
                </div>
                <div>
                  <span className="text-[10px] uppercase font-bold text-slate-400">Correlation ID</span>
                  <p className="font-mono text-slate-600 mt-0.5">{selectedLog.correlation_id || 'None'}</p>
                </div>
              </div>

              {/* Sanitized Metadata Payload */}
              <div>
                <span className="text-[11px] font-semibold text-slate-700 block mb-1.5">
                  Safe Event Payload & Before/After Metadata:
                </span>
                <pre className="bg-slate-900 text-slate-100 p-4 rounded-xl font-mono text-[11px] overflow-x-auto leading-relaxed border border-slate-800">
                  {JSON.stringify(parseDetailsJson(selectedLog.details), null, 2) || '{}'}
                </pre>
              </div>
            </div>

            {/* Modal Footer */}
            <div className="px-6 py-3 border-t border-slate-200 bg-slate-50 flex justify-end">
              <Button variant="outline" size="sm" onClick={() => setSelectedLog(null)}>
                Close Inspector
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
