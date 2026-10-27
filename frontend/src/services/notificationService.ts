import api from './api';
import {
  NotificationItem,
  NotificationListResponse,
  UnreadCountResponse,
} from '../types/notification';

export const notificationService = {
  /**
   * Fetches the user's notifications stream with optional pagination.
   */
  async getNotifications(params?: {
    page?: number;
    page_size?: number;
    unread_only?: boolean;
  }): Promise<NotificationListResponse> {
    const response = await api.get<NotificationListResponse>('/api/v1/notifications', {
      params,
    });
    return response.data;
  },

  /**
   * Gets the total unread notification count for the current user.
   */
  async getUnreadCount(): Promise<number> {
    const response = await api.get<UnreadCountResponse>(
      '/api/v1/notifications/unread-count'
    );
    return response.data.unread_count;
  },

  /**
   * Marks a specific notification as read.
   */
  async markAsRead(id: number): Promise<NotificationItem> {
    const response = await api.patch<NotificationItem>(
      `/api/v1/notifications/${id}/read`
    );
    return response.data;
  },

  /**
   * Marks all notifications as read for the current user.
   */
  async markAllAsRead(): Promise<{ status: string; updated_count: number }> {
    const response = await api.post<{ status: string; updated_count: number }>(
      '/api/v1/notifications/mark-all-read'
    );
    return response.data;
  },
};
