import api from './api';
import {
  ReviewQueueItem,
  ReviewQueueListResponse,
  ReviewQueueStats,
  ReviewCorrectionItem,
  ReviewHistoryItem,
  ReviewDetailResponse,
  ReviewQueryParams,
  ReviewCorrectionCreate,
  ReviewAssignRequest,
  ReviewApproveRequest,
  ReviewRejectRequest,
} from '../types/review';

export const reviewService = {
  /**
   * Fetch paginated review queue items with multi-dimensional filtering.
   */
  async getReviews(params?: ReviewQueryParams): Promise<ReviewQueueListResponse> {
    const queryParams: Record<string, any> = {};
    if (params?.page) queryParams.page = params.page;
    if (params?.page_size) queryParams.page_size = params.page_size;
    if (params?.status && params.status !== 'ALL') queryParams.status = params.status;
    if (params?.priority && params.priority !== 'ALL') queryParams.priority = params.priority;
    if (params?.document_type && params.document_type !== 'ALL') queryParams.document_type = params.document_type;
    if (params?.assigned_to_id) queryParams.assigned_to_id = params.assigned_to_id;
    if (params?.search) queryParams.search = params.search;
    if (params?.sort_by) queryParams.sort_by = params.sort_by;
    if (params?.sort_order) queryParams.sort_order = params.sort_order;

    const response = await api.get<ReviewQueueListResponse>('/api/reviews', { params: queryParams });
    return response.data;
  },

  /**
   * Fetch real-time queue statistics for KPI cards.
   */
  async getReviewStats(): Promise<ReviewQueueStats> {
    const response = await api.get<ReviewQueueStats>('/api/reviews/stats');
    return response.data;
  },

  /**
   * Fetch comprehensive reviewer workspace payload for a specific review item.
   */
  async getReviewDetail(reviewId: number): Promise<ReviewDetailResponse> {
    const response = await api.get<ReviewDetailResponse>(`/api/reviews/${reviewId}`);
    return response.data;
  },

  /**
   * Assign or self-assign a review item to a reviewer.
   */
  async assignReview(reviewId: number, req: ReviewAssignRequest): Promise<ReviewQueueItem> {
    const response = await api.post<ReviewQueueItem>(`/api/reviews/${reviewId}/assign`, req);
    return response.data;
  },

  /**
   * Apply an auditable field correction with type validation.
   */
  async applyCorrection(reviewId: number, req: ReviewCorrectionCreate): Promise<ReviewCorrectionItem> {
    const response = await api.post<ReviewCorrectionItem>(`/api/reviews/${reviewId}/correct`, req);
    return response.data;
  },

  /**
   * Add a reviewer comment or collaboration note.
   */
  async addComment(reviewId: number, comment: string): Promise<ReviewQueueItem> {
    const response = await api.post<ReviewQueueItem>(`/api/reviews/${reviewId}/comment`, { comment });
    return response.data;
  },

  /**
   * Approve a review item. Requires resolution_notes if critical validation errors exist.
   */
  async approveReview(reviewId: number, req: ReviewApproveRequest): Promise<ReviewQueueItem> {
    const response = await api.post<ReviewQueueItem>(`/api/reviews/${reviewId}/approve`, req);
    return response.data;
  },

  /**
   * Reject a review item with mandatory detailed rejection reason.
   */
  async rejectReview(reviewId: number, req: ReviewRejectRequest): Promise<ReviewQueueItem> {
    const response = await api.post<ReviewQueueItem>(`/api/reviews/${reviewId}/reject`, req);
    return response.data;
  },

  /**
   * Retrieve chronological audit history for a review item.
   */
  async getReviewHistory(reviewId: number): Promise<ReviewHistoryItem[]> {
    const response = await api.get<ReviewHistoryItem[]>(`/api/reviews/${reviewId}/history`);
    return response.data;
  },

  /**
   * Manually queue or re-evaluate a document for review.
   */
  async queueDocument(docId: string | number, reason?: string, priority?: string): Promise<ReviewQueueItem> {
    const response = await api.post<ReviewQueueItem>(`/api/reviews/queue/${docId}`, {
      reason,
      priority,
    });
    return response.data;
  },
};

export default reviewService;
