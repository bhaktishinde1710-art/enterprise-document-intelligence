import api from './api';
import {
  Vendor,
  PurchaseOrder,
  GoodsReceipt,
  ReconciliationRun,
  ReconciliationFinding,
  APApprovalCase,
  MatchingToleranceConfig,
  MatchMode,
  ApprovalStatus,
} from '../types/ap';

export interface RunReconciliationPayload {
  invoice_id: number;
  po_id?: number;
  grn_id?: number;
  match_mode?: MatchMode;
  custom_tolerances?: Partial<MatchingToleranceConfig>;
}

export interface LinkInvoicePayload {
  invoice_id: number;
  po_id?: number;
  grn_id?: number;
  po_reference?: string;
}

export interface APDecisionPayload {
  action: string;
  comment: string;
  justification_category?: string;
}

export const apService = {
  // Vendors
  getVendors: async (skip = 0, limit = 50) => {
    const res = await api.get<{ items: Vendor[]; total: number }>(`/api/v1/ap/vendors?skip=${skip}&limit=${limit}`);
    return res.data;
  },

  createVendor: async (payload: Partial<Vendor>) => {
    const res = await api.post<Vendor>('/api/v1/ap/vendors', payload);
    return res.data;
  },

  // Purchase Orders
  getPurchaseOrders: async (skip = 0, limit = 50) => {
    const res = await api.get<{ items: PurchaseOrder[]; total: number }>(`/api/v1/ap/purchase-orders?skip=${skip}&limit=${limit}`);
    return res.data;
  },

  getPurchaseOrder: async (id: number) => {
    const res = await api.get<PurchaseOrder>(`/api/v1/ap/purchase-orders/${id}`);
    return res.data;
  },

  createPurchaseOrder: async (payload: any) => {
    const res = await api.post<PurchaseOrder>('/api/v1/ap/purchase-orders', payload);
    return res.data;
  },

  // Goods Receipts
  getGoodsReceipts: async (skip = 0, limit = 50) => {
    const res = await api.get<{ items: GoodsReceipt[]; total: number }>(`/api/v1/ap/goods-receipts?skip=${skip}&limit=${limit}`);
    return res.data;
  },

  getGoodsReceipt: async (id: number) => {
    const res = await api.get<GoodsReceipt>(`/api/v1/ap/goods-receipts/${id}`);
    return res.data;
  },

  createGoodsReceipt: async (payload: any) => {
    const res = await api.post<GoodsReceipt>('/api/v1/ap/goods-receipts', payload);
    return res.data;
  },

  // Reconciliation
  linkInvoice: async (payload: LinkInvoicePayload) => {
    const res = await api.post('/api/v1/ap/reconciliation/link', payload);
    return res.data;
  },

  runReconciliation: async (payload: RunReconciliationPayload) => {
    const res = await api.post<ReconciliationRun>('/api/v1/ap/reconciliation/run', payload);
    return res.data;
  },

  getReconciliationRun: async (id: number) => {
    const res = await api.get<ReconciliationRun>(`/api/v1/ap/reconciliation/${id}`);
    return res.data;
  },

  getReconciliationFindings: async (id: number) => {
    const res = await api.get<ReconciliationFinding[]>(`/api/v1/ap/reconciliation/${id}/findings`);
    return res.data;
  },

  getReconciliationHistory: async (skip = 0, limit = 50, invoice_id?: number) => {
    const query = invoice_id ? `&invoice_id=${invoice_id}` : '';
    const res = await api.get<{ items: ReconciliationRun[]; total: number }>(
      `/api/v1/ap/reconciliation/history?skip=${skip}&limit=${limit}${query}`
    );
    return res.data;
  },

  // Approval Cases
  getApprovalCases: async (skip = 0, limit = 50, status?: ApprovalStatus) => {
    const query = status ? `&status=${status}` : '';
    const res = await api.get<{ items: APApprovalCase[]; total: number }>(
      `/api/v1/ap/approval-cases?skip=${skip}&limit=${limit}${query}`
    );
    return res.data;
  },

  getApprovalCase: async (id: number) => {
    const res = await api.get<APApprovalCase>(`/api/v1/ap/approval-cases/${id}`);
    return res.data;
  },

  recordDecision: async (caseId: number, payload: APDecisionPayload) => {
    const res = await api.post<APApprovalCase>(`/api/v1/ap/approval-cases/${caseId}/decision`, payload);
    return res.data;
  },
};
