import api from './api';
import {
  AuditLogItem,
  AuditLogListResponse,
  AuditLogSummaryResponse,
  AuditFilterParams,
} from '../types/audit';

export const auditService = {
  /**
   * Fetches paginated compliance audit logs with multi-attribute filtering.
   */
  async getAuditLogs(params?: AuditFilterParams): Promise<AuditLogListResponse> {
    const response = await api.get<AuditLogListResponse>('/api/v1/audit-logs', {
      params,
    });
    return response.data;
  },

  /**
   * Retrieves high-level compliance summary telemetry (total, outcomes, failures).
   */
  async getSummary(): Promise<AuditLogSummaryResponse> {
    const response = await api.get<AuditLogSummaryResponse>('/api/v1/audit-logs/summary');
    return response.data;
  },

  /**
   * Retrieves a single compliance audit record by its ID.
   */
  async getAuditLogById(id: number): Promise<AuditLogItem> {
    const response = await api.get<AuditLogItem>(`/api/v1/audit-logs/${id}`);
    return response.data;
  },
};
