import api from './api';
import {
  MultiAgentInvestigationRequest,
  MultiAgentSession,
  MultiAgentExecutiveDossier,
  MultiAgentChatRequest,
  MultiAgentChatResponse,
  SpecialistCatalogItem,
} from '../types/multiAgent';

export const multiAgentService = {
  /**
   * Launch multi-agent investigation across specialist personas
   */
  async launchInvestigation(req: MultiAgentInvestigationRequest): Promise<MultiAgentSession> {
    const response = await api.post<MultiAgentSession>('/api/v1/multi-agent/investigate', req);
    return response.data;
  },

  /**
   * Retrieve session by UUID
   */
  async getSession(sessionUuid: string): Promise<MultiAgentSession> {
    const response = await api.get<MultiAgentSession>(`/api/v1/multi-agent/sessions/${sessionUuid}`);
    return response.data;
  },

  /**
   * Retrieve executive dossier for AP case
   */
  async getCaseDossier(caseId: number): Promise<MultiAgentExecutiveDossier> {
    const response = await api.get<MultiAgentExecutiveDossier>(`/api/v1/multi-agent/cases/${caseId}/dossier`);
    return response.data;
  },

  /**
   * Send collaborative chat message to ensemble or specialist
   */
  async collaborativeChat(req: MultiAgentChatRequest): Promise<MultiAgentChatResponse> {
    const response = await api.post<MultiAgentChatResponse>('/api/v1/multi-agent/chat', req);
    return response.data;
  },

  /**
   * Get list of specialist agent personas
   */
  async getSpecialists(): Promise<SpecialistCatalogItem[]> {
    const response = await api.get<SpecialistCatalogItem[]>('/api/v1/multi-agent/specialists');
    return response.data;
  },
};

export default multiAgentService;
