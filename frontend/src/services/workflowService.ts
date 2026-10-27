import api from './api';
import {
  ApprovalPolicy,
  WorkflowAssignRequest,
  WorkflowCase,
  WorkflowCaseListResponse,
  WorkflowDecisionRequest,
  WorkflowState,
  WorkflowTransitionRequest,
} from '../types/workflow';

export const workflowService = {
  /**
   * Initialize or advance a durable AP workflow case for an invoice.
   */
  async initializeCase(
    invoiceId: number,
    reconciliationRunId?: number,
    tenantId: string = 'default_tenant'
  ): Promise<WorkflowCase> {
    const params: Record<string, any> = {
      invoice_id: invoiceId,
      tenant_id: tenantId,
    };
    if (reconciliationRunId) params.reconciliation_run_id = reconciliationRunId;

    const response = await api.post<WorkflowCase>('/api/workflow/cases', null, { params });
    return response.data;
  },

  /**
   * List paginated workflow cases with optional state filtering.
   */
  async listCases(
    skip: number = 0,
    limit: number = 50,
    state?: WorkflowState,
    tenantId?: string
  ): Promise<WorkflowCaseListResponse> {
    const params: Record<string, any> = { skip, limit };
    if (state) params.state = state;
    if (tenantId) params.tenant_id = tenantId;

    const response = await api.get<WorkflowCaseListResponse>('/api/workflow/cases', { params });
    return response.data;
  },

  /**
   * Fetch complete case details including version and audit event history.
   */
  async getCase(caseId: number): Promise<WorkflowCase> {
    const response = await api.get<WorkflowCase>(`/api/workflow/cases/${caseId}`);
    return response.data;
  },

  /**
   * Advance workflow state with optimistic concurrency protection.
   */
  async transitionCase(
    caseId: number,
    payload: WorkflowTransitionRequest
  ): Promise<WorkflowCase> {
    const response = await api.post<WorkflowCase>(`/api/workflow/cases/${caseId}/transition`, payload);
    return response.data;
  },

  /**
   * Record authoritative human sign-off decision with segregation-of-duties enforcement.
   */
  async recordDecision(
    caseId: number,
    payload: WorkflowDecisionRequest
  ): Promise<WorkflowCase> {
    const response = await api.post<WorkflowCase>(`/api/workflow/cases/${caseId}/decision`, payload);
    return response.data;
  },

  /**
   * Assign workflow case to an authorized reviewer.
   */
  async assignCase(
    caseId: number,
    payload: WorkflowAssignRequest
  ): Promise<WorkflowCase> {
    const response = await api.post<WorkflowCase>(`/api/workflow/cases/${caseId}/assign`, payload);
    return response.data;
  },

  /**
   * List active approval policies.
   */
  async listPolicies(tenantId: string = 'default_tenant'): Promise<ApprovalPolicy[]> {
    const response = await api.get<ApprovalPolicy[]>('/api/workflow/policies', {
      params: { tenant_id: tenantId },
    });
    return response.data;
  },
};
