export type WorkflowState =
  | 'RECEIVED'
  | 'EXTRACTED'
  | 'RECONCILED'
  | 'REVIEW_REQUIRED'
  | 'READY_FOR_APPROVAL'
  | 'APPROVED'
  | 'REJECTED'
  | 'MISSING_INFO'
  | 'FAILED'
  | 'CANCELLED'
  | 'DUPLICATE_SUSPECTED'
  | 'SYNC_PENDING'
  | 'SYNC_FAILED'
  | 'CLOSED';

export type OutboxStatus = 'PENDING' | 'SENT' | 'FAILED' | 'DEAD_LETTER';

export interface WorkflowEvent {
  id: number;
  workflow_case_id: number;
  user_id?: number | null;
  actor_type: string;
  from_state: string;
  to_state: string;
  action: string;
  rationale: string;
  evidence_refs?: Record<string, any> | null;
  created_at: string;
}

export interface ApprovalPolicy {
  id: number;
  policy_name: string;
  description?: string | null;
  tenant_id: string;
  is_active: boolean;
  min_amount: number;
  max_amount?: number | null;
  max_price_variance_percentage: number;
  max_quantity_variance_percentage: number;
  allow_non_po: boolean;
  require_grn_for_goods: boolean;
  require_vendor_verification: boolean;
  required_approver_role: string;
  required_approvals_count: number;
  prevent_self_approval: boolean;
  escalation_timeout_hours: number;
  auto_escalate_role?: string | null;
  created_at: string;
  updated_at?: string | null;
}

export interface WorkflowCase {
  id: number;
  case_number: string;
  tenant_id: string;
  created_by_user_id?: number | null;
  invoice_id: number;
  reconciliation_run_id?: number | null;
  policy_id?: number | null;
  current_state: WorkflowState;
  previous_state?: string | null;
  assigned_to_user_id?: number | null;
  severity: 'INFO' | 'WARNING' | 'ERROR' | 'CRITICAL';
  priority: string;
  total_amount: number;
  currency: string;
  total_variance_amount: number;
  required_approvals_count: number;
  approvals_received_count: number;
  required_role: string;
  evidence_snapshot?: Record<string, any> | null;
  discrepancy_refs?: Array<Record<string, any>> | null;
  version: number;
  created_at: string;
  updated_at?: string | null;
  resolved_at?: string | null;
  escalated_at?: string | null;
  events: WorkflowEvent[];
}

export interface WorkflowCaseListResponse {
  items: WorkflowCase[];
  total: number;
  page: number;
  page_size: number;
}

export interface WorkflowTransitionRequest {
  target_state: WorkflowState;
  expected_version: number;
  rationale: string;
  evidence_refs?: Record<string, any>;
}

export interface WorkflowDecisionRequest {
  action: 'APPROVE' | 'REJECT' | 'REQUEST_INFO' | 'ESCALATE';
  comment: string;
  expected_version: number;
  evidence_refs?: Record<string, any>;
}

export interface WorkflowAssignRequest {
  assigned_to_user_id: number;
  expected_version: number;
}
