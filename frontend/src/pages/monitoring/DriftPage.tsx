import React, { useState, useEffect } from 'react';
import {
  GitBranch,
  AlertTriangle,
  ShieldCheck,
  Activity,
  Info,
  RefreshCw,
  Play,
  TrendingDown,
  TrendingUp,
  Layers,
  FileText,
  Clock,
  HelpCircle,
  CheckCircle2,
  XCircle,
  Database,
  Sliders,
  ChevronRight,
  ShieldAlert,
  ArrowRight,
} from 'lucide-react';
import { Card } from '../../components/common/Card';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';
import { EmptyState } from '../../components/common/EmptyState';
import { useAuth } from '../../context/AuthContext';
import { driftService } from '../../services/driftService';
import {
  DriftReportResponse,
  DriftMetricItem,
  DriftStatus,
  DriftCategory,
  DriftMetricResult,
} from '../../types/monitoring';

export const DriftPage: React.FC = () => {
  const { hasRole } = useAuth();
  const isPrivileged = hasRole(['ADMIN', 'REVIEWER']);

  const [windowDays, setWindowDays] = useState<number>(7);
  const [report, setReport] = useState<DriftReportResponse | null>(null);
  const [history, setHistory] = useState<DriftMetricItem[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [calculating, setCalculating] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<'all' | DriftCategory>('all');

  const fetchDriftData = async (days = windowDays) => {
    try {
      setLoading(true);
      setError(null);
      const [reportData, historyData] = await Promise.all([
        driftService.getDriftReport(days),
        driftService.getDriftHistory(20),
      ]);
      setReport(reportData);
      setHistory(historyData.items || []);
    } catch (err: any) {
      console.error('Failed to fetch drift report:', err);
      setError(err?.response?.data?.detail || 'Failed to connect to drift monitoring service.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDriftData(windowDays);
  }, [windowDays]);

  const handleRunAnalysis = async () => {
    try {
      setCalculating(true);
      setError(null);
      const result = await driftService.calculateDriftOnDemand({
        window_days: windowDays,
        save_to_db: true,
      });
      setReport(result);
      setSuccessMessage(
        `Drift analysis completed for rolling ${windowDays}-day window. ${result.active_alerts_count} alert(s) triggered.`
      );
      // Refresh history
      const hist = await driftService.getDriftHistory(20);
      setHistory(hist.items || []);
    } catch (err: any) {
      console.error('On-demand drift analysis failed:', err);
      setError(err?.response?.data?.detail || 'Failed to calculate drift on demand.');
    } finally {
      setCalculating(false);
    }
  };

  const getStatusBadge = (status: DriftStatus) => {
    switch (status) {
      case 'NORMAL':
        return (
          <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-800 border border-emerald-300">
            <CheckCircle2 className="w-3.5 h-3.5 mr-1 text-emerald-600" />
            STABLE / NORMAL
          </span>
        );
      case 'WARNING':
        return (
          <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-100 text-amber-800 border border-amber-300">
            <AlertTriangle className="w-3.5 h-3.5 mr-1 text-amber-600" />
            MODERATE SHIFT
          </span>
        );
      case 'DRIFT_DETECTED':
        return (
          <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-100 text-rose-800 border border-rose-300">
            <ShieldAlert className="w-3.5 h-3.5 mr-1 text-rose-600" />
            DRIFT DETECTED
          </span>
        );
      case 'INSUFFICIENT_DATA':
        return (
          <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-100 text-slate-700 border border-slate-300">
            <HelpCircle className="w-3.5 h-3.5 mr-1 text-slate-500" />
            INSUFFICIENT DATA (&lt;30)
          </span>
        );
      case 'NO_DATA':
        return (
          <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-100 text-slate-500 border border-slate-200">
            NO SAMPLES
          </span>
        );
      default:
        return <Badge variant="neutral">{status}</Badge>;
    }
  };

  const filteredMetrics =
    report?.metrics.filter((m) => activeTab === 'all' || m.category === activeTab) || [];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2">
            <h1 className="text-xl font-bold text-slate-900">Data Drift & Model Monitoring</h1>
            <Badge variant="role">Continuous Telemetry</Badge>
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Population Stability Index (PSI), Kolmogorov-Smirnov (KS) tests, and operational failure tracking against baseline{' '}
            <code className="font-mono bg-slate-100 px-1 py-0.5 rounded">v1.0.0-synthetic-base</code>.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Window Selector */}
          <div className="flex items-center bg-white rounded-lg border border-slate-200 p-0.5 shadow-2xs">
            {[1, 7, 14, 30, 90].map((days) => (
              <button
                key={days}
                onClick={() => setWindowDays(days)}
                className={`px-2.5 py-1 text-xs font-medium rounded-md transition-colors ${
                  windowDays === days
                    ? 'bg-brand-600 text-white font-semibold shadow-2xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {days === 1 ? '24h' : `${days}d`}
              </button>
            ))}
          </div>

          <Button
            variant="outline"
            size="sm"
            onClick={() => fetchDriftData(windowDays)}
            isLoading={loading}
            leftIcon={<RefreshCw className="w-3.5 h-3.5" />}
          >
            Refresh
          </Button>

          {isPrivileged && (
            <Button
              variant="primary"
              size="sm"
              onClick={handleRunAnalysis}
              isLoading={calculating}
              leftIcon={<Play className="w-3.5 h-3.5" />}
            >
              Run Drift Analysis
            </Button>
          )}
        </div>
      </div>

      {/* Threshold & Statistical Limits Card */}
      <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-700 shadow-2xs">
        <div className="flex items-start space-x-3">
          <Info className="w-5 h-5 text-brand-600 shrink-0 mt-0.5" />
          <div className="space-y-1.5 w-full">
            <div className="flex items-center justify-between">
              <span className="font-bold text-slate-900 text-sm">
                Statistical Governance & Sample Size Policy
              </span>
              <span className="text-[11px] text-slate-500">
                Baseline: {report?.dataset_version || 'v1.0.0-synthetic-base'} (N = 360)
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-[11px] text-slate-600 pt-1">
              <div className="bg-white p-2.5 rounded-lg border border-slate-200">
                <span className="text-slate-400 block font-medium">PSI Thresholds</span>
                <span className="font-semibold text-slate-800">
                  &lt; 0.10 Stable | &ge; 0.25 Drift
                </span>
              </div>
              <div className="bg-white p-2.5 rounded-lg border border-slate-200">
                <span className="text-slate-400 block font-medium">KS-Test Alpha / Stat</span>
                <span className="font-semibold text-slate-800">&alpha; = 0.05, D &ge; 0.15</span>
              </div>
              <div className="bg-white p-2.5 rounded-lg border border-slate-200">
                <span className="text-slate-400 block font-medium">Min Sample Size</span>
                <span className="font-semibold text-slate-800">N &ge; 30 samples</span>
              </div>
              <div className="bg-white p-2.5 rounded-lg border border-slate-200">
                <span className="text-slate-400 block font-medium">Auto-Deploy Policy</span>
                <span className="font-bold text-rose-600">Never Auto-Replaces Active</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Notifications / Alerts */}
      {error && (
        <div className="bg-rose-50 border border-rose-200 text-rose-800 px-4 py-3 rounded-lg text-xs flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <XCircle className="w-4 h-4 text-rose-600 shrink-0" />
            <span>{error}</span>
          </div>
          <button onClick={() => setError(null)} className="text-rose-500 hover:text-rose-700">
            &times;
          </button>
        </div>
      )}

      {successMessage && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 px-4 py-3 rounded-lg text-xs flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            <span>{successMessage}</span>
          </div>
          <button onClick={() => setSuccessMessage(null)} className="text-emerald-500 hover:text-emerald-700">
            &times;
          </button>
        </div>
      )}

      {/* Drift Detected Alert Banner (Requirement 8) */}
      {report?.overall_drift_status === 'DRIFT_DETECTED' && (
        <div className="p-4 rounded-xl bg-rose-50 border-l-4 border-rose-600 text-rose-900 shadow-2xs space-y-2">
          <div className="flex items-center space-x-2">
            <ShieldAlert className="w-5 h-5 text-rose-600 shrink-0" />
            <h3 className="font-bold text-sm">
              Significant Distribution Drift Detected ({report.active_alerts_count} Metric Alert{report.active_alerts_count > 1 ? 's' : ''})
            </h3>
          </div>
          <p className="text-xs">
            One or more production statistical metrics exceed threshold limits. Recommended action: ML engineers should inspect incoming documents, review OCR quality, and evaluate fine-tuning a candidate model.
          </p>
          <div className="text-[11px] bg-rose-100/70 p-2 rounded-lg font-medium text-rose-800">
            Governance Policy: Active production model (<code className="font-mono">{report.model_version}</code>) remains active in serving. Automated replacement is prevented by platform governance rules.
          </div>
        </div>
      )}

      {/* KPI Overview Grid */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-2xs flex items-center space-x-3">
          <div className="w-10 h-10 rounded-lg bg-indigo-50 border border-indigo-100 flex items-center justify-center text-indigo-600">
            <Activity className="w-5 h-5" />
          </div>
          <div>
            <p className="text-[11px] font-medium text-slate-500 uppercase tracking-wider">Overall Status</p>
            <div className="mt-0.5">
              {report ? getStatusBadge(report.overall_drift_status) : <span className="text-xs">...</span>}
            </div>
          </div>
        </div>

        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-2xs flex items-center space-x-3">
          <div className="w-10 h-10 rounded-lg bg-sky-50 border border-sky-100 flex items-center justify-center text-sky-600">
            <Layers className="w-5 h-5" />
          </div>
          <div>
            <p className="text-[11px] font-medium text-slate-500 uppercase tracking-wider">Window Samples</p>
            <p className="text-lg font-bold text-slate-800">
              {report?.total_samples ?? 0}{' '}
              <span className="text-xs font-normal text-slate-400">
                {report && report.total_samples < 30 ? '(Insufficient)' : '(Statistically Valid)'}
              </span>
            </p>
          </div>
        </div>

        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-2xs flex items-center space-x-3">
          <div className="w-10 h-10 rounded-lg bg-amber-50 border border-amber-100 flex items-center justify-center text-amber-600">
            <AlertTriangle className="w-5 h-5" />
          </div>
          <div>
            <p className="text-[11px] font-medium text-slate-500 uppercase tracking-wider">Active Alerts</p>
            <p className="text-lg font-bold text-slate-800">{report?.active_alerts_count ?? 0}</p>
          </div>
        </div>

        <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-2xs flex items-center space-x-3">
          <div className="w-10 h-10 rounded-lg bg-emerald-50 border border-emerald-100 flex items-center justify-center text-emerald-600">
            <Clock className="w-5 h-5" />
          </div>
          <div>
            <p className="text-[11px] font-medium text-slate-500 uppercase tracking-wider">Inference P95 Latency</p>
            <p className="text-lg font-bold text-slate-800">
              {report?.operational_metrics.p95_inference_latency_ms
                ? `${report.operational_metrics.p95_inference_latency_ms} ms`
                : '—'}
            </p>
          </div>
        </div>
      </div>

      {/* Operational Telemetry Summary */}
      <Card title="Production Operational Telemetry" subtitle={`Aggregated over the last ${windowDays} days`}>
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-4 text-xs">
          <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
            <span className="text-slate-400 font-medium block text-[11px]">OCR Success Rate</span>
            <span className="text-base font-bold text-slate-800">
              {report ? `${(report.operational_metrics.ocr_success_rate * 100).toFixed(1)}%` : '—'}
            </span>
            <span className="text-[10px] text-slate-400 block mt-0.5">Threshold: &ge; 90%</span>
          </div>

          <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
            <span className="text-slate-400 font-medium block text-[11px]">Extraction Success</span>
            <span className="text-base font-bold text-slate-800">
              {report ? `${(report.operational_metrics.extraction_success_rate * 100).toFixed(1)}%` : '—'}
            </span>
            <span className="text-[10px] text-slate-400 block mt-0.5">Threshold: &ge; 90%</span>
          </div>

          <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
            <span className="text-slate-400 font-medium block text-[11px]">Validation Pass Rate</span>
            <span className="text-base font-bold text-slate-800">
              {report ? `${(report.operational_metrics.validation_pass_rate * 100).toFixed(1)}%` : '—'}
            </span>
            <span className="text-[10px] text-slate-400 block mt-0.5">Baseline: 92%</span>
          </div>

          <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
            <span className="text-slate-400 font-medium block text-[11px]">Review Queue Rate</span>
            <span className="text-base font-bold text-slate-800">
              {report ? `${(report.operational_metrics.review_queue_rate * 100).toFixed(1)}%` : '—'}
            </span>
            <span className="text-[10px] text-slate-400 block mt-0.5">Baseline: 12%</span>
          </div>

          <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
            <span className="text-slate-400 font-medium block text-[11px]">Avg OCR Confidence</span>
            <span className="text-base font-bold text-slate-800">
              {report?.operational_metrics.avg_ocr_confidence
                ? `${(report.operational_metrics.avg_ocr_confidence * 100).toFixed(1)}%`
                : '—'}
            </span>
            <span className="text-[10px] text-slate-400 block mt-0.5">Baseline: 95.5%</span>
          </div>
        </div>
      </Card>

      {/* Model Performance Degradation (Pillar 4) */}
      <Card
        title="Model Performance Claim Integrity"
        subtitle="Verification against human ground-truth corrections"
      >
        <div className="p-4 bg-slate-50 rounded-xl border border-slate-200 text-xs space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-slate-800">
              Human-Reviewed Ground Truth Samples:{' '}
              <strong className="text-slate-900">
                {report?.performance.labeled_ground_truth_samples ?? 0}
              </strong>
            </span>
            {report?.performance.ground_truth_available ? (
              <span className="inline-flex items-center text-xs font-semibold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200">
                Ground Truth Verified
              </span>
            ) : (
              <span className="inline-flex items-center text-xs font-semibold text-amber-700 bg-amber-50 px-2 py-0.5 rounded border border-amber-200">
                Ground Truth Pending (N &lt; 10)
              </span>
            )}
          </div>

          <p className="text-slate-600 text-[11px] leading-relaxed">
            {report?.performance.explanation}
          </p>

          {report?.performance.ground_truth_available && (
            <div className="flex items-center space-x-6 pt-2 border-t border-slate-200 text-xs">
              <div>
                <span className="text-slate-400 text-[11px]">Measured Accuracy:</span>{' '}
                <strong className="text-slate-900">
                  {((report.performance.measured_accuracy ?? 0) * 100).toFixed(1)}%
                </strong>
              </div>
              <div>
                <span className="text-slate-400 text-[11px]">Baseline Accuracy:</span>{' '}
                <strong className="text-slate-900">100.0%</strong>
              </div>
              <div>
                <span className="text-slate-400 text-[11px]">Accuracy Delta:</span>{' '}
                <strong
                  className={
                    (report.performance.accuracy_drop ?? 0) > 0.05 ? 'text-rose-600' : 'text-emerald-600'
                  }
                >
                  -{((report.performance.accuracy_drop ?? 0) * 100).toFixed(1)}%
                </strong>
              </div>
            </div>
          )}
        </div>
      </Card>

      {/* Pillar Category Filter Tabs */}
      <div className="flex items-center space-x-2 border-b border-slate-200 pb-2 text-xs font-medium text-slate-600">
        {[
          { key: 'all', label: 'All Drift Metrics' },
          { key: 'PREDICTION_DRIFT', label: '1. Prediction Drift' },
          { key: 'INPUT_DATA_DRIFT', label: '2. Input Data Drift' },
          { key: 'OPERATIONAL_FAILURE', label: '3. Operational Failures' },
        ].map((tab) => (
          <button
            key={tab.key}
            onClick={() => setActiveTab(tab.key as any)}
            className={`px-3 py-1.5 rounded-lg transition-colors ${
              activeTab === tab.key
                ? 'bg-slate-900 text-white font-semibold'
                : 'hover:bg-slate-100 text-slate-600'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Drift Metric Cards */}
      {loading ? (
        <LoadingSpinner message="Calculating statistical drift metrics across production records..." />
      ) : filteredMetrics.length === 0 ? (
        <EmptyState
          icon={<GitBranch className="w-8 h-8 text-slate-400" />}
          title="No Drift Telemetry in Window"
          description={`No inference records found in the last ${windowDays} days. Upload documents or extend the rolling window.`}
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {filteredMetrics.map((m) => {
            const isInsufficient = m.status === 'INSUFFICIENT_DATA' || m.status === 'NO_DATA';
            return (
              <Card
                key={m.metric_name}
                title={m.metric_name.replace(/_/g, ' ').toUpperCase()}
                subtitle={`${m.category.replace(/_/g, ' ')} • Statistical Test: ${m.metric_type}`}
                action={getStatusBadge(m.status)}
              >
                <div className="space-y-3 text-xs">
                  <p className="text-slate-600 text-[11px] min-h-[30px]">{m.message}</p>

                  {/* Insufficient Data Warning Callout */}
                  {isInsufficient ? (
                    <div className="p-3 bg-amber-50/60 rounded-lg border border-amber-200 text-amber-900 text-[11px] space-y-1">
                      <p className="font-semibold flex items-center">
                        <HelpCircle className="w-3.5 h-3.5 mr-1 text-amber-600" />
                        Insufficient Sample Size
                      </p>
                      <p>
                        Current window sample count is <strong>{m.sample_count}</strong> (minimum required: <strong>{m.min_sample_size}</strong>). Per enterprise governance policy, statistical conclusions and metric values are withheld to prevent false alarms.
                      </p>
                    </div>
                  ) : (
                    <>
                      {/* Metric Numerical Results */}
                      <div className="grid grid-cols-3 gap-2 py-2 border-t border-b border-slate-100 text-xs">
                        <div>
                          <span className="text-slate-400 text-[10px] block font-medium">Calculated Value</span>
                          <span className="font-bold text-slate-900">
                            {m.calculated_value !== null && m.calculated_value !== undefined
                              ? m.calculated_value.toFixed(4)
                              : '—'}
                          </span>
                        </div>

                        <div>
                          <span className="text-slate-400 text-[10px] block font-medium">Threshold</span>
                          <span className="font-bold text-slate-700">{m.threshold}</span>
                        </div>

                        <div>
                          <span className="text-slate-400 text-[10px] block font-medium">
                            {m.p_value !== null && m.p_value !== undefined ? 'p-value' : 'Sample Size'}
                          </span>
                          <span className="font-bold text-slate-700">
                            {m.p_value !== null && m.p_value !== undefined ? m.p_value.toFixed(4) : m.sample_count}
                          </span>
                        </div>
                      </div>

                      {/* Distribution Comparison Bars (if available) */}
                      {m.distribution_comparison && m.distribution_comparison.length > 0 && (
                        <div className="space-y-2 pt-1">
                          <span className="text-[11px] font-semibold text-slate-700 block">
                            Distribution Comparison (Baseline vs Current Window)
                          </span>
                          <div className="space-y-1.5">
                            {m.distribution_comparison.map((point) => (
                              <div key={point.label} className="space-y-0.5">
                                <div className="flex items-center justify-between text-[11px]">
                                  <span className="font-medium text-slate-800">{point.label}</span>
                                  <span className="text-slate-500 text-[10px]">
                                    Ref: {(point.reference_prop * 100).toFixed(1)}% | Target: {(point.target_prop * 100).toFixed(1)}% ({point.target_count ?? 0})
                                  </span>
                                </div>
                                <div className="grid grid-cols-2 gap-1 h-2 rounded overflow-hidden">
                                  <div className="bg-slate-200 rounded-xs overflow-hidden">
                                    <div
                                      className="bg-indigo-500 h-full rounded-xs"
                                      style={{ width: `${Math.min(100, point.reference_prop * 100)}%` }}
                                    />
                                  </div>
                                  <div className="bg-slate-200 rounded-xs overflow-hidden">
                                    <div
                                      className="bg-brand-600 h-full rounded-xs"
                                      style={{ width: `${Math.min(100, point.target_prop * 100)}%` }}
                                    />
                                  </div>
                                </div>
                              </div>
                            ))}
                          </div>
                          <div className="flex items-center justify-end space-x-4 text-[10px] text-slate-400 pt-1">
                            <span className="flex items-center">
                              <span className="w-2 h-2 rounded-xs bg-indigo-500 mr-1" /> Reference
                            </span>
                            <span className="flex items-center">
                              <span className="w-2 h-2 rounded-xs bg-brand-600 mr-1" /> Production Target
                            </span>
                          </div>
                        </div>
                      )}
                    </>
                  )}
                </div>
              </Card>
            );
          })}
        </div>
      )}

      {/* Historical Drift Checks Table */}
      <Card title="Historical Drift Checks & Alert Log" subtitle="Audit trail of recorded drift evaluations">
        {history.length === 0 ? (
          <EmptyState
            title="No Drift Checks Recorded"
            description="Run an on-demand drift calculation to record historical audit entries."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-500 uppercase text-[10px] border-b border-slate-200">
                <tr>
                  <th className="px-4 py-2.5">Date / Time</th>
                  <th className="px-4 py-2.5">Metric Name</th>
                  <th className="px-4 py-2.5">Test Type</th>
                  <th className="px-4 py-2.5">Value</th>
                  <th className="px-4 py-2.5">Threshold</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">Samples</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {history.map((h) => (
                  <tr key={h.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5 text-slate-500 font-mono text-[11px]">
                      {new Date(h.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-2.5 font-semibold text-slate-800">
                      {h.metric_name}
                    </td>
                    <td className="px-4 py-2.5 text-slate-600 font-mono text-[11px]">{h.metric_type}</td>
                    <td className="px-4 py-2.5 font-bold text-slate-900">
                      {h.calculated_value !== null && h.calculated_value !== undefined
                        ? h.calculated_value.toFixed(4)
                        : '—'}
                    </td>
                    <td className="px-4 py-2.5 text-slate-500">{h.threshold}</td>
                    <td className="px-4 py-2.5">{getStatusBadge(h.status as any)}</td>
                    <td className="px-4 py-2.5 text-slate-500">{h.sample_count}</td>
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
