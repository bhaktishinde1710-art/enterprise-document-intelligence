import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import {
  Calendar,
  AlertTriangle,
  Clock,
  CheckCircle2,
  HelpCircle,
  RefreshCw,
  Play,
  ExternalLink,
  Check,
  FileText,
  DollarSign,
  Filter,
} from 'lucide-react';
import { Card } from '../../components/common/Card';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { EmptyState } from '../../components/common/EmptyState';
import { deadlineService } from '../../services/deadlineService';
import {
  DeadlineItem,
  DeadlineStatus,
  DeadlineSummaryResponse,
} from '../../types/deadline';

export const DeadlinesPage: React.FC = () => {
  const [deadlines, setDeadlines] = useState<DeadlineItem[]>([]);
  const [summary, setSummary] = useState<DeadlineSummaryResponse | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [docTypeFilter, setDocTypeFilter] = useState<string>('all');
  const [loading, setLoading] = useState<boolean>(true);
  const [triggering, setTriggering] = useState<boolean>(false);
  const [completingId, setCompletingId] = useState<number | null>(null);

  const fetchDeadlinesAndSummary = async () => {
    try {
      setLoading(true);
      const [listRes, summaryRes] = await Promise.all([
        deadlineService.getDeadlines({
          status: statusFilter !== 'ALL' ? statusFilter : undefined,
          document_type: docTypeFilter !== 'all' ? docTypeFilter : undefined,
        }),
        deadlineService.getSummary(),
      ]);
      setDeadlines(listRes.items || []);
      setSummary(summaryRes);
    } catch (err) {
      console.error('Failed to load deadlines:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDeadlinesAndSummary();
  }, [statusFilter, docTypeFilter]);

  const handleTriggerSweep = async () => {
    try {
      setTriggering(true);
      await deadlineService.triggerCheck();
      await fetchDeadlinesAndSummary();
    } catch (err) {
      console.error('Failed to trigger deadline sweep:', err);
    } finally {
      setTriggering(false);
    }
  };

  const handleMarkCompleted = async (docId: number) => {
    try {
      setCompletingId(docId);
      await deadlineService.markCompleted(docId);
      await fetchDeadlinesAndSummary();
    } catch (err) {
      console.error('Failed to mark deadline as completed:', err);
    } finally {
      setCompletingId(null);
    }
  };

  const formatDaysRemaining = (days?: number | null, status?: DeadlineStatus) => {
    if (status === 'UNCERTAIN' || days === null || days === undefined) {
      return (
        <span className="inline-flex items-center text-purple-700 bg-purple-50 px-2 py-0.5 rounded text-[11px] font-semibold border border-purple-200">
          <HelpCircle className="w-3 h-3 mr-1" />
          Uncertain Date
        </span>
      );
    }
    if (status === 'COMPLETED') {
      return (
        <span className="inline-flex items-center text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded text-[11px] font-semibold border border-emerald-200">
          <CheckCircle2 className="w-3 h-3 mr-1" />
          Completed
        </span>
      );
    }
    if (days < 0) {
      return (
        <span className="inline-flex items-center text-rose-700 bg-rose-50 px-2 py-0.5 rounded text-[11px] font-semibold border border-rose-200">
          <AlertTriangle className="w-3 h-3 mr-1" />
          {Math.abs(days)} day{Math.abs(days) !== 1 ? 's' : ''} overdue
        </span>
      );
    }
    if (days === 0) {
      return (
        <span className="inline-flex items-center text-amber-700 bg-amber-50 px-2 py-0.5 rounded text-[11px] font-semibold border border-amber-200">
          <Clock className="w-3 h-3 mr-1" />
          Due Today
        </span>
      );
    }
    if (days <= 7) {
      return (
        <span className="inline-flex items-center text-amber-700 bg-amber-50 px-2 py-0.5 rounded text-[11px] font-semibold border border-amber-200">
          <Clock className="w-3 h-3 mr-1" />
          In {days} day{days !== 1 ? 's' : ''}
        </span>
      );
    }
    return (
      <span className="inline-flex items-center text-slate-700 bg-slate-100 px-2 py-0.5 rounded text-[11px] font-semibold border border-slate-200">
        <Calendar className="w-3 h-3 mr-1" />
        In {days} days
      </span>
    );
  };

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Deadline Tracking & Schedules</h1>
          <p className="text-xs text-slate-500 mt-1">
            Real-time tracking of invoice payment due dates, contract renewals, expirations, and statutory filings.
          </p>
        </div>

        <div className="flex items-center space-x-2">
          <Button
            variant="outline"
            size="sm"
            onClick={fetchDeadlinesAndSummary}
            leftIcon={<RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />}
          >
            Refresh
          </Button>
          <Button
            variant="primary"
            size="sm"
            onClick={handleTriggerSweep}
            disabled={triggering}
            leftIcon={<Play className={`w-3.5 h-3.5 ${triggering ? 'animate-spin' : ''}`} />}
          >
            {triggering ? 'Checking...' : 'Run Sweep Now'}
          </Button>
        </div>
      </div>

      {/* Summary Metrics */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        <div className="p-4 rounded-xl border border-rose-200 bg-rose-50/60 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between text-rose-700">
            <span className="text-xs font-semibold uppercase tracking-wider">Overdue</span>
            <AlertTriangle className="w-4 h-4" />
          </div>
          <div className="mt-2">
            <span className="text-2xl font-bold text-rose-900">{summary?.overdue_count ?? 0}</span>
            <p className="text-[10px] text-rose-600 mt-0.5">Action required immediately</p>
          </div>
        </div>

        <div className="p-4 rounded-xl border border-amber-200 bg-amber-50/60 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between text-amber-700">
            <span className="text-xs font-semibold uppercase tracking-wider">Due in 7 Days</span>
            <Clock className="w-4 h-4" />
          </div>
          <div className="mt-2">
            <span className="text-2xl font-bold text-amber-900">{summary?.upcoming_7_days ?? 0}</span>
            <p className="text-[10px] text-amber-600 mt-0.5">High priority upcoming</p>
          </div>
        </div>

        <div className="p-4 rounded-xl border border-blue-200 bg-blue-50/60 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between text-blue-700">
            <span className="text-xs font-semibold uppercase tracking-wider">Due in 30 Days</span>
            <Calendar className="w-4 h-4" />
          </div>
          <div className="mt-2">
            <span className="text-2xl font-bold text-blue-900">{summary?.upcoming_30_days ?? 0}</span>
            <p className="text-[10px] text-blue-600 mt-0.5">Monthly schedule</p>
          </div>
        </div>

        <div className="p-4 rounded-xl border border-purple-200 bg-purple-50/60 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between text-purple-700">
            <span className="text-xs font-semibold uppercase tracking-wider">Uncertain</span>
            <HelpCircle className="w-4 h-4" />
          </div>
          <div className="mt-2">
            <span className="text-2xl font-bold text-purple-900">{summary?.uncertain_count ?? 0}</span>
            <p className="text-[10px] text-purple-600 mt-0.5">Date missing or low confidence</p>
          </div>
        </div>

        <div className="p-4 rounded-xl border border-emerald-200 bg-emerald-50/60 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between text-emerald-700">
            <span className="text-xs font-semibold uppercase tracking-wider">Completed</span>
            <CheckCircle2 className="w-4 h-4" />
          </div>
          <div className="mt-2">
            <span className="text-2xl font-bold text-emerald-900">{summary?.completed_count ?? 0}</span>
            <p className="text-[10px] text-emerald-600 mt-0.5">Settled or approved</p>
          </div>
        </div>
      </div>

      {/* Filter and Tab Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200 pb-3">
        {/* Status Tabs */}
        <div className="flex space-x-1.5 overflow-x-auto">
          {(['ALL', 'OVERDUE', 'UPCOMING', 'COMPLETED', 'UNCERTAIN'] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setStatusFilter(tab)}
              className={`px-3 py-1.5 text-xs font-medium rounded-lg transition-colors whitespace-nowrap ${
                statusFilter === tab
                  ? 'bg-slate-900 text-white'
                  : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
              }`}
            >
              {tab.charAt(0) + tab.slice(1).toLowerCase()}
            </button>
          ))}
        </div>

        {/* Document Type Filter */}
        <div className="flex items-center space-x-2 shrink-0">
          <Filter className="w-3.5 h-3.5 text-slate-400" />
          <select
            value={docTypeFilter}
            onChange={(e) => setDocTypeFilter(e.target.value)}
            className="text-xs border border-slate-300 rounded-lg px-2.5 py-1.5 bg-white text-slate-700 focus:outline-none focus:ring-1 focus:ring-brand-500"
          >
            <option value="all">All Document Types</option>
            <option value="invoice">Invoices</option>
            <option value="contract">Contracts</option>
            <option value="form">Forms</option>
          </select>
        </div>
      </div>

      {/* Deadlines Table / Stream */}
      {loading ? (
        <Card>
          <div className="py-12 flex flex-col items-center justify-center text-slate-400">
            <RefreshCw className="w-6 h-6 animate-spin mb-2" />
            <p className="text-xs">Loading deadline schedules...</p>
          </div>
        </Card>
      ) : deadlines.length === 0 ? (
        <EmptyState
          icon={<Calendar className="w-8 h-8 text-slate-400" />}
          title="No Deadlines Found"
          description="No tracked deadlines match your active filter criteria."
        />
      ) : (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 font-semibold border-b border-slate-200">
                <tr>
                  <th className="py-3 px-4">Document / Entity</th>
                  <th className="py-3 px-4">Type</th>
                  <th className="py-3 px-4">Deadline Event</th>
                  <th className="py-3 px-4">Target Date</th>
                  <th className="py-3 px-4">Days Remaining</th>
                  <th className="py-3 px-4 text-right">Amount</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {deadlines.map((item) => (
                  <tr key={item.id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-3.5 px-4">
                      <div className="font-semibold text-slate-900">{item.document_title}</div>
                      <div className="text-[11px] text-slate-500 mt-0.5">
                        {item.target_entity || item.document_code}
                      </div>
                    </td>

                    <td className="py-3.5 px-4">
                      <span className="text-[10px] px-2 py-0.5 rounded font-semibold uppercase bg-slate-100 text-slate-700 border border-slate-200">
                        {item.document_type}
                      </span>
                    </td>

                    <td className="py-3.5 px-4">
                      <span className="text-[11px] font-medium text-slate-700">
                        {item.deadline_type.replace(/_/g, ' ')}
                      </span>
                    </td>

                    <td className="py-3.5 px-4">
                      <span className="font-medium text-slate-800">
                        {item.deadline_date || '—'}
                      </span>
                    </td>

                    <td className="py-3.5 px-4">
                      {formatDaysRemaining(item.days_remaining, item.status)}
                    </td>

                    <td className="py-3.5 px-4 text-right font-medium text-slate-800">
                      {item.amount !== null && item.amount !== undefined ? (
                        <span>
                          {item.currency || '$'}
                          {Number(item.amount).toLocaleString(undefined, {
                            minimumFractionDigits: 2,
                            maximumFractionDigits: 2,
                          })}
                        </span>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>

                    <td className="py-3.5 px-4 text-right space-x-1.5 whitespace-nowrap">
                      {item.link_url && (
                        <Link
                          to={item.link_url}
                          className="inline-flex items-center px-2 py-1 rounded text-xs font-medium text-brand-600 hover:text-brand-700 hover:bg-brand-50 transition-colors border border-transparent hover:border-brand-200"
                        >
                          <FileText className="w-3 h-3 mr-1" />
                          View
                        </Link>
                      )}
                      {!item.is_completed && !item.is_uncertain && (
                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={completingId === item.document_id}
                          onClick={() => handleMarkCompleted(item.document_id)}
                          className="text-emerald-700 hover:text-emerald-800 hover:bg-emerald-50 text-xs px-2 py-1"
                        >
                          <Check className="w-3 h-3 mr-1" />
                          Complete
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
};
