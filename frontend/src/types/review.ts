export type ReviewPriority = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
export type ReviewStatus = 'PENDING' | 'IN_REVIEW' | 'APPROVED' | 'REJECTED';
export type ReviewTriggerType =
  | 'LOW_CONFIDENCE'
  | 'VALIDATION_ERROR'
  | 'VALIDATION_REVIEW_REQUIRED'
  | 'MISSING_REQUIRED_FIELDS'
  | 'DEGRADED_OCR'
  | 'CONFLICTING_EVIDENCE'
  | 'MANUAL_FLAG';

export type ReviewActionType =
  | 'QUEUED'
  | 'ASSIGNED'
  | 'UNASSIGNED'
  | 'STATUS_CHANGED'
  | 'CORRECTION_SUBMITTED'
  | 'COMMENT_ADDED'
  | 'APPROVED'
  | 'APPROVED_WITH_OVERRIDE'
  | 'REJECTED';

export interface ReviewQueueItem {
  id: number;
  document_id: number;
  document_uuid: string;
  filename: string;
  document_type: string;
  priority: ReviewPriority;
  reason: string;
  status: ReviewStatus;
  trigger_type?: ReviewTriggerType | null;
  confidence_score?: number | null;
  assigned_to_id?: number | null;
  assigned_to_name?: string | null;
  reviewed_by_id?: number | null;
  reviewed_by_name?: string | null;
  reviewer_comments?: string | null;
  rejection_reason?: string | null;
  resolution_notes?: string | null;
  reviewed_at?: string | null;
  corrections_count: number;
  created_at: string;
  updated_at: string;
}

export interface ReviewQueueListResponse {
  items: ReviewQueueItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ReviewQueueStats {
  pending_count: number;
  in_review_count: number;
  approved_count: number;
  rejected_count: number;
  total_active: number;
  critical_priority_count: number;
  high_priority_count: number;
  medium_priority_count: number;
  low_priority_count: number;
  avg_confidence: number;
  corrections_count: number;
}

export interface ReviewCorrectionItem {
  id: number;
  review_id: number;
  field_name: string;
  original_value?: string | null;
  corrected_value: string;
  reason?: string | null;
  is_training_candidate: boolean;
  reviewed_by_id: number;
  reviewed_by_name?: string | null;
  created_at: string;
}

export interface ReviewHistoryItem {
  id: number;
  review_id: number;
  document_id: number;
  action: ReviewActionType | string;
  previous_status?: string | null;
  new_status?: string | null;
  performed_by_id?: number | null;
  performed_by_name?: string | null;
  notes?: string | null;
  details?: Record<string, any> | null;
  created_at: string;
}

export interface ReviewDetailResponse {
  review: ReviewQueueItem;
  document: {
    id: number;
    document_id: string;
    filename: string;
    original_filename: string;
    file_type: string;
    file_size_bytes: number;
    status: string;
    ocr_page_count: number;
    ocr_confidence?: number | null;
    created_at?: string | null;
  };
  classification?: {
    predicted_type: string;
    confidence: number;
    probabilities?: Record<string, number>;
    classification_status?: string;
  } | null;
  extraction?: {
    type: string;
    details?: Record<string, any>;
    fields?: Array<{
      field_name: string;
      field_value?: string | null;
      confidence?: number;
      is_valid?: boolean;
      validation_error?: string | null;
      bbox?: number[] | null;
    }>;
    clauses?: Array<{
      clause_type: string;
      clause_text: string;
      risk_level: string;
      confidence?: number;
      requires_human_attention?: boolean;
    }>;
    form_fields?: Array<{
      field_label: string;
      field_value?: string | null;
      field_type: string;
      is_required: boolean;
      completion_status: string;
      confidence?: number;
    }>;
  } | null;
  validation?: {
    overall_status: string;
    requires_review: boolean;
    total_rules: number;
    passed_rules: number;
    warning_rules: number;
    review_required_rules: number;
    error_rules: number;
    results: Array<{
      rule_code: string;
      rule_name: string;
      severity: string;
      status: string;
      message: string;
      field_name?: string | null;
      actual_value?: string | null;
      expected_value?: string | null;
      details?: Record<string, any> | null;
    }>;
  } | null;
  corrections: ReviewCorrectionItem[];
  history: ReviewHistoryItem[];
  ocr_raw_text?: string | null;
  has_pii?: boolean;
  pii_detected_count?: number;
  pii_status?: string | null;
  pii_detections?: Array<{
    id: number;
    pii_type: string;
    original_text: string;
    redacted_text: string;
    mask_preview?: string;
    confidence: number;
    status: string;
    detection_method: string;
    page_number: number;
    bounding_box?: number[] | null;
    is_redacted: boolean;
    notes?: string | null;
  }> | null;
}

export interface ReviewQueryParams {
  page?: number;
  page_size?: number;
  status?: string;
  priority?: string;
  document_type?: string;
  assigned_to_id?: number;
  search?: string;
  sort_by?: string;
  sort_order?: 'asc' | 'desc';
}

export interface ReviewCorrectionCreate {
  field_name: string;
  original_value?: string | null;
  corrected_value: string;
  reason?: string | null;
  is_training_candidate?: boolean;
}

export interface ReviewAssignRequest {
  reviewer_id?: number | null;
  self_assign?: boolean;
}

export interface ReviewCommentRequest {
  comment: string;
}

export interface ReviewApproveRequest {
  comments?: string | null;
  resolution_notes?: string | null;
}

export interface ReviewRejectRequest {
  rejection_reason: string;
  comments?: string | null;
}
