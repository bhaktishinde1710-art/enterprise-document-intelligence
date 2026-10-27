export type CitationType =
  | 'VERIFIED_SOURCE_FACT'
  | 'DETERMINISTIC_VALIDATION_RESULT'
  | 'AGENT_EXPLANATION'
  | 'RECOMMENDATION_AWAITING_REVIEW';

export interface DocumentCitation {
  citation_type: CitationType;
  document_id: string;
  filename?: string;
  page_number?: number;
  field_name?: string;
  bounding_box?: number[];
  snippet?: string;
  confidence?: number;
}

export interface ToolCallRecord {
  tool_name: string;
  arguments: Record<string, any>;
  call_id?: string;
}

export interface ToolResultRecord {
  tool_name: string;
  call_id?: string;
  success: boolean;
  data?: any;
  error?: string;
  execution_time_ms?: number;
}

export type AgentMessageRole = 'USER' | 'ASSISTANT' | 'SYSTEM' | 'TOOL';

export interface AgentMessage {
  id: number;
  message_uuid: string;
  conversation_id: number;
  role: AgentMessageRole;
  content: string;
  thought_process?: string;
  citations: DocumentCitation[];
  tool_calls: ToolCallRecord[];
  tool_results: ToolResultRecord[];
  tokens_used?: number;
  latency_ms?: number;
  created_at: string;
}

export interface AgentConversation {
  id: number;
  conversation_uuid: string;
  user_id: number;
  tenant_id: string;
  title: string;
  is_archived: boolean;
  message_count: number;
  created_at: string;
  updated_at?: string;
  metadata?: Record<string, any>;
}

export interface AgentConversationDetail extends AgentConversation {
  messages: AgentMessage[];
}

export interface AgentConversationListResponse {
  total: number;
  page: number;
  page_size: number;
  conversations: AgentConversation[];
}

export type AgentTaskStatus = 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'CANCELLED';

export interface AgentTask {
  id: number;
  task_uuid: string;
  conversation_id?: number;
  user_id: number;
  tenant_id: string;
  task_type: string;
  status: AgentTaskStatus;
  iterations_count: number;
  duration_ms?: number;
  result?: Record<string, any>;
  error_message?: string;
  created_at: string;
  completed_at?: string;
}

export interface ToolDefinition {
  name: string;
  description: string;
  parameters_schema: Record<string, any>;
  requires_permission?: string;
  is_sensitive: boolean;
}

export interface SendMessagePayload {
  content: string;
  system_instructions?: string;
  async_mode?: boolean;
}
