import api from './api';
import {
  DriftReportResponse,
  DriftHistoryResponse,
  TriggerDriftCheckRequest,
  OperationalMetricsSummary,
} from '../types/monitoring';

export const driftService = {
  getDriftReport: async (
    windowDays: number = 7,
    modelVersion?: string,
    saveToDb: boolean = false
  ): Promise<DriftReportResponse> => {
    const params: Record<string, any> = { window_days: windowDays, save_to_db: saveToDb };
    if (modelVersion) params.model_version = modelVersion;
    const response = await api.get<DriftReportResponse>('/api/v1/monitoring/drift', { params });
    return response.data;
  },

  calculateDriftOnDemand: async (
    payload: TriggerDriftCheckRequest
  ): Promise<DriftReportResponse> => {
    const response = await api.post<DriftReportResponse>('/api/v1/monitoring/drift/calculate', payload);
    return response.data;
  },

  getDriftHistory: async (
    limit: number = 50,
    metricName?: string
  ): Promise<DriftHistoryResponse> => {
    const params: Record<string, any> = { limit };
    if (metricName) params.metric_name = metricName;
    const response = await api.get<DriftHistoryResponse>('/api/v1/monitoring/drift/history', { params });
    return response.data;
  },

  getOperationalMetrics: async (
    windowDays: number = 7
  ): Promise<OperationalMetricsSummary> => {
    const response = await api.get<OperationalMetricsSummary>('/api/v1/monitoring/metrics', {
      params: { window_days: windowDays },
    });
    return response.data;
  },

  getReferenceDistributions: async (): Promise<Record<string, any>> => {
    const response = await api.get<Record<string, any>>('/api/v1/monitoring/reference');
    return response.data;
  },
};
