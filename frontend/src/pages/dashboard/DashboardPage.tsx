import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  FileText,
  FileSearch,
  Sparkles,
  Upload,
  ArrowRight,
  Clock,
  AlertTriangle,
  CheckCircle2,
  CheckSquare,
  ShieldAlert,
  Building2,
  RefreshCw,
} from 'lucide-react';
import { Button } from '../../components/common/Button';
import { Card } from '../../components/common/Card';
import { Badge } from '../../components/common/Badge';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';
import { EmptyState } from '../../components/common/EmptyState';
import { documentService } from '../../services/documentService';
import { investigationService } from '../../services/investigationService';
import { DocumentItem } from '../../types/document';
import { InvestigationSessionSummary } from '../../types/investigation';

interface RecentActivityItem {
  id: string;
  type: 'DOCUMENT' | 'INVESTIGATION' | 'REVIEW';
  title: string;
  subtitle: string;
  timestamp: string;
  statusBadge: {
    label: string;
    variant: 'neutral' | 'success' | 'warning' | 'danger' | 'info';
  };
  link: string;
}

export const DashboardPage: React.FC = () => {
  const navigate = useNavigate();

  const [isLoading, setIsLoading] = useState(true);
  const [reviewRequiredCount, setReviewRequiredCount] = useState<number>(0);
  const [openInvestigationsCount, setOpenInvestigationsCount] = useState<number>(0);
  const [highRiskCount, setHighRiskCount] = useState<number>(0);

  const [recentActivities, setRecentActivities] = useState<RecentActivityItem[]>([]);

  const loadOverviewData = async () => {
    setIsLoading(true);
    try {
      // 1. Fetch review required documents
      const reviewDocs = await documentService.getDocuments({
        page: 1,
        page_size: 5,
        status: 'REVIEW_REQUIRED',
      });
      setReviewRequiredCount(reviewDocs.total || 0);

      // 2. Fetch general recent documents
      const recentDocs = await documentService.getDocuments({
        page: 1,
        page_size: 5,
      });

      // 3. Fetch investigations
      const invRes = await investigationService.listInvestigations({
        page: 1,
        page_size: 15,
      });

      const openCases = invRes.items.filter(
        (i) => i.resolution_status === 'OPEN' || i.resolution_status === 'IN_REVIEW'
      );
      setOpenInvestigationsCount(openCases.length);

      const highRisk = invRes.items.filter(
        (i) => i.risk_level === 'CRITICAL' || i.risk_level === 'HIGH'
      );
      setHighRiskCount(highRisk.length);

      // 4. Assemble chronological activity items
      const activityItems: RecentActivityItem[] = [];

      recentDocs.items.forEach((doc: DocumentItem) => {
        let badgeVariant: RecentActivityItem['statusBadge']['variant'] = 'info';
        if (doc.status === 'PROCESSED' || doc.status === 'APPROVED') badgeVariant = 'success';
        if (doc.status === 'REVIEW_REQUIRED') badgeVariant = 'warning';
        if (doc.status === 'REJECTED') badgeVariant = 'danger';

        activityItems.push({
          id: `doc-${doc.id}`,
          type: 'DOCUMENT',
          title: doc.original_filename,
          subtitle: `Document ${doc.file_type || 'file'} • ${doc.document_id || `ID: ${doc.id}`}`,
          timestamp: doc.created_at,
          statusBadge: {
            label: doc.status.replace('_', ' '),
            variant: badgeVariant,
          },
          link: `/documents/${doc.id}`,
        });
      });

      invRes.items.slice(0, 5).forEach((inv: InvestigationSessionSummary) => {
        let badgeVariant: RecentActivityItem['statusBadge']['variant'] = 'info';
        if (inv.risk_level === 'CRITICAL') badgeVariant = 'danger';
        else if (inv.risk_level === 'HIGH') badgeVariant = 'warning';
        else if (inv.risk_level === 'LOW') badgeVariant = 'success';

        activityItems.push({
          id: `inv-${inv.session_uuid}`,
          type: 'INVESTIGATION',
          title: `Investigation ${inv.session_uuid}`,
          subtitle: inv.executive_summary
            ? inv.executive_summary.slice(0, 85) + '...'
            : `Composite Risk: ${inv.composite_risk_score.toFixed(1)}/100 • Recommendation: ${inv.recommendation}`,
          timestamp: inv.created_at,
          statusBadge: {
            label: `${inv.risk_level} RISK`,
            variant: badgeVariant,
          },
          link: `/investigations/${inv.session_uuid}`,
        });
      });

      // Sort combined activities by timestamp descending
      activityItems.sort(
        (a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime()
      );

      setRecentActivities(activityItems.slice(0, 8));
    } catch {
      // Graceful error state
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadOverviewData();
  }, []);

  return (
    <div className="space-y-8 pb-12">
      {/* 1. Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <h1 className="text-xl font-bold text-slate-900 tracking-tight">Overview</h1>
          <p className="text-xs text-slate-500 mt-1">
            Monitor pending document reviews, open discrepancy investigations, and platform activity.
          </p>
        </div>

        <div className="flex items-center space-x-2.5 shrink-0">
          <Button
            variant="outline"
            size="sm"
            onClick={loadOverviewData}
            leftIcon={<RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />}
            disabled={isLoading}
          >
            Refresh
          </Button>
          <Button
            variant="primary"
            size="sm"
            onClick={() => navigate('/documents/upload')}
            leftIcon={<Upload className="w-3.5 h-3.5" />}
          >
            Upload Document
          </Button>
        </div>
      </div>

      {/* 2. Attention Section (Answers: "What needs my attention?") */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Requires Attention
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {/* Attention Item 1: Documents Requiring Review */}
          <div
            onClick={() => navigate('/reviews')}
            className="p-5 bg-white rounded-xl border border-slate-200 hover:border-slate-300 hover:shadow-2xs cursor-pointer transition-all flex flex-col justify-between space-y-4"
          >
            <div className="flex items-start justify-between">
              <div>
                <span className="text-xs font-medium text-slate-500">Documents Requiring Review</span>
                <div className="text-2xl font-bold text-slate-900 mt-1">
                  {isLoading ? '—' : reviewRequiredCount}
                </div>
              </div>
              <span className="p-2 rounded-lg bg-slate-50 text-slate-600 border border-slate-100">
                <CheckSquare className="w-4 h-4" />
              </span>
            </div>
            <div className="flex items-center justify-between pt-2 border-t border-slate-100 text-xs font-medium text-brand-600 hover:text-brand-700">
              <span>Inspect review queue</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </div>
          </div>

          {/* Attention Item 2: Open Investigations */}
          <div
            onClick={() => navigate('/investigations')}
            className="p-5 bg-white rounded-xl border border-slate-200 hover:border-slate-300 hover:shadow-2xs cursor-pointer transition-all flex flex-col justify-between space-y-4"
          >
            <div className="flex items-start justify-between">
              <div>
                <span className="text-xs font-medium text-slate-500">Open Investigations</span>
                <div className="text-2xl font-bold text-slate-900 mt-1">
                  {isLoading ? '—' : openInvestigationsCount}
                </div>
              </div>
              <span className="p-2 rounded-lg bg-slate-50 text-slate-600 border border-slate-100">
                <FileSearch className="w-4 h-4" />
              </span>
            </div>
            <div className="flex items-center justify-between pt-2 border-t border-slate-100 text-xs font-medium text-brand-600 hover:text-brand-700">
              <span>View open cases</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </div>
          </div>

          {/* Attention Item 3: High-Priority Risk Alerts */}
          <div
            onClick={() => navigate('/investigations')}
            className="p-5 bg-white rounded-xl border border-slate-200 hover:border-slate-300 hover:shadow-2xs cursor-pointer transition-all flex flex-col justify-between space-y-4"
          >
            <div className="flex items-start justify-between">
              <div>
                <span className="text-xs font-medium text-slate-500">High-Priority Risk Alerts</span>
                <div className={`text-2xl font-bold mt-1 ${highRiskCount > 0 ? 'text-amber-600' : 'text-slate-900'}`}>
                  {isLoading ? '—' : highRiskCount}
                </div>
              </div>
              <span className="p-2 rounded-lg bg-slate-50 text-slate-600 border border-slate-100">
                <ShieldAlert className="w-4 h-4" />
              </span>
            </div>
            <div className="flex items-center justify-between pt-2 border-t border-slate-100 text-xs font-medium text-brand-600 hover:text-brand-700">
              <span>Inspect risk alerts</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </div>
          </div>
        </div>
      </div>

      {/* 3. Recent Activity Section (Answers: "What is happening in the system?") */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Recent System Activity
          </h2>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => navigate('/documents')}
            className="text-xs text-slate-500 hover:text-slate-900"
          >
            View all documents
          </Button>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-2xs">
          {isLoading ? (
            <div className="py-16 flex flex-col items-center justify-center space-y-2">
              <LoadingSpinner size="md" />
              <span className="text-xs text-slate-400">Loading system activity...</span>
            </div>
          ) : recentActivities.length === 0 ? (
            <div className="py-12">
              <EmptyState
                icon={<Clock className="w-8 h-8 text-slate-300" />}
                title="No Recent Activity"
                description="Activity records will appear here as documents are processed and investigations proceed."
              />
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {recentActivities.map((item) => (
                <div
                  key={item.id}
                  onClick={() => navigate(item.link)}
                  className="px-5 py-3.5 flex items-center justify-between hover:bg-slate-50 cursor-pointer transition-colors"
                >
                  <div className="flex items-center space-x-3.5 min-w-0 pr-4">
                    <span className="p-2 rounded-lg bg-slate-50 border border-slate-100 text-slate-500 shrink-0">
                      {item.type === 'DOCUMENT' ? (
                        <FileText className="w-4 h-4" />
                      ) : (
                        <FileSearch className="w-4 h-4" />
                      )}
                    </span>
                    <div className="min-w-0">
                      <p className="text-xs font-semibold text-slate-900 truncate">
                        {item.title}
                      </p>
                      <p className="text-[11px] text-slate-500 truncate mt-0.5">
                        {item.subtitle}
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center space-x-3 shrink-0">
                    <span
                      className={`text-[10px] font-semibold px-2 py-0.5 rounded uppercase tracking-wider ${
                        item.statusBadge.variant === 'danger'
                          ? 'bg-rose-50 text-rose-700 border border-rose-200'
                          : item.statusBadge.variant === 'warning'
                          ? 'bg-amber-50 text-amber-700 border border-amber-200'
                          : item.statusBadge.variant === 'success'
                          ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                          : 'bg-slate-100 text-slate-700 border border-slate-200'
                      }`}
                    >
                      {item.statusBadge.label}
                    </span>

                    <span className="text-[11px] text-slate-400 font-mono hidden sm:inline">
                      {new Date(item.timestamp).toLocaleDateString(undefined, {
                        month: 'short',
                        day: 'numeric',
                        hour: '2-digit',
                        minute: '2-digit',
                      })}
                    </span>

                    <ArrowRight className="w-3.5 h-3.5 text-slate-400" />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* 4. Quick Actions Section (Answers: "Where should I go next?") */}
      <div className="space-y-3">
        <h2 className="text-xs font-bold uppercase tracking-wider text-slate-500">
          Quick Actions
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {/* Quick Action 1: Upload Document */}
          <div
            onClick={() => navigate('/documents/upload')}
            className="p-5 bg-white rounded-xl border border-slate-200 hover:border-brand-300 hover:shadow-2xs cursor-pointer transition-all flex flex-col justify-between space-y-3 group"
          >
            <div className="space-y-1.5">
              <span className="p-2 rounded-lg bg-brand-50 text-brand-600 inline-block border border-brand-100 group-hover:bg-brand-600 group-hover:text-white transition-colors">
                <Upload className="w-4 h-4" />
              </span>
              <h3 className="text-xs font-bold text-slate-900 pt-1">Upload a Document</h3>
              <p className="text-[11px] text-slate-500 leading-relaxed">
                Ingest invoices, purchase orders, or contracts for automated OCR, table extraction, and validation.
              </p>
            </div>
            <div className="flex items-center text-xs font-semibold text-brand-600 group-hover:text-brand-700 pt-1">
              <span>Go to upload</span>
              <ArrowRight className="w-3.5 h-3.5 ml-1 transition-transform group-hover:translate-x-0.5" />
            </div>
          </div>

          {/* Quick Action 2: Open an Investigation */}
          <div
            onClick={() => navigate('/investigations')}
            className="p-5 bg-white rounded-xl border border-slate-200 hover:border-brand-300 hover:shadow-2xs cursor-pointer transition-all flex flex-col justify-between space-y-3 group"
          >
            <div className="space-y-1.5">
              <span className="p-2 rounded-lg bg-slate-50 text-slate-700 inline-block border border-slate-200 group-hover:bg-slate-900 group-hover:text-white transition-colors">
                <FileSearch className="w-4 h-4" />
              </span>
              <h3 className="text-xs font-bold text-slate-900 pt-1">Open an Investigation</h3>
              <p className="text-[11px] text-slate-500 leading-relaxed">
                Reconcile invoices against purchase orders and contracts using 6 autonomous specialist agents.
              </p>
            </div>
            <div className="flex items-center text-xs font-semibold text-brand-600 group-hover:text-brand-700 pt-1">
              <span>Investigation Center</span>
              <ArrowRight className="w-3.5 h-3.5 ml-1 transition-transform group-hover:translate-x-0.5" />
            </div>
          </div>

          {/* Quick Action 3: Ask Finance Copilot */}
          <div
            onClick={() => navigate('/copilot')}
            className="p-5 bg-white rounded-xl border border-slate-200 hover:border-brand-300 hover:shadow-2xs cursor-pointer transition-all flex flex-col justify-between space-y-3 group"
          >
            <div className="space-y-1.5">
              <span className="p-2 rounded-lg bg-brand-50 text-brand-600 inline-block border border-brand-100 group-hover:bg-brand-600 group-hover:text-white transition-colors">
                <Sparkles className="w-4 h-4" />
              </span>
              <h3 className="text-xs font-bold text-slate-900 pt-1">Ask Finance Copilot</h3>
              <p className="text-[11px] text-slate-500 leading-relaxed">
                Query authorized financial records, contracts, and forensic investigations with grounded citations.
              </p>
            </div>
            <div className="flex items-center text-xs font-semibold text-brand-600 group-hover:text-brand-700 pt-1">
              <span>Open chat</span>
              <ArrowRight className="w-3.5 h-3.5 ml-1 transition-transform group-hover:translate-x-0.5" />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default DashboardPage;
