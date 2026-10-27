import api from './api';
import {
  TenantItem,
  TenantUsageMetrics,
  TenantMembershipItem,
  SupportAccessSessionItem,
  TenantCreatePayload,
  SupportAccessRequestPayload,
} from '../types/tenant';

export const tenantService = {
  /**
   * List accessible tenants (Global Admin lists all, Tenant Admins list theirs).
   */
  async listTenants(includeSuspended: boolean = true): Promise<TenantItem[]> {
    const res = await api.get<TenantItem[]>('/api/v1/tenants/', {
      params: { include_suspended: includeSuspended },
    });
    return res.data;
  },

  /**
   * Provision a new tenant organization.
   */
  async createTenant(payload: TenantCreatePayload): Promise<TenantItem> {
    const res = await api.post<TenantItem>('/api/v1/tenants/', payload);
    return res.data;
  },

  /**
   * Get single tenant details.
   */
  async getTenant(tenantId: string): Promise<TenantItem> {
    const res = await api.get<TenantItem>(`/api/v1/tenants/${tenantId}`);
    return res.data;
  },

  /**
   * Update tenant configuration.
   */
  async updateTenant(
    tenantId: string,
    payload: Partial<TenantCreatePayload>
  ): Promise<TenantItem> {
    const res = await api.patch<TenantItem>(`/api/v1/tenants/${tenantId}`, payload);
    return res.data;
  },

  /**
   * Suspend an organization tenant.
   */
  async suspendTenant(tenantId: string, reason?: string): Promise<TenantItem> {
    const res = await api.post<TenantItem>(`/api/v1/tenants/${tenantId}/suspend`, null, {
      params: { reason },
    });
    return res.data;
  },

  /**
   * Unsuspend an organization tenant.
   */
  async unsuspendTenant(tenantId: string): Promise<TenantItem> {
    const res = await api.post<TenantItem>(`/api/v1/tenants/${tenantId}/unsuspend`);
    return res.data;
  },

  /**
   * Retrieve real-time tenant resource usage & quota metrics.
   */
  async getUsageMetrics(tenantId: string): Promise<TenantUsageMetrics> {
    const res = await api.get<TenantUsageMetrics>(`/api/v1/tenants/${tenantId}/usage`);
    return res.data;
  },

  /**
   * List tenant organization members.
   */
  async listMembers(tenantId: string): Promise<TenantMembershipItem[]> {
    const res = await api.get<TenantMembershipItem[]>(`/api/v1/tenants/${tenantId}/members`);
    return res.data;
  },

  /**
   * Add a member to a tenant organization.
   */
  async addMember(
    tenantId: string,
    payload: { user_id: number; tenant_role?: string; is_default?: boolean }
  ): Promise<TenantMembershipItem> {
    const res = await api.post<TenantMembershipItem>(`/api/v1/tenants/${tenantId}/members`, payload);
    return res.data;
  },

  /**
   * Request audited support access to a customer tenant (Global Admin).
   */
  async requestSupportAccess(
    tenantId: string,
    payload: SupportAccessRequestPayload
  ): Promise<SupportAccessSessionItem> {
    const res = await api.post<SupportAccessSessionItem>(
      `/api/v1/tenants/${tenantId}/support-access`,
      payload
    );
    return res.data;
  },

  /**
   * List active support access sessions for a tenant.
   */
  async listSupportSessions(tenantId: string): Promise<SupportAccessSessionItem[]> {
    const res = await api.get<SupportAccessSessionItem[]>(
      `/api/v1/tenants/${tenantId}/support-access`
    );
    return res.data;
  },

  /**
   * Revoke an active support access session.
   */
  async revokeSupportSession(
    tenantId: string,
    sessionUuid: string
  ): Promise<{ status: string; session_uuid: string }> {
    const res = await api.post<{ status: string; session_uuid: string }>(
      `/api/v1/tenants/${tenantId}/support-access/${sessionUuid}/revoke`
    );
    return res.data;
  },

  /**
   * Trigger retention policy purge of expired documents.
   */
  async purgeRetention(
    tenantId: string,
    dryRun: boolean = true
  ): Promise<{ tenant_id: string; dry_run: boolean; expired_documents_count: number; message: string }> {
    const res = await api.post(
      `/api/v1/tenants/${tenantId}/retention/purge`,
      null,
      { params: { dry_run: dryRun } }
    );
    return res.data;
  },
};

export default tenantService;
