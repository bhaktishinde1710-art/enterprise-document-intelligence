import api from './api';
import {
  ModelListResponse,
  ModelVersionListResponse,
  ModelVersionItem,
  ModelValidationResult,
  ModelPromotionRequest,
  ModelRollbackRequest,
  ModelTrainRequest,
} from '../types/model';

export const modelService = {
  getModels: async (): Promise<ModelListResponse> => {
    const response = await api.get<ModelListResponse>('/api/v1/models');
    return response.data;
  },

  getModelVersions: async (modelName: string): Promise<ModelVersionListResponse> => {
    const response = await api.get<ModelVersionListResponse>(`/api/v1/models/${encodeURIComponent(modelName)}/versions`);
    return response.data;
  },

  getModelVersion: async (modelName: string, version: string): Promise<ModelVersionItem> => {
    const response = await api.get<ModelVersionItem>(`/api/v1/models/${encodeURIComponent(modelName)}/versions/${encodeURIComponent(version)}`);
    return response.data;
  },

  validateModelVersion: async (modelName: string, version: string): Promise<ModelValidationResult> => {
    const response = await api.post<ModelValidationResult>(
      `/api/v1/models/${encodeURIComponent(modelName)}/versions/${encodeURIComponent(version)}/validate`
    );
    return response.data;
  },

  promoteModelVersion: async (
    modelName: string,
    version: string,
    payload: ModelPromotionRequest
  ): Promise<ModelVersionItem> => {
    const response = await api.post<ModelVersionItem>(
      `/api/v1/models/${encodeURIComponent(modelName)}/versions/${encodeURIComponent(version)}/promote`,
      payload
    );
    return response.data;
  },

  rollbackModelVersion: async (
    modelName: string,
    targetVersion: string,
    reason?: string
  ): Promise<ModelVersionItem> => {
    const response = await api.post<ModelVersionItem>(
      `/api/v1/models/${encodeURIComponent(modelName)}/versions/${encodeURIComponent(targetVersion)}/rollback`,
      { target_version: targetVersion, reason }
    );
    return response.data;
  },

  archiveModelVersion: async (modelName: string, version: string): Promise<ModelVersionItem> => {
    const response = await api.post<ModelVersionItem>(
      `/api/v1/models/${encodeURIComponent(modelName)}/versions/${encodeURIComponent(version)}/archive`
    );
    return response.data;
  },

  trainCandidateModel: async (payload: ModelTrainRequest): Promise<ModelVersionItem> => {
    const response = await api.post<ModelVersionItem>('/api/v1/models/train', payload);
    return response.data;
  },
};
