export interface TenantItem {
  id: number;
  tenant_id: string;
  name: string;
  slug: string;
  deployment_profile: 'SAAS' | 'PRIVATE' | string;
  is_active: boolean;
  is_suspended: boolean;
  suspension_reason?: string | null;
  max_users: number;
  max_documents_per_month: number;
  max_storage_bytes: number;
  rate_limit_per_minute: number;
  data_retention_days: number;
  settings: Record<string, any>;
  created_at: string;
  updated_at: string;
}

export interface TenantUsageMetrics {
  tenant_id: string;
  tenant_name: string;
  total_documents_count: number;
  monthly_documents_count: number;
  max_documents_per_month: number;
  total_storage_bytes: number;
  max_storage_bytes: number;
  storage_usage_percent: number;
  active_users_count: number;
  max_users: number;
  is_suspended: boolean;
  rate_limit_per_minute: number;
  data_retention_days: number;
}

export interface TenantMembershipItem {
  id: number;
  tenant_id: string;
  user_id: number;
  username: string;
  email: string;
  tenant_role: string;
  is_default: boolean;
  is_active: boolean;
  created_at: string;
}

export interface SupportAccessSessionItem {
  id: number;
  session_uuid: string;
  tenant_id: string;
  admin_user_id: number;
  admin_username: string;
  reason: string;
  ticket_reference?: string | null;
  is_active: boolean;
  expires_at: string;
  created_at: string;
}

export interface TenantCreatePayload {
  tenant_id: string;
  name: string;
  slug: string;
  deployment_profile?: string;
  max_users?: number;
  max_documents_per_month?: number;
  max_storage_bytes?: number;
  rate_limit_per_minute?: number;
  data_retention_days?: number;
  settings?: Record<string, any>;
}

export interface SupportAccessRequestPayload {
  reason: string;
  ticket_reference?: string;
  duration_minutes?: number;
}
