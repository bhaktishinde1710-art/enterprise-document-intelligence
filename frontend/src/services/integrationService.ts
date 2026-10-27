import api from './api';
import {
  APIKeyItem,
  APIKeyCreatedResponse,
  WebhookSubscriptionItem,
  WebhookDeliveryAttemptItem,
  ERPConnectorItem,
  ERPSyncResponse,
  IntegrationStatus,
} from '../types/integration';

export const integrationService = {
  /**
   * Get integration layer gateway telemetry, rate limits, and health.
   */
  async getStatus(): Promise<IntegrationStatus> {
    const res = await api.get<IntegrationStatus>('/api/integrations/status');
    return res.data;
  },

  /**
   * API Key management
   */
  async listApiKeys(tenantId: string = 'default_tenant'): Promise<APIKeyItem[]> {
    const res = await api.get<APIKeyItem[]>('/api/integrations/api-keys', {
      params: { tenant_id: tenantId },
    });
    return res.data;
  },

  async createApiKey(payload: {
    name: string;
    tenant_id?: string;
    role?: string;
    scopes?: string[];
    expires_in_days?: number;
  }): Promise<APIKeyCreatedResponse> {
    const res = await api.post<APIKeyCreatedResponse>('/api/integrations/api-keys', payload);
    return res.data;
  },

  async revokeApiKey(keyId: number): Promise<{ status: string; key_id: number }> {
    const res = await api.delete<{ status: string; key_id: number }>(`/api/integrations/api-keys/${keyId}`);
    return res.data;
  },

  /**
   * Webhook Subscriptions
   */
  async listWebhooks(tenantId?: string, isActive?: boolean): Promise<WebhookSubscriptionItem[]> {
    const params: Record<string, any> = {};
    if (tenantId) params.tenant_id = tenantId;
    if (isActive !== undefined) params.is_active = isActive;
    const res = await api.get<WebhookSubscriptionItem[]>('/api/integrations/webhooks/subscriptions', { params });
    return res.data;
  },

  async createWebhook(payload: {
    target_url: string;
    event_types: string[];
    tenant_id?: string;
    description?: string;
  }): Promise<WebhookSubscriptionItem> {
    const res = await api.post<WebhookSubscriptionItem>('/api/integrations/webhooks/subscriptions', payload);
    return res.data;
  },

  async updateWebhook(
    subscriptionId: number,
    payload: {
      target_url?: string;
      event_types?: string[];
      is_active?: boolean;
      description?: string;
    }
  ): Promise<WebhookSubscriptionItem> {
    const res = await api.patch<WebhookSubscriptionItem>(
      `/api/integrations/webhooks/subscriptions/${subscriptionId}`,
      payload
    );
    return res.data;
  },

  async deleteWebhook(subscriptionId: number): Promise<void> {
    await api.delete(`/api/integrations/webhooks/subscriptions/${subscriptionId}`);
  },

  async pingWebhook(subscriptionId: number): Promise<WebhookDeliveryAttemptItem> {
    const res = await api.post<WebhookDeliveryAttemptItem>(
      `/api/integrations/webhooks/subscriptions/${subscriptionId}/ping`
    );
    return res.data;
  },

  /**
   * Webhook Delivery Logs & Retries
   */
  async listDeliveries(params?: {
    subscription_id?: number;
    event_type?: string;
    status?: string;
    skip?: number;
    limit?: number;
  }): Promise<WebhookDeliveryAttemptItem[]> {
    const res = await api.get<WebhookDeliveryAttemptItem[]>('/api/integrations/webhooks/deliveries', {
      params,
    });
    return res.data;
  },

  async retryDelivery(deliveryId: number): Promise<WebhookDeliveryAttemptItem> {
    const res = await api.post<WebhookDeliveryAttemptItem>(
      `/api/integrations/webhooks/deliveries/${deliveryId}/retry`
    );
    return res.data;
  },

  /**
   * Connectors
   */
  async listConnectors(): Promise<ERPConnectorItem[]> {
    const res = await api.get<ERPConnectorItem[]>('/api/integrations/connectors');
    return res.data;
  },

  async syncConnector(
    connectorId: string,
    payload: { sync_type: string; filters?: Record<string, any> },
    tenantId: string = 'default_tenant'
  ): Promise<ERPSyncResponse> {
    const res = await api.post<ERPSyncResponse>(
      `/api/integrations/connectors/${connectorId}/sync`,
      payload,
      { params: { tenant_id: tenantId } }
    );
    return res.data;
  },
};
