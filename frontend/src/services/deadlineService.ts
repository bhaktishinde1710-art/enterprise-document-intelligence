import api from './api';
import {
  DeadlineListResponse,
  DeadlineSummaryResponse,
  DeadlineFilterParams,
  DeadlineSettings,
} from '../types/deadline';

export const deadlineService = {
  /**
   * Fetches deadlines matching optional filters (status, document_type, date range).
   */
  async getDeadlines(params?: DeadlineFilterParams): Promise<DeadlineListResponse> {
    const response = await api.get<DeadlineListResponse>('/api/v1/deadlines', {
      params,
    });
    return response.data;
  },

  /**
   * Fetches the high-level summary metrics (overdue, upcoming, risk stats).
   */
  async getSummary(): Promise<DeadlineSummaryResponse> {
    const response = await api.get<DeadlineSummaryResponse>('/api/v1/deadlines/summary');
    return response.data;
  },

  /**
   * Manually triggers a reminder check sweep.
   */
  async triggerCheck(): Promise<{
    status: string;
    generated_count: number;
    duplicate_prevented_count: number;
  }> {
    const response = await api.post('/api/v1/deadlines/check');
    return response.data;
  },

  /**
   * Marks a document's deadline as completed.
   */
  async markCompleted(documentId: string | number): Promise<{ status: string; message: string }> {
    const response = await api.patch(`/api/v1/deadlines/${documentId}/complete`);
    return response.data;
  },

  /**
   * Retrieves active deadline settings and scheduler telemetry.
   */
  async getSettings(): Promise<DeadlineSettings> {
    const response = await api.get<DeadlineSettings>('/api/v1/deadlines/settings');
    return response.data;
  },

  /**
   * Updates deadline reminder intervals and email dispatch preferences.
   */
  async updateSettings(data: {
    reminder_intervals?: number[];
    email_alerts_enabled?: boolean;
  }): Promise<DeadlineSettings> {
    const response = await api.put<DeadlineSettings>('/api/v1/deadlines/settings', data);
    return response.data;
  },
};
