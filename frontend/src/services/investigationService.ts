import api from './api';
import {
  AgentStatus,
  InvestigationAssignRequest,
  InvestigationListResponse,
  InvestigationResolveRequest,
  InvestigationReviewRequest,
  InvestigationSessionDetail,
  InvestigationStartRequest,
} from '../types/investigation';

export const investigationService = {
  /**
   * Launch a comprehensive 6-specialist investigation
   */
  async createInvestigation(req: InvestigationStartRequest): Promise<InvestigationSessionDetail> {
    const response = await api.post<InvestigationSessionDetail>('/api/v1/investigations', req);
    return response.data;
  },

  /**
   * List paginated investigations with optional filters
   */
  async listInvestigations(params: {
    page?: number;
    page_size?: number;
    status?: string;
    risk_level?: string;
    resolution_status?: string;
  } = {}): Promise<InvestigationListResponse> {
    const query = new URLSearchParams();
    if (params.page) query.append('page', params.page.toString());
    if (params.page_size) query.append('page_size', params.page_size.toString());
    if (params.status) query.append('status', params.status);
    if (params.risk_level && params.risk_level !== 'ALL') query.append('risk_level', params.risk_level);
    if (params.resolution_status && params.resolution_status !== 'ALL') {
      query.append('resolution_status', params.resolution_status);
    }

    const response = await api.get<InvestigationListResponse>(`/api/v1/investigations?${query.toString()}`);
    return response.data;
  },

  /**
   * Get detailed investigation by UUID or ID
   */
  async getInvestigation(id: string | number): Promise<InvestigationSessionDetail> {
    const response = await api.get<InvestigationSessionDetail>(`/api/v1/investigations/${id}`);
    return response.data;
  },

  /**
   * Assign investigation to a user
   */
  async assignInvestigation(id: string | number, assigned_to_user_id: number): Promise<InvestigationSessionDetail> {
    const response = await api.post<InvestigationSessionDetail>(`/api/v1/investigations/${id}/assign`, {
      assigned_to_user_id,
    } as InvestigationAssignRequest);
    return response.data;
  },

  /**
   * Request human review / missing documentation
   */
  async requestReview(
    id: string | number,
    review_notes: string,
    missing_docs: string[] = []
  ): Promise<InvestigationSessionDetail> {
    const response = await api.post<InvestigationSessionDetail>(`/api/v1/investigations/${id}/request-review`, {
      review_notes,
      missing_docs,
    } as InvestigationReviewRequest);
    return response.data;
  },

  /**
   * Formally resolve an investigation (APPROVE_MANUAL, REJECT, CREDIT_NOTE_REQUESTED, DISPUTED)
   */
  async resolveInvestigation(
    id: string | number,
    decision: string,
    notes: string
  ): Promise<InvestigationSessionDetail> {
    const response = await api.post<InvestigationSessionDetail>(`/api/v1/investigations/${id}/resolve`, {
      decision,
      notes,
    } as InvestigationResolveRequest);
    return response.data;
  },

  /**
   * Query status and capabilities of all 6 specialist agents
   */
  async getAgentsStatus(): Promise<AgentStatus[]> {
    const response = await api.get<AgentStatus[]>('/api/v1/agents/status');
    return response.data;
  },
};

export default investigationService;
