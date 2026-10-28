export interface CopilotCitation {
  source_type: 'DOCUMENT_CHUNK' | 'DOCUMENT' | 'INVESTIGATION' | 'INVESTIGATION_FINDING' | 'INVOICE' | 'CONTRACT_CLAUSE' | 'SUPPLIER';
  document_id?: string;
  filename?: string;
  page_number?: number;
  section?: string;
  source_record_id?: string;
  excerpt?: string;
}

export interface CopilotEvidenceItem {
  finding?: string;
  agent?: string;
  severity?: string;
  financial_impact?: number;
  invoice_number?: string;
  [key: string]: any;
}

export interface CopilotAgentExecution {
  agent_or_tool: string;
  status: 'SUCCESS' | 'FAILED' | 'PENDING';
  execution_time_ms: number;
  error?: string;
}

export interface CopilotMessage {
  id?: number;
  message_uuid: string;
  role: 'user' | 'assistant' | 'system' | 'tool';
  content: string;
  thought_process?: string;
  citations: CopilotCitation[];
  evidence: CopilotEvidenceItem[];
  tool_calls?: any[];
  agent_executions?: CopilotAgentExecution[];
  tokens_used?: number;
  latency_ms?: number;
  created_at: string;
}

export interface CopilotConversationSummary {
  id: number;
  conversation_uuid: string;
  tenant_id: string;
  title: string;
  is_archived: boolean;
  message_count: number;
  created_at: string;
  updated_at?: string;
}

export interface CopilotConversationDetail extends CopilotConversationSummary {
  messages: CopilotMessage[];
}

export interface CopilotConversationListResponse {
  total: number;
  page: number;
  page_size: number;
  conversations: CopilotConversationSummary[];
}

export interface CopilotHealthResponse {
  status: 'healthy' | 'limited_mode';
  provider: string;
  is_available: boolean;
  status_message: string;
  chat_model: string;
  embedding_model: string;
  is_local_inference: boolean;
  latency_ms?: number;
}
