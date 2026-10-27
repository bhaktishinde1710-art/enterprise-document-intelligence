export type RiskLevel = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
export type FindingSeverity = 'INFO' | 'WARNING' | 'ERROR' | 'CRITICAL';
export type RecommendationType =
  | 'AUTO_APPROVE'
  | 'HUMAN_REVIEW'
  | 'ESCALATE_LEGAL'
  | 'REJECT_FRAUD';
export type ResolutionStatus = 'OPEN' | 'IN_REVIEW' | 'RESOLVED' | 'ESCALATED';
export type ResolutionDecision =
  | 'APPROVE_MANUAL'
  | 'REJECT'
  | 'CREDIT_NOTE_REQUESTED'
  | 'DISPUTED';

export interface SpecialistFinding {
  finding_uuid: string;
  persona: string;
  finding_type: string;
  severity: FindingSeverity;
  title: string;
  description: string;
  confidence: number;
  financial_impact?: number | null;
  evidence_citations?: Record<string, any>;
  created_at: string;
}

export interface AgentStatus {
  agent_name: string;
  persona: string;
  description: string;
  status: string;
  timeout_seconds: number;
  version: string;
  governance: string;
}

export interface InvestigationSessionSummary {
  id: number;
  session_uuid: string;
  tenant_id: string;
  status: string;
  composite_risk_score: number;
  risk_level: RiskLevel;
  recommendation: RecommendationType;
  executive_summary?: string;
  reconciliation_risk_score: number;
  procurement_risk_score: number;
  fraud_risk_score: number;
  operational_risk_score: number;
  resolution_status: ResolutionStatus | string;
  resolution_decision?: ResolutionDecision | string | null;
  assigned_to_user_id?: number | null;
  duration_ms?: number | null;
  created_at: string;
  updated_at?: string;
}

export interface InvestigationTask {
  task_id: string;
  title: string;
  assigned_role: string;
  priority: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
  status: string;
  description: string;
}

export interface InvestigationDraftMessage {
  message_id: string;
  recipient_type: string;
  recipient: string;
  subject: string;
  body: string;
  requires_human_authorization: boolean;
  status: string;
}

export interface AgentExecutionStatusInfo {
  persona: string;
  status: 'SUCCESS' | 'FAILED' | 'SKIPPED';
  duration_ms: number;
  risk_score: number;
  data_sufficiency: 'SUFFICIENT' | 'PARTIAL' | 'INSUFFICIENT';
  findings_count: number;
  error_message?: string | null;
}

export interface AuditTrailStep {
  step: string;
  timestamp: string;
  details?: string;
  duration_ms?: number;
  status?: string;
  risk_score?: number;
  [key: string]: any;
}

export interface InvestigationSessionDetail extends InvestigationSessionSummary {
  findings: SpecialistFinding[];
  agent_execution_statuses?: Record<string, AgentExecutionStatusInfo>;
  tasks?: InvestigationTask[];
  audit_trail?: AuditTrailStep[];
  risk_breakdown?: {
    reconciliation_risk: number;
    procurement_risk: number;
    fraud_risk: number;
    operational_risk: number;
    composite_score: number;
    risk_level: string;
  };
  resolution_notes?: string | null;
  resolved_at?: string | null;
  resolved_by_user_id?: number | null;
}

export interface InvestigationListResponse {
  items: InvestigationSessionSummary[];
  total: number;
  page: number;
  page_size: number;
}

export interface InvestigationStartRequest {
  invoice_id?: number;
  document_id?: number;
  case_id?: number;
  strictness?: 'LENIENT' | 'STANDARD' | 'STRICT';
  price_tolerance_pct?: number;
  qty_tolerance_pct?: number;
  amount_tolerance?: number;
}

export interface InvestigationAssignRequest {
  assigned_to_user_id: number;
}

export interface InvestigationReviewRequest {
  review_notes: string;
  missing_docs?: string[];
}

export interface InvestigationResolveRequest {
  decision: ResolutionDecision | string;
  notes: string;
}
