import api from './api';
import {
  DocumentItem,
  DocumentListResponse,
  OCRDocumentResult,
  DocumentLayoutResponse,
  InvoiceExtractionResponse,
  ContractExtractionResponse,
  FormExtractionResponse,
  ValidationRun,
  ValidationHistoryResponse,
  PIIDetectionItem,
  PIIDetectionListResponse,
  PIIRedactedResponse,
  PIISanitizedPreviewResponse,
} from '../types/document';


export interface DocumentQueryParams {
  page?: number;
  page_size?: number;
  search?: string;
  status?: string;
  document_type?: string;
}

export interface DeleteDocumentResponse {
  success: boolean;
  message: string;
  document_id: string;
}

export const documentService = {
  /**
   * Upload an enterprise document (PDF, PNG, JPG/JPEG).
   */
  async uploadDocument(
    file: File,
    onProgress?: (percentCompleted: number) => void
  ): Promise<DocumentItem> {
    const formData = new FormData();
    formData.append('file', file);

    const response = await api.post<DocumentItem>('/api/documents/upload', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      onUploadProgress: (progressEvent) => {
        if (progressEvent.total && onProgress) {
          const percent = Math.round((progressEvent.loaded * 100) / progressEvent.total);
          onProgress(percent);
        }
      },
    });

    return response.data;
  },

  /**
   * Fetch paginated list of documents with optional filtering and search.
   */
  async getDocuments(params?: DocumentQueryParams): Promise<DocumentListResponse> {
    const queryParams: Record<string, any> = {};
    if (params?.page) queryParams.page = params.page;
    if (params?.page_size) queryParams.page_size = params.page_size;
    if (params?.search && params.search.trim()) queryParams.search = params.search.trim();
    if (params?.status && params.status !== 'ALL') queryParams.status = params.status;
    if (params?.document_type && params.document_type !== 'ALL') queryParams.document_type = params.document_type;

    const response = await api.get<DocumentListResponse>('/api/documents', {
      params: queryParams,
    });
    return response.data;
  },

  /**
   * Fetch a single document's metadata by numeric ID or document_id string.
   */
  async getDocumentById(id: string | number): Promise<DocumentItem> {
    const response = await api.get<DocumentItem>(`/api/documents/${id}`);
    return response.data;
  },

  /**
   * Fetch the document binary file as a Blob.
   */
  async getDocumentFileBlob(id: string | number): Promise<Blob> {
    const response = await api.get(`/api/documents/${id}/file`, {
      responseType: 'blob',
    });
    return response.data;
  },

  /**
   * Delete document by ID.
   */
  async deleteDocument(id: string | number): Promise<DeleteDocumentResponse> {
    const response = await api.delete<DeleteDocumentResponse>(`/api/documents/${id}`);
    return response.data;
  },

  /**
   * Trigger PaddleOCR extraction on a document.
   */
  async runDocumentOCR(id: string | number): Promise<OCRDocumentResult> {
    const response = await api.post<OCRDocumentResult>(`/api/documents/${id}/ocr`);
    return response.data;
  },

  /**
   * Retrieve extracted OCR results (full text, pages, bounding boxes, confidences).
   */
  async getDocumentOCR(id: string | number): Promise<OCRDocumentResult> {
    const response = await api.get<OCRDocumentResult>(`/api/documents/${id}/ocr`);
    return response.data;
  },

  /**
   * Trigger ML Document Classification (INVOICE, CONTRACT, FORM).
   */
  async classifyDocument(id: string | number) {
    const response = await api.post(`/api/documents/${id}/classify`);
    return response.data;
  },

  /**
   * Retrieve stored document classification metadata and probabilities.
   */
  async getDocumentClassification(id: string | number) {
    const response = await api.get(`/api/documents/${id}/classification`);
    return response.data;
  },

  /**
   * Trigger Document Layout Analysis (reading order, tables, key-values, zoning).
   */
  async runDocumentLayout(id: string | number): Promise<DocumentLayoutResponse> {
    const response = await api.post<DocumentLayoutResponse>(`/api/documents/${id}/layout`);
    return response.data;
  },

  /**
   * Retrieve stored document layout analysis results.
   */
  async getDocumentLayout(id: string | number): Promise<DocumentLayoutResponse> {
    const response = await api.get<DocumentLayoutResponse>(`/api/documents/${id}/layout`);
    return response.data;
  },

  /**
   * Trigger Invoice Information Extraction.
   */
  async extractInvoice(id: string | number): Promise<InvoiceExtractionResponse> {
    const response = await api.post<InvoiceExtractionResponse>(`/api/documents/${id}/extract/invoice`);
    return response.data;
  },

  /**
   * Retrieve stored invoice extraction results.
   */
  async getDocumentExtraction(id: string | number): Promise<InvoiceExtractionResponse> {
    const response = await api.get<InvoiceExtractionResponse>(`/api/documents/${id}/extraction`);
    return response.data;
  },

  /**
   * Trigger Contract Intelligence & Information Extraction.
   */
  async extractContract(id: string | number): Promise<ContractExtractionResponse> {
    const response = await api.post<ContractExtractionResponse>(`/api/documents/${id}/extract/contract`);
    return response.data;
  },

  /**
   * Retrieve stored contract intelligence results.
   */
  async getDocumentContract(id: string | number): Promise<ContractExtractionResponse> {
    const response = await api.get<ContractExtractionResponse>(`/api/documents/${id}/contract`);
    return response.data;
  },

  /**
   * Trigger Form Information Extraction.
   */
  async extractForm(id: string | number): Promise<FormExtractionResponse> {
    const response = await api.post<FormExtractionResponse>(`/api/documents/${id}/extract/form`);
    return response.data;
  },

  /**
   * Retrieve stored form extraction results.
   */
  async getDocumentForm(id: string | number): Promise<FormExtractionResponse> {
    const response = await api.get<FormExtractionResponse>(`/api/documents/${id}/form`);
    return response.data;
  },

  /**
   * Trigger Cross-Document Validation & Error Detection.
   */
  async validateDocument(id: string | number): Promise<ValidationRun> {
    const response = await api.post<ValidationRun>(`/api/documents/${id}/validate`);
    return response.data;
  },

  /**
   * Retrieve the active validation run and results for a document.
   */
  async getDocumentValidation(id: string | number): Promise<ValidationRun> {
    const response = await api.get<ValidationRun>(`/api/documents/${id}/validation`);
    return response.data;
  },

  /**
   * Retrieve historical validation runs for audit tracking.
   */
  async getDocumentValidationHistory(id: string | number): Promise<ValidationHistoryResponse> {
    const response = await api.get<ValidationHistoryResponse>(`/api/documents/${id}/validation/history`);
    return response.data;
  },

  /**
   * Run modular PII detection on a document.
   */
  async detectPII(
    id: string | number,
    minConfidence: number = 0.5,
    highConfidence: number = 0.75
  ): Promise<PIIDetectionListResponse> {
    const response = await api.post<PIIDetectionListResponse>(
      `/api/documents/${id}/pii/detect?min_confidence=${minConfidence}&high_confidence=${highConfidence}`
    );
    return response.data;
  },

  /**
   * Retrieve detected PII findings for a document.
   */
  async getPIIDetections(
    id: string | number,
    statusFilter?: string
  ): Promise<PIIDetectionListResponse> {
    const url = statusFilter
      ? `/api/documents/${id}/pii?status_filter=${statusFilter}`
      : `/api/documents/${id}/pii`;
    const response = await api.get<PIIDetectionListResponse>(url);
    return response.data;
  },

  /**
   * Generate separate redacted visual output artifact without overwriting original.
   */
  async generateRedactedArtifact(id: string | number): Promise<PIIRedactedResponse> {
    const response = await api.post<PIIRedactedResponse>(`/api/documents/${id}/pii/redact`);
    return response.data;
  },

  /**
   * Get sanitized preview of document text.
   */
  async getPIIPreview(id: string | number): Promise<PIISanitizedPreviewResponse> {
    const response = await api.get<PIISanitizedPreviewResponse>(`/api/documents/${id}/pii/preview`);
    return response.data;
  },

  /**
   * Reviewer update to a PII detection item (confirm, false positive, toggle redaction).
   */
  async updatePIIDetection(
    documentId: string | number,
    detectionId: number,
    data: { status?: string; notes?: string; is_redacted?: boolean }
  ): Promise<PIIDetectionItem> {
    const response = await api.patch<PIIDetectionItem>(
      `/api/documents/${documentId}/pii/${detectionId}`,
      data
    );
    return response.data;
  },

  /**
   * Download or stream redacted document artifact.
   */
  async downloadRedactedFile(id: string | number): Promise<Blob> {
    const response = await api.get(`/api/documents/${id}/redacted-file`, {
      responseType: 'blob',
    });
    return response.data;
  },
};

export default documentService;

