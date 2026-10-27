import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import {
  Bell,
  Clock,
  AlertTriangle,
  FileCheck2,
  CheckCircle2,
  Check,
  Calendar,
  ExternalLink,
  RefreshCw,
  Mail,
  ShieldAlert,
} from 'lucide-react';
import { Card } from '../../components/common/Card';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { EmptyState } from '../../components/common/EmptyState';
import { notificationService } from '../../services/notificationService';
import { NotificationItem } from '../../types/notification';

export const NotificationsPage: React.FC = () => {
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState<number>(0);
  const [filterUnread, setFilterUnread] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(true);
  const [markingAll, setMarkingAll] = useState<boolean>(false);

  const fetchNotifications = async () => {
    try {
      setLoading(true);
      const [listRes, countRes] = await Promise.all([
        notificationService.getNotifications({ unread_only: filterUnread }),
        notificationService.getUnreadCount(),
      ]);
      setNotifications(listRes.items || []);
      setUnreadCount(countRes);
    } catch (err) {
      console.error('Failed to load notifications:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchNotifications();
  }, [filterUnread]);

  const handleMarkAsRead = async (id: number) => {
    try {
      await notificationService.markAsRead(id);
      setNotifications((prev) =>
        prev.map((item) => (item.id === id ? { ...item, is_read: true } : item))
      );
      setUnreadCount((prev) => Math.max(0, prev - 1));
    } catch (err) {
      console.error('Failed to mark notification as read:', err);
    }
  };

  const handleMarkAllAsRead = async () => {
    try {
      setMarkingAll(true);
      await notificationService.markAllAsRead();
      setNotifications((prev) => prev.map((item) => ({ ...item, is_read: true })));
      setUnreadCount(0);
    } catch (err) {
      console.error('Failed to mark all notifications as read:', err);
    } finally {
      setMarkingAll(false);
    }
  };

  const getNotificationIcon = (type: string) => {
    if (type.includes('OVERDUE')) {
      return <AlertTriangle className="w-4 h-4 text-rose-500" />;
    }
    if (type.includes('EXPIRATION') || type.includes('RENEWAL')) {
      return <Calendar className="w-4 h-4 text-amber-500" />;
    }
    if (type.includes('NOTICE_PERIOD')) {
      return <Clock className="w-4 h-4 text-purple-500" />;
    }
    if (type.includes('COMPLETED')) {
      return <CheckCircle2 className="w-4 h-4 text-emerald-500" />;
    }
    if (type.includes('VALIDATION') || type.includes('DRIFT')) {
      return <ShieldAlert className="w-4 h-4 text-amber-500" />;
    }
    return <Bell className="w-4 h-4 text-brand-500" />;
  };

  const formatTimestamp = (iso: string) => {
    try {
      const d = new Date(iso);
      return d.toLocaleString(undefined, {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      });
    } catch {
      return iso;
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center space-x-3">
            <h1 className="text-xl font-bold text-slate-900">Notifications & Alert Center</h1>
            {unreadCount > 0 && (
              <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-brand-100 text-brand-700 border border-brand-200">
                {unreadCount} unread
              </span>
            )}
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Track invoice due dates, contract expiration schedules, notice periods, and automated reminders.
          </p>
        </div>

        <div className="flex items-center space-x-2">
          <Button
            variant="outline"
            size="sm"
            onClick={fetchNotifications}
            leftIcon={<RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />}
          >
            Refresh
          </Button>
          {unreadCount > 0 && (
            <Button
              variant="primary"
              size="sm"
              onClick={handleMarkAllAsRead}
              disabled={markingAll}
              leftIcon={<Check className="w-3.5 h-3.5" />}
            >
              {markingAll ? 'Updating...' : 'Mark All Read'}
            </Button>
          )}
        </div>
      </div>

      {/* Filter Tabs */}
      <div className="flex space-x-2 border-b border-slate-200 pb-2">
        <button
          onClick={() => setFilterUnread(false)}
          className={`px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${
            !filterUnread
              ? 'bg-slate-900 text-white'
              : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
          }`}
        >
          All Alerts ({notifications.length})
        </button>
        <button
          onClick={() => setFilterUnread(true)}
          className={`px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${
            filterUnread
              ? 'bg-slate-900 text-white'
              : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
          }`}
        >
          Unread Only ({unreadCount})
        </button>
      </div>

      {/* Alerts Stream */}
      {loading ? (
        <Card>
          <div className="py-12 flex flex-col items-center justify-center text-slate-400">
            <RefreshCw className="w-6 h-6 animate-spin mb-2" />
            <p className="text-xs">Loading notifications stream...</p>
          </div>
        </Card>
      ) : notifications.length === 0 ? (
        <EmptyState
          icon={<Bell className="w-8 h-8 text-slate-400" />}
          title={filterUnread ? 'No Unread Notifications' : 'No Notifications Found'}
          description={
            filterUnread
              ? "You're all caught up! No active unread deadlines or alerts."
              : 'Deadline triggers and review assignments will appear here automatically.'
          }
        />
      ) : (
        <Card>
          <div className="divide-y divide-slate-100 text-xs">
            {notifications.map((item) => (
              <div
                key={item.id}
                className={`p-4 flex items-start justify-between gap-4 transition-colors ${
                  item.is_read ? 'bg-white hover:bg-slate-50/50' : 'bg-slate-50/70 hover:bg-slate-100/60'
                }`}
              >
                <div className="flex items-start space-x-3.5">
                  <div
                    className={`mt-0.5 p-2 rounded-lg shrink-0 ${
                      item.is_read ? 'bg-slate-100 text-slate-500' : 'bg-white border border-slate-200 shadow-sm'
                    }`}
                  >
                    {getNotificationIcon(item.notification_type)}
                  </div>

                  <div className="space-y-1">
                    <div className="flex items-center space-x-2 flex-wrap gap-y-1">
                      <span
                        className={`font-semibold ${
                          item.is_read ? 'text-slate-700' : 'text-slate-900 font-bold'
                        }`}
                      >
                        {item.title}
                      </span>
                      {!item.is_read && (
                        <span className="w-2 h-2 rounded-full bg-brand-500 inline-block" />
                      )}
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 border border-slate-200">
                        {item.notification_type.replace(/_/g, ' ')}
                      </span>
                      {item.channel && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 border border-blue-200 flex items-center gap-1">
                          <Mail className="w-2.5 h-2.5" />
                          {item.channel}
                        </span>
                      )}
                    </div>

                    <p className="text-slate-600 text-xs leading-relaxed max-w-2xl">
                      {item.message}
                    </p>

                    <div className="flex items-center space-x-4 pt-1 text-[11px] text-slate-400">
                      <span>{formatTimestamp(item.created_at)}</span>
                      {item.document_title && (
                        <span className="text-slate-500 font-medium">
                          Doc: {item.document_title}
                        </span>
                      )}
                    </div>
                  </div>
                </div>

                <div className="flex items-center space-x-2 shrink-0">
                  {item.link_url && (
                    <Link
                      to={item.link_url}
                      className="inline-flex items-center space-x-1 px-2.5 py-1 rounded text-xs font-medium text-brand-600 hover:text-brand-700 hover:bg-brand-50 transition-colors border border-transparent hover:border-brand-200"
                    >
                      <span>View Doc</span>
                      <ExternalLink className="w-3 h-3" />
                    </Link>
                  )}
                  {!item.is_read && (
                    <button
                      onClick={() => handleMarkAsRead(item.id)}
                      className="inline-flex items-center space-x-1 px-2.5 py-1 rounded text-xs font-medium text-slate-500 hover:text-slate-800 hover:bg-slate-200/60 transition-colors"
                      title="Mark as read"
                    >
                      <Check className="w-3.5 h-3.5" />
                      <span>Read</span>
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
};
