export type POStatus = 'DRAFT' | 'ISSUED' | 'PARTIALLY_FULFILLED' | 'FULFILLED' | 'CANCELLED';
export type GRNStatus = 'RECEIVED' | 'INSPECTED' | 'PARTIALLY_ACCEPTED' | 'REJECTED';
export type MatchMode = 'TWO_WAY' | 'THREE_WAY' | 'NON_PO' | 'SERVICE';
export type ReconciliationStatus = 'PENDING_MATCH' | 'MATCHED' | 'MATCHED_WITHIN_TOLERANCE' | 'REVIEW_REQUIRED' | 'BLOCKED' | 'FAILED';
export type FindingSeverity = 'INFO' | 'WARNING' | 'ERROR' | 'CRITICAL';
export type ApprovalStatus = 'PENDING_APPROVAL' | 'APPROVED' | 'REJECTED' | 'ESCALATED' | 'CANCELLED';

export interface Vendor {
  id: number;
  vendor_code: string;
  name: string;
  tax_id?: string;
  address?: string;
  contact_email?: string;
  contact_phone?: string;
  currency: string;
  payment_terms?: string;
  is_active: boolean;
  created_at: string;
}

export interface PurchaseOrderLine {
  id: number;
  po_id: number;
  line_number: number;
  item_code?: string;
  description: string;
  quantity: number;
  unit_price: number;
  uom: string;
  line_total: number;
  tax_rate?: number;
  discount_amount?: number;
  received_quantity: number;
  invoiced_quantity: number;
}

export interface PurchaseOrder {
  id: number;
  po_number: string;
  vendor_id?: number;
  vendor_name: string;
  order_date: string;
  expected_delivery_date?: string;
  status: POStatus;
  currency: string;
  subtotal: number;
  tax_amount: number;
  freight_amount: number;
  discount_amount: number;
  total_amount: number;
  payment_terms?: string;
  notes?: string;
  lines: PurchaseOrderLine[];
  created_at: string;
}

export interface GoodsReceiptLine {
  id: number;
  grn_id: number;
  po_line_id?: number;
  line_number: number;
  item_code?: string;
  description: string;
  received_quantity: number;
  accepted_quantity: number;
  rejected_quantity: number;
  uom: string;
  rejection_reason?: string;
}

export interface GoodsReceipt {
  id: number;
  grn_number: string;
  po_id?: number;
  po_number?: string;
  vendor_id?: number;
  vendor_name?: string;
  receipt_date: string;
  carrier_tracking_number?: string;
  delivery_note_ref?: string;
  status: GRNStatus;
  notes?: string;
  lines: GoodsReceiptLine[];
  created_at: string;
}

export interface MatchingToleranceConfig {
  price_tolerance_absolute: number;
  price_tolerance_percentage: number;
  quantity_tolerance_units: number;
  quantity_tolerance_percentage: number;
  total_amount_tolerance_absolute: number;
  tax_tolerance_absolute: number;
  allow_over_delivery: boolean;
  over_delivery_tolerance_percentage: number;
  require_receipt_for_goods: boolean;
  allow_non_po_invoices: boolean;
  auto_stp_threshold_amount: number;
}

export interface ReconciliationFinding {
  id: number;
  reconciliation_run_id: number;
  finding_code: string;
  rule_id: string;
  rule_version: string;
  severity: FindingSeverity;
  title: string;
  description: string;
  invoice_id?: number;
  invoice_line_id?: number;
  po_id?: number;
  po_line_id?: number;
  grn_id?: number;
  grn_line_id?: number;
  expected_value?: string;
  actual_value?: string;
  variance_amount?: number;
  variance_percentage?: number;
  tolerance_threshold?: string;
  is_review_required: boolean;
  source_evidence?: Record<string, any>;
  recommended_action?: string;
  created_at: string;
}

export interface ReconciliationRun {
  id: number;
  run_number: string;
  invoice_id: number;
  po_id?: number;
  grn_id?: number;
  match_mode: MatchMode;
  status: ReconciliationStatus;
  ruleset_version: string;
  rules_applied_snapshot?: Record<string, any>;
  input_summary_snapshot?: Record<string, any>;
  execution_duration_ms?: number;
  summary?: string;
  findings: ReconciliationFinding[];
  created_at: string;
}

export interface APDecisionHistory {
  id: number;
  approval_case_id: number;
  user_id?: number;
  action: string;
  comment: string;
  justification_category?: string;
  previous_status: string;
  new_status: string;
  created_at: string;
}

export interface APApprovalCase {
  id: number;
  case_number: string;
  invoice_id: number;
  reconciliation_run_id: number;
  status: ApprovalStatus;
  approval_tier: string;
  required_approver_role: string;
  total_variance_amount: number;
  priority: string;
  assigned_to_user_id?: number;
  final_decision?: string;
  final_decision_at?: string;
  decision_history: APDecisionHistory[];
  created_at: string;
  updated_at?: string;
}
