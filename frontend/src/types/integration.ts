export interface APIKeyItem {
  id: number;
  name: string;
  key_prefix: string;
  tenant_id: string;
  role: string;
  scopes: string[];
  is_active: boolean;
  expires_at?: string | null;
  created_at: string;
  last_used_at?: string | null;
}

export interface APIKeyCreatedResponse extends APIKeyItem {
  raw_key: string;
}

export interface WebhookSubscriptionItem {
  id: number;
  subscription_uuid: string;
  tenant_id: string;
  target_url: string;
  secret_key: string;
  event_types: string[];
  is_active: boolean;
  consecutive_failure_count: number;
  max_consecutive_failures: number;
  disabled_reason?: string | null;
  description?: string | null;
  created_at: string;
  updated_at: string;
}

export interface WebhookDeliveryAttemptItem {
  id: number;
  delivery_uuid: string;
  subscription_id: number;
  event_id: string;
  event_type: string;
  attempt_number: number;
  status: 'SUCCESS' | 'FAILED' | 'PENDING';
  http_status_code?: number | null;
  latency_ms?: number | null;
  error_message?: string | null;
  created_at: string;
  request_payload?: Record<string, any> | null;
  response_body_preview?: string | null;
}

export interface ERPConnectorItem {
  connector_id: string;
  display_name: string;
  is_mock: boolean;
}

export interface ERPSyncResponse {
  connector_id: string;
  tenant_id: string;
  sync_type: string;
  records_synced: number;
  details: Record<string, any>;
  synced_at: string;
}

export interface IntegrationStatus {
  status: string;
  api_version: string;
  supported_protocols: string[];
  rate_limiting: { limit_per_minute: number; window_seconds: number };
  idempotency_enabled: boolean;
  ssrf_protection_enabled: boolean;
  registered_connectors: ERPConnectorItem[];
  active_webhook_subscriptions_count: number;
}
