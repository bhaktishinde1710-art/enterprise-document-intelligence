import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  CheckSquare,
  AlertTriangle,
  Clock,
  CheckCircle,
  XCircle,
  Eye,
  Search,
  RefreshCw,
  UserCheck,
  ShieldAlert,
  SlidersHorizontal,
  ArrowRight,
  Database,
} from 'lucide-react';
import { Card } from '../../components/common/Card';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { EmptyState } from '../../components/common/EmptyState';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';
import { formatDate } from '../../utils/formatters';
import reviewService from '../../services/reviewService';
import {
  ReviewQueueItem,
  ReviewQueueStats,
  ReviewPriority,
  ReviewStatus,
} from '../../types/review';
import { useAuth } from '../../context/AuthContext';

export const ReviewQueuePage: React.FC = () => {
  const navigate = useNavigate();
  const { user } = useAuth();

  const [reviews, setReviews] = useState<ReviewQueueItem[]>([]);
  const [stats, setStats] = useState<ReviewQueueStats | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [priorityFilter, setPriorityFilter] = useState<string>('ALL');
  const [docTypeFilter, setDocTypeFilter] = useState<string>('ALL');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [page, setPage] = useState<number>(1);
  const [totalPages, setTotalPages] = useState<number>(1);
  const [totalCount, setTotalCount] = useState<number>(0);

  const fetchData = useCallback(async () => {
    try {
      setError(null);
      const [listRes, statsRes] = await Promise.all([
        reviewService.getReviews({
          page,
          page_size: 15,
          status: statusFilter,
          priority: priorityFilter,
          document_type: docTypeFilter,
          search: searchQuery.trim() || undefined,
        }),
        reviewService.getReviewStats(),
      ]);

      setReviews(listRes.items);
      setTotalPages(listRes.total_pages);
      setTotalCount(listRes.total);
      setStats(statsRes);
    } catch (err: any) {
      console.error('Failed to load review queue data:', err);
      setError(err?.response?.data?.detail || err?.response?.data?.error?.message || 'Failed to load review queue.');
    } finally {
      setLoading(false);
      setIsRefreshing(false);
    }
  }, [page, statusFilter, priorityFilter, docTypeFilter, searchQuery]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const handleRefresh = () => {
    setIsRefreshing(true);
    fetchData();
  };

  const handleSelfAssign = async (e: React.MouseEvent, reviewId: number) => {
    e.stopPropagation();
    try {
      await reviewService.assignReview(reviewId, { self_assign: true });
      fetchData();
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Failed to assign review.');
    }
  };

  const getPriorityBadgeClass = (priority: ReviewPriority) => {
    switch (priority) {
      case 'CRITICAL':
        return 'bg-red-100 text-red-800 border-red-300';
      case 'HIGH':
        return 'bg-amber-100 text-amber-800 border-amber-300';
      case 'MEDIUM':
        return 'bg-blue-100 text-blue-800 border-blue-300';
      case 'LOW':
      default:
        return 'bg-slate-100 text-slate-700 border-slate-300';
    }
  };

  const getDocTypeBadgeClass = (type: string) => {
    switch (type.toLowerCase()) {
      case 'invoice':
        return 'bg-emerald-50 text-emerald-700 border-emerald-200';
      case 'contract':
        return 'bg-purple-50 text-purple-700 border-purple-200';
      case 'form':
        return 'bg-sky-50 text-sky-700 border-sky-200';
      default:
        return 'bg-slate-50 text-slate-700 border-slate-200';
    }
  };

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2">
            <h1 className="text-xl font-bold text-slate-900">Human-in-the-Loop Review Queue</h1>
            <Badge variant="role">REVIEWER</Badge>
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Unified human verification workflow for invoices, contracts, and forms flagged by confidence or validation rules.
          </p>
        </div>
        <div className="flex items-center space-x-2">
          <Button
            variant="outline"
            size="sm"
            onClick={handleRefresh}
            isLoading={isRefreshing}
            leftIcon={<RefreshCw className={`w-3.5 h-3.5 ${isRefreshing ? 'animate-spin' : ''}`} />}
          >
            Refresh Queue
          </Button>
        </div>
      </div>

      {/* KPI Stats Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-3">
        <div className="bg-white p-3.5 rounded-xl border border-slate-200 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-semibold text-slate-500 uppercase">Pending</span>
            <Clock className="w-4 h-4 text-amber-500" />
          </div>
          <p className="text-xl font-bold text-amber-600 mt-1">{stats?.pending_count ?? 0}</p>
          <span className="text-[10px] text-slate-400">Awaiting assignment</span>
        </div>

        <div className="bg-white p-3.5 rounded-xl border border-slate-200 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-semibold text-slate-500 uppercase">In Review</span>
            <AlertTriangle className="w-4 h-4 text-blue-500" />
          </div>
          <p className="text-xl font-bold text-blue-600 mt-1">{stats?.in_review_count ?? 0}</p>
          <span className="text-[10px] text-slate-400">Active human triage</span>
        </div>

        <div className="bg-white p-3.5 rounded-xl border border-slate-200 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-semibold text-slate-500 uppercase">Critical Priority</span>
            <ShieldAlert className="w-4 h-4 text-red-500" />
          </div>
          <p className="text-xl font-bold text-red-600 mt-1">{stats?.critical_priority_count ?? 0}</p>
          <span className="text-[10px] text-slate-400">High financial / legal risk</span>
        </div>

        <div className="bg-white p-3.5 rounded-xl border border-slate-200 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-semibold text-slate-500 uppercase">Approved</span>
            <CheckCircle className="w-4 h-4 text-emerald-500" />
          </div>
          <p className="text-xl font-bold text-emerald-600 mt-1">{stats?.approved_count ?? 0}</p>
          <span className="text-[10px] text-slate-400">Resolved & verified</span>
        </div>

        <div className="bg-white p-3.5 rounded-xl border border-slate-200 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-semibold text-slate-500 uppercase">Rejected</span>
            <XCircle className="w-4 h-4 text-rose-500" />
          </div>
          <p className="text-xl font-bold text-rose-600 mt-1">{stats?.rejected_count ?? 0}</p>
          <span className="text-[10px] text-slate-400">Policy violations</span>
        </div>

        <div className="bg-white p-3.5 rounded-xl border border-slate-200 shadow-xs">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-semibold text-slate-500 uppercase">Corrections Pool</span>
            <Database className="w-4 h-4 text-indigo-500" />
          </div>
          <p className="text-xl font-bold text-indigo-600 mt-1">{stats?.corrections_count ?? 0}</p>
          <span className="text-[10px] text-slate-400">ML fine-tuning dataset</span>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-xs space-y-3">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="relative flex-1">
            <Search className="w-4 h-4 absolute left-3 top-2.5 text-slate-400" />
            <input
              type="text"
              placeholder="Search by filename, reason, or document ID..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-brand-500 focus:bg-white"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Status Filter */}
            <div className="flex items-center space-x-1 text-xs">
              <span className="text-slate-400 font-medium">Status:</span>
              <select
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setPage(1);
                }}
                className="bg-slate-50 border border-slate-200 rounded-lg px-2 py-1 text-xs text-slate-700 focus:outline-none focus:ring-1 focus:ring-brand-500"
              >
                <option value="ALL">All Statuses</option>
                <option value="PENDING">Pending</option>
                <option value="IN_REVIEW">In Review</option>
                <option value="APPROVED">Approved</option>
                <option value="REJECTED">Rejected</option>
              </select>
            </div>

            {/* Priority Filter */}
            <div className="flex items-center space-x-1 text-xs">
              <span className="text-slate-400 font-medium">Priority:</span>
              <select
                value={priorityFilter}
                onChange={(e) => {
                  setPriorityFilter(e.target.value);
                  setPage(1);
                }}
                className="bg-slate-50 border border-slate-200 rounded-lg px-2 py-1 text-xs text-slate-700 focus:outline-none focus:ring-1 focus:ring-brand-500"
              >
                <option value="ALL">All Priorities</option>
                <option value="CRITICAL">Critical</option>
                <option value="HIGH">High</option>
                <option value="MEDIUM">Medium</option>
                <option value="LOW">Low</option>
              </select>
            </div>

            {/* Document Type Filter */}
            <div className="flex items-center space-x-1 text-xs">
              <span className="text-slate-400 font-medium">Doc Type:</span>
              <select
                value={docTypeFilter}
                onChange={(e) => {
                  setDocTypeFilter(e.target.value);
                  setPage(1);
                }}
                className="bg-slate-50 border border-slate-200 rounded-lg px-2 py-1 text-xs text-slate-700 focus:outline-none focus:ring-1 focus:ring-brand-500"
              >
                <option value="ALL">All Types</option>
                <option value="invoice">Invoices</option>
                <option value="contract">Contracts</option>
                <option value="form">Forms</option>
              </select>
            </div>
          </div>
        </div>
      </div>

      {/* Main Review Queue Table */}
      {loading ? (
        <div className="py-20 flex justify-center">
          <LoadingSpinner size="lg" />
        </div>
      ) : error ? (
        <div className="p-4 bg-rose-50 border border-rose-200 rounded-xl text-rose-700 text-xs flex items-center justify-between">
          <span>{error}</span>
          <Button variant="outline" size="sm" onClick={fetchData}>
            Retry
          </Button>
        </div>
      ) : reviews.length === 0 ? (
        <EmptyState
          icon={<CheckSquare className="w-10 h-10 text-slate-400" />}
          title="Review Queue is Clean"
          description={
            statusFilter !== 'ALL' || priorityFilter !== 'ALL' || docTypeFilter !== 'ALL' || searchQuery
              ? 'No review items match your current filter criteria.'
              : 'All incoming documents have met confidence thresholds and no low-confidence items require human intervention.'
          }
          action={
            (statusFilter !== 'ALL' || priorityFilter !== 'ALL' || docTypeFilter !== 'ALL' || searchQuery) ? (
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setStatusFilter('ALL');
                  setPriorityFilter('ALL');
                  setDocTypeFilter('ALL');
                  setSearchQuery('');
                  setPage(1);
                }}
              >
                Clear Filters
              </Button>
            ) : (
              <Button variant="outline" size="sm" onClick={() => navigate('/documents')}>
                Check Document Repository
              </Button>
            )
          }
        />
      ) : (
        <Card title={`Queue Items (${totalCount} Total)`}>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold uppercase tracking-wider">
                <tr>
                  <th className="py-3 px-4">Document</th>
                  <th className="py-3 px-3">Type</th>
                  <th className="py-3 px-3">Trigger & Reason</th>
                  <th className="py-3 px-3">Priority</th>
                  <th className="py-3 px-3">Confidence</th>
                  <th className="py-3 px-3">Status</th>
                  <th className="py-3 px-3">Assignee</th>
                  <th className="py-3 px-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {reviews.map((r) => (
                  <tr
                    key={r.id}
                    onClick={() => navigate(`/reviews/${r.id}`)}
                    className="hover:bg-slate-50 cursor-pointer transition-colors"
                  >
                    <td className="py-3 px-4 font-medium text-slate-900">
                      <div className="truncate max-w-[180px] font-semibold text-slate-800" title={r.filename}>
                        {r.filename}
                      </div>
                      <div className="text-[10px] text-slate-400 font-mono mt-0.5">{r.document_uuid}</div>
                    </td>

                    <td className="py-3 px-3">
                      <span
                        className={`inline-block px-2 py-0.5 rounded text-[11px] font-medium border uppercase ${getDocTypeBadgeClass(
                          r.document_type
                        )}`}
                      >
                        {r.document_type}
                      </span>
                    </td>

                    <td className="py-3 px-3 max-w-xs">
                      {r.trigger_type && (
                        <span className="inline-block px-1.5 py-0.2 rounded text-[10px] font-mono bg-slate-100 text-slate-600 mb-0.5">
                          {r.trigger_type}
                        </span>
                      )}
                      <p className="text-[11px] text-slate-600 line-clamp-2" title={r.reason}>
                        {r.reason}
                      </p>
                    </td>

                    <td className="py-3 px-3">
                      <span
                        className={`inline-block px-2 py-0.5 rounded-full text-[10px] font-bold border ${getPriorityBadgeClass(
                          r.priority
                        )}`}
                      >
                        {r.priority}
                      </span>
                    </td>

                    <td className="py-3 px-3">
                      {r.confidence_score !== null && r.confidence_score !== undefined ? (
                        <span
                          className={`font-semibold ${
                            r.confidence_score >= 0.85
                              ? 'text-emerald-600'
                              : r.confidence_score >= 0.70
                              ? 'text-amber-600'
                              : 'text-rose-600'
                          }`}
                        >
                          {(r.confidence_score * 100).toFixed(1)}%
                        </span>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>

                    <td className="py-3 px-3">
                      <Badge variant="status" statusValue={r.status}>
                        {r.status}
                      </Badge>
                    </td>

                    <td className="py-3 px-3">
                      {r.assigned_to_name ? (
                        <div className="flex items-center space-x-1 text-slate-700">
                          <span className="text-xs font-medium">{r.assigned_to_name}</span>
                        </div>
                      ) : (
                        <button
                          onClick={(e) => handleSelfAssign(e, r.id)}
                          className="inline-flex items-center space-x-1 px-2 py-0.5 bg-blue-50 text-blue-700 hover:bg-blue-100 rounded text-[11px] font-medium transition-colors"
                        >
                          <UserCheck className="w-3 h-3" />
                          <span>Assign to Me</span>
                        </button>
                      )}
                    </td>

                    <td className="py-3 px-3 text-right">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={(e) => {
                          e.stopPropagation();
                          navigate(`/reviews/${r.id}`);
                        }}
                        rightIcon={<ArrowRight className="w-3 h-3" />}
                      >
                        Open Workspace
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination Controls */}
          {totalPages > 1 && (
            <div className="px-4 py-3 border-t border-slate-100 flex items-center justify-between">
              <span className="text-xs text-slate-500">
                Page {page} of {totalPages} ({totalCount} items)
              </span>
              <div className="flex space-x-1">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </Card>
      )}
    </div>
  );
};
