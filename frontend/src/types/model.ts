export type ModelLifecycleState = 'CANDIDATE' | 'APPROVED' | 'ACTIVE' | 'ARCHIVED';

export interface ModelMetrics {
  accuracy?: number | null;
  macro_precision?: number | null;
  macro_recall?: number | null;
  macro_f1?: number | null;
  inference_latency_ms?: number | null;
  per_class?: Record<string, { precision: number; recall: number; f1: number; support: number }>;
}

export interface ModelValidationCheck {
  check_name: string;
  status: 'PASSED' | 'FAILED';
  detail?: string | null;
}

export interface ModelValidationResult {
  model_name: string;
  version: string;
  passed: boolean;
  checks: ModelValidationCheck[];
  errors: string[];
  latency_ms?: number | null;
}

export interface ModelVersionItem {
  model_name: string;
  version: string;
  lifecycle_state: ModelLifecycleState;
  is_active: boolean;
  created_at: string;
  run_id?: string | null;
  parameters: Record<string, any>;
  metrics?: ModelMetrics | null;
  metrics_available: boolean;
  dataset_version?: string | null;
  dataset_note?: string | null;
  tags: Record<string, string>;
  artifact_uri?: string | null;
  validation_status?: string | null;
}

export interface ModelSummaryItem {
  model_name: string;
  task_type: string;
  description: string;
  active_version?: string | null;
  candidate_version?: string | null;
  total_versions: number;
  framework: string;
  active_metrics?: ModelMetrics | null;
  dataset_version?: string | null;
  evaluation_disclaimer: string;
}

export interface ModelListResponse {
  total: number;
  models: ModelSummaryItem[];
}

export interface ModelVersionListResponse {
  model_name: string;
  total_versions: number;
  active_version?: string | null;
  versions: ModelVersionItem[];
}

export interface ModelPromotionRequest {
  target_state: ModelLifecycleState;
  reason?: string;
}

export interface ModelRollbackRequest {
  target_version: string;
  reason?: string;
}

export interface ModelTrainRequest {
  dataset_version?: string;
  c_parameter?: number;
  max_features?: number;
  description?: string;
}
