export interface HealthResponse {
  status: 'healthy' | 'degraded' | 'unhealthy';
  database: 'connected' | 'disconnected';
  engine?: string | null;
  latency_ms?: number | null;
  environment: string;
  version: string;
  error?: string | null;
}

export type DriftStatus = 'NORMAL' | 'WARNING' | 'DRIFT_DETECTED' | 'INSUFFICIENT_DATA' | 'NO_DATA';

export type DriftCategory =
  | 'INPUT_DATA_DRIFT'
  | 'PREDICTION_DRIFT'
  | 'OPERATIONAL_FAILURE'
  | 'PERFORMANCE_DEGRADATION';

export interface MetricDistributionPoint {
  label: string;
  reference_prop: number;
  target_prop: number;
  reference_count?: number | null;
  target_count?: number | null;
}

export interface DriftMetricResult {
  metric_name: string;
  metric_type: 'PSI' | 'KS_TEST' | 'CHI_SQUARE' | 'THRESHOLD' | string;
  category: DriftCategory;
  status: DriftStatus;
  calculated_value?: number | null;
  threshold: number;
  p_value?: number | null;
  sample_count: number;
  min_sample_size: number;
  is_drift_detected: boolean;
  baseline_version: string;
  target_window: string;
  message: string;
  distribution_comparison?: MetricDistributionPoint[] | null;
  details?: Record<string, any> | null;
}

export interface OperationalMetricsSummary {
  total_documents_processed: number;
  ocr_success_rate: number;
  extraction_success_rate: number;
  validation_pass_rate: number;
  review_queue_rate: number;
  avg_ocr_confidence?: number | null;
  avg_classification_confidence?: number | null;
  avg_inference_latency_ms?: number | null;
  p95_inference_latency_ms?: number | null;
  avg_ocr_latency_ms?: number | null;
}

export interface PerformanceDegradationSummary {
  labeled_ground_truth_samples: number;
  ground_truth_available: boolean;
  measured_accuracy?: number | null;
  baseline_accuracy: number;
  accuracy_drop?: number | null;
  explanation: string;
}

export interface DriftReportResponse {
  window_days: number;
  start_date: string;
  end_date: string;
  model_version: string;
  dataset_version: string;
  total_samples: number;
  overall_drift_status: DriftStatus;
  active_alerts_count: number;
  operational_metrics: OperationalMetricsSummary;
  metrics: DriftMetricResult[];
  performance: PerformanceDegradationSummary;
  reference_version_info: Record<string, any>;
}

export interface DriftMetricItem {
  id: number;
  metric_name: string;
  metric_type: string;
  category?: string | null;
  calculated_value?: number | null;
  threshold: number;
  p_value?: number | null;
  status: string;
  baseline_window?: string | null;
  target_window?: string | null;
  sample_count: number;
  created_at: string;
}

export interface DriftHistoryResponse {
  total: number;
  items: DriftMetricItem[];
}

export interface TriggerDriftCheckRequest {
  window_days?: number;
  save_to_db?: boolean;
  model_version?: string;
}

export interface AuditLogItem {
  id: number;
  user_id?: number | null;
  action: string;
  resource_type: string;
  resource_id?: string | null;
  details?: string | null;
  ip_address?: string | null;
  user_agent?: string | null;
  timestamp: string;
}
