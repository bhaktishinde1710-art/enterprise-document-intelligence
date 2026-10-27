export interface HyperparametersConfig {
  C?: number;
  max_iter?: number;
  ngram_min?: number;
  ngram_max?: number;
  max_features?: number;
}

export interface TriggerRetrainingRequest {
  model_name?: string;
  dataset_version?: string;
  include_review_corrections?: boolean;
  hyperparameters?: HyperparametersConfig;
}

export interface ValidationCheck {
  name: string;
  passed: boolean;
  message: string;
}

export interface ValidationReport {
  passed: boolean;
  train_samples: number;
  val_samples: number;
  test_samples: number;
  corrections_incorporated: number;
  sensitive_excluded: number;
  class_distribution: Record<string, number>;
  checks: ValidationCheck[];
}

export interface PerClassMetric {
  precision: number;
  recall: number;
  f1: number;
  support: number;
}

export interface ConfusionMatrixData {
  labels: string[];
  matrix: number[][];
}

export interface EvaluationMetrics {
  test_accuracy: number;
  test_macro_precision: number;
  test_macro_recall: number;
  test_macro_f1: number;
  per_class: Record<string, PerClassMetric>;
  confusion_matrix: ConfusionMatrixData;
  validation_metrics?: Record<string, number>;
}

export interface CriteriaBreakdown {
  criterion: string;
  passed: boolean;
  actual_delta?: number;
  actual_macro_f1?: number;
}

export interface BaselineComparison {
  acceptance_status: 'PENDING' | 'MEETS_CRITERIA' | 'INFERIOR_CANDIDATE' | 'FAILED';
  meets_criteria: boolean;
  delta_macro_f1: number;
  delta_accuracy: number;
  criteria_breakdown: CriteriaBreakdown[];
  baseline_metrics: EvaluationMetrics;
  candidate_metrics: EvaluationMetrics;
}

export interface RetrainingJob {
  id: number;
  job_id: string;
  model_name: string;
  base_version_tag: string;
  candidate_version_tag?: string | null;
  dataset_version: string;
  include_review_corrections: boolean;
  corrections_count: number;
  status:
    | 'PENDING'
    | 'DATA_VALIDATION'
    | 'TRAINING'
    | 'EVALUATING'
    | 'CANDIDATE_REGISTRATION'
    | 'COMPLETED'
    | 'FAILED'
    | 'CANCELLED';
  current_step: string;
  parameters?: Record<string, any> | null;
  validation_report?: ValidationReport | null;
  evaluation_metrics?: EvaluationMetrics | null;
  baseline_comparison?: BaselineComparison | null;
  acceptance_status: 'PENDING' | 'MEETS_CRITERIA' | 'INFERIOR_CANDIDATE' | 'FAILED';
  approval_status: 'PENDING_REVIEW' | 'APPROVED' | 'REJECTED' | 'NOT_APPLICABLE';
  approval_notes?: string | null;
  rejection_reason?: string | null;
  approved_by_id?: number | null;
  approved_at?: string | null;
  error_message?: string | null;
  mlflow_run_id?: string | null;
  duration_seconds?: number | null;
  triggered_by_id?: number | null;
  created_at: string;
  updated_at?: string | null;
  completed_at?: string | null;
}

export interface RetrainingJobListResponse {
  total: number;
  items: RetrainingJob[];
}

export interface CorrectionsSummary {
  total_approved_corrections: number;
  eligible_training_corrections: number;
  by_document_type: Record<string, number>;
  by_field_name: Record<string, number>;
  sensitive_excluded_count: number;
}
