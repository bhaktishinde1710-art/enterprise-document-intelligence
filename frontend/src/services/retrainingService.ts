import api from './api';
import {
  CorrectionsSummary,
  RetrainingJob,
  RetrainingJobListResponse,
  TriggerRetrainingRequest,
} from '../types/retraining';

export const retrainingService = {
  triggerRetraining: async (
    payload: TriggerRetrainingRequest,
    sync: boolean = false
  ): Promise<RetrainingJob> => {
    const response = await api.post<RetrainingJob>('/api/v1/retraining/trigger', payload, {
      params: { sync },
    });
    return response.data;
  },

  listRetrainingJobs: async (
    statusFilter?: string,
    page: number = 1,
    pageSize: number = 20
  ): Promise<RetrainingJobListResponse> => {
    const params: Record<string, any> = { page, page_size: pageSize };
    if (statusFilter && statusFilter !== 'ALL') {
      params.status = statusFilter;
    }
    const response = await api.get<RetrainingJobListResponse>('/api/v1/retraining/jobs', { params });
    return response.data;
  },

  getRetrainingJob: async (jobId: string): Promise<RetrainingJob> => {
    const response = await api.get<RetrainingJob>(`/api/v1/retraining/jobs/${encodeURIComponent(jobId)}`);
    return response.data;
  },

  getCorrectionsSummary: async (): Promise<CorrectionsSummary> => {
    const response = await api.get<CorrectionsSummary>('/api/v1/retraining/corrections-summary');
    return response.data;
  },

  approveCandidate: async (jobId: string, approvalNotes?: string): Promise<RetrainingJob> => {
    const response = await api.post<RetrainingJob>(
      `/api/v1/retraining/jobs/${encodeURIComponent(jobId)}/approve`,
      { approval_notes: approvalNotes }
    );
    return response.data;
  },

  rejectCandidate: async (jobId: string, rejectionReason: string): Promise<RetrainingJob> => {
    const response = await api.post<RetrainingJob>(
      `/api/v1/retraining/jobs/${encodeURIComponent(jobId)}/reject`,
      { rejection_reason: rejectionReason }
    );
    return response.data;
  },

  rollbackModel: async (
    modelName: string,
    targetVersionTag?: string,
    reason: string = 'Governance manual rollback'
  ): Promise<any> => {
    const response = await api.post('/api/v1/retraining/rollback', {
      model_name: modelName,
      target_version_tag: targetVersionTag || null,
      reason,
    });
    return response.data;
  },
};
