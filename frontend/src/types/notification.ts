export type NotificationType =
  | 'INVOICE_OVERDUE'
  | 'INVOICE_DUE_REMINDER'
  | 'CONTRACT_EXPIRATION'
  | 'CONTRACT_EXPIRATION_REMINDER'
  | 'CONTRACT_RENEWAL'
  | 'CONTRACT_NOTICE_PERIOD'
  | 'FORM_DEADLINE'
  | 'FORM_DEADLINE_REMINDER'
  | 'DEADLINE_OVERDUE'
  | 'DEADLINE_REMINDER'
  | 'DEADLINE_COMPLETED'
  | 'REVIEW_ASSIGNED'
  | 'MODEL_DRIFT'
  | 'VALIDATION_ERROR'
  | 'SYSTEM';

export interface NotificationItem {
  id: number;
  user_id?: number | null;
  title: string;
  message: string;
  notification_type: NotificationType;
  reference_document_id?: number | null;
  is_read: boolean;
  trigger_days_remaining?: number | null;
  channel: string;
  link_url?: string | null;
  document_title?: string | null;
  created_at: string;
}

export interface NotificationListResponse {
  total: number;
  unread_count: number;
  items: NotificationItem[];
  page: number;
  page_size: number;
}

export interface UnreadCountResponse {
  unread_count: number;
}
