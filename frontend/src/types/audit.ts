export interface AuditLogItem {
  id: number;
  user_id?: number | null;
  actor_username?: string | null;
  action: string;
  resource_type: string;
  resource_id?: string | null;
  outcome: string;
  correlation_id?: string | null;
  details?: string | null;
  ip_address?: string | null;
  user_agent?: string | null;
  timestamp: string;
}

export interface AuditLogListResponse {
  total: number;
  items: AuditLogItem[];
  page: number;
  page_size: number;
  total_pages: number;
}

export interface AuditLogSummaryResponse {
  total_events: number;
  outcomes: Record<string, number>;
  top_actions: Array<{ action: string; count: number }>;
  recent_failures: number;
}

export interface AuditFilterParams {
  actor_id?: number;
  actor_username?: string;
  action?: string;
  resource_type?: string;
  resource_id?: string;
  outcome?: string;
  correlation_id?: string;
  date_from?: string;
  date_to?: string;
  search?: string;
  page?: number;
  page_size?: number;
}
