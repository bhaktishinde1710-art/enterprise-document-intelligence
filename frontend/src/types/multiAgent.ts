export type AgentPersona =
  | 'CHIEF_CONTROLLER'
  | 'RECONCILIATION_SPECIALIST'
  | 'PROCUREMENT_SPECIALIST'
  | 'FRAUD_RISK_SPECIALIST';

export type RiskLevel = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';

export type RecommendationType =
  | 'AUTO_APPROVE'
  | 'HUMAN_REVIEW'
  | 'ESCALATE_LEGAL'
  | 'REJECT_FRAUD';

export type FindingSeverity = 'INFO' | 'WARNING' | 'ERROR' | 'CRITICAL';

export interface SpecialistFinding {
  finding_uuid: string;
  persona: string;
  finding_type: string;
  severity: FindingSeverity;
  title: string;
  description: string;
  confidence: number;
  financial_impact?: number;
  evidence_citations?: Array<Record<string, any>>;
  metrics_payload?: Record<string, any>;
  created_at: string;
}

export interface AgentDelegationMessage {
  message_uuid: string;
  from_persona: string;
  to_persona: string;
  message_type: string;
  content: string;
  structured_payload?: Record<string, any>;
  created_at: string;
}

export interface MultiAxisRiskBreakdown {
  reconciliation_risk: number;
  procurement_risk: number;
  fraud_risk: number;
  operational_risk: number;
  top_risk_driver: string;
  notes?: string;
}

export interface MultiAgentInvestigationRequest {
  case_id?: number;
  document_id?: number;
  invoice_number?: string;
  vendor_code?: string;
  focus_areas?: string[];
  strictness_level?: 'STANDARD' | 'STRICT' | 'RELAXED';
  human_instruction?: string;
}

export interface MultiAgentSession {
  id: number;
  session_uuid: string;
  tenant_id: string;
  case_id?: number;
  document_id?: number;
  status: string;
  composite_risk_score: number;
  risk_level: RiskLevel;
  confidence_score: number;
  recommendation: RecommendationType;
  executive_summary?: string;
  reconciliation_risk_score?: number;
  procurement_risk_score?: number;
  fraud_risk_score?: number;
  operational_risk_score?: number;
  risk_breakdown: MultiAxisRiskBreakdown;
  consensus_notes?: string;
  iterations_count: number;
  duration_ms?: number;
  created_at: string;
  updated_at?: string;
  findings_count: number;
  findings: SpecialistFinding[];
  messages: AgentDelegationMessage[];
}

export interface MultiAgentExecutiveDossier {
  session_uuid: string;
  case_id?: number;
  document_id?: number;
  generated_at: string;
  composite_risk_score: number;
  risk_level: RiskLevel;
  recommendation: RecommendationType;
  total_financial_exposure: number;
  executive_summary: string;
  critical_findings: SpecialistFinding[];
  warning_findings: SpecialistFinding[];
  reconciliation_analysis: Record<string, any>;
  procurement_compliance_analysis: Record<string, any>;
  fraud_intelligence_analysis: Record<string, any>;
  suggested_action_plan: string[];
}

export interface MultiAgentChatRequest {
  session_uuid?: string;
  case_id?: number;
  message: string;
  target_persona?: AgentPersona | string;
}

export interface MultiAgentChatResponse {
  session_uuid: string;
  replying_persona: string;
  message: string;
  delegations: AgentDelegationMessage[];
  active_risk_level: string;
  recommendation: string;
}

export interface SpecialistCatalogItem {
  persona: string;
  name: string;
  title: string;
  description: string;
  domain: string;
  primary_capabilities: string[];
  is_active: boolean;
}
