export type DeadlineStatus = 'OVERDUE' | 'UPCOMING' | 'COMPLETED' | 'UNCERTAIN';

export type DeadlineType =
  | 'INVOICE_DUE'
  | 'CONTRACT_EXPIRATION'
  | 'CONTRACT_RENEWAL'
  | 'CONTRACT_NOTICE_PERIOD'
  | 'FORM_SUBMISSION';

export interface DeadlineItem {
  id: string;
  document_id: number;
  document_code: string;
  document_title: string;
  document_type: string;
  deadline_type: DeadlineType;
  target_entity?: string | null;
  deadline_date?: string | null;
  days_remaining?: number | null;
  status: DeadlineStatus;
  confidence?: number | null;
  is_overdue: boolean;
  is_uncertain: boolean;
  amount?: number | null;
  currency?: string | null;
  link_url: string;
  notice_period_days?: number | null;
  last_notification_days?: number | null;
  is_completed: boolean;
  details?: Record<string, any>;
}

export interface DeadlineListResponse {
  total: number;
  overdue_count: number;
  upcoming_count: number;
  completed_count: number;
  uncertain_count: number;
  items: DeadlineItem[];
  page: number;
  page_size: number;
}

export interface DeadlineSummaryResponse {
  total: number;
  overdue_count: number;
  upcoming_count: number;
  upcoming_7_days: number;
  upcoming_30_days: number;
  completed_count: number;
  uncertain_count: number;
  scheduler_running: boolean;
  last_scheduler_run?: string | null;
}

export interface DeadlineFilterParams {
  status?: string;
  document_type?: string;
  date_from?: string;
  date_to?: string;
  page?: number;
  page_size?: number;
}

export interface DeadlineSettings {
  reminder_intervals: number[];
  email_alerts_enabled: boolean;
  scheduler_enabled: boolean;
  scheduler_interval_minutes: number;
  scheduler_running: boolean;
  last_run_at?: string | null;
  next_run_at?: string | null;
}
