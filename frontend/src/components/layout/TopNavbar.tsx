import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Bell,
  LogOut,
  User as UserIcon,
  Shield,
  Activity,
  Menu,
  ChevronDown,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useHealth } from '../../hooks/useHealth';
import { notificationService } from '../../services/notificationService';
import { Badge } from '../common/Badge';

interface TopNavbarProps {
  onToggleSidebar?: () => void;
}

export const TopNavbar: React.FC<TopNavbarProps> = ({ onToggleSidebar }) => {
  const { user, logout } = useAuth();
  const { health } = useHealth(20000);
  const navigate = useNavigate();
  const [profileOpen, setProfileOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState<number>(0);

  useEffect(() => {
    let isMounted = true;
    const fetchUnread = async () => {
      try {
        const count = await notificationService.getUnreadCount();
        if (isMounted) setUnreadCount(count);
      } catch {
        // Silently handle if unauthenticated
      }
    };
    fetchUnread();
    const interval = setInterval(fetchUnread, 30000);
    return () => {
      isMounted = false;
      clearInterval(interval);
    };
  }, []);

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const isConnected = health?.database === 'connected';

  return (
    <header className="h-16 bg-white border-b border-slate-200 sticky top-0 z-30 flex items-center justify-between px-4 sm:px-6">
      {/* Left section: mobile hamburger & breadcrumb/app title */}
      <div className="flex items-center space-x-3">
        <button
          onClick={onToggleSidebar}
          className="lg:hidden p-2 rounded-lg text-slate-600 hover:bg-slate-100 focus:outline-none"
          aria-label="Toggle sidebar"
        >
          <Menu className="w-5 h-5" />
        </button>
        <div className="hidden sm:block">
          <span className="text-xs font-semibold uppercase tracking-wider text-brand-600">Enterprise AI</span>
          <h1 className="text-sm font-bold text-slate-900 leading-tight">Document Intelligence Platform</h1>
        </div>
      </div>

      {/* Right section: System health pill, alerts, user menu */}
      <div className="flex items-center space-x-4">
        {/* Real Backend / DB Health Pill */}
        <div className="flex items-center space-x-2 text-xs px-3 py-1.5 rounded-full border bg-slate-50 border-slate-200">
          <Activity
            className={`w-3.5 h-3.5 ${
              isConnected ? 'text-emerald-500 animate-pulse' : 'text-amber-500'
            }`}
          />
          <span className="hidden md:inline text-slate-600 font-medium">DB:</span>
          <span className={`font-semibold capitalize ${isConnected ? 'text-emerald-700' : 'text-amber-700'}`}>
            {health?.database || 'Probing...'}
          </span>
          {health?.latency_ms !== undefined && (
            <span className="hidden lg:inline text-slate-400 text-[10px]">({health.latency_ms}ms)</span>
          )}
        </div>

        {/* Notifications Icon Button */}
        <button
          onClick={() => navigate('/notifications')}
          className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-800 relative transition-colors"
          title="Notifications"
        >
          <Bell className="w-5 h-5" />
          {unreadCount > 0 ? (
            <span className="absolute top-1 right-1 min-w-[18px] h-[18px] px-1 rounded-full bg-rose-500 text-white text-[10px] font-bold flex items-center justify-center leading-none">
              {unreadCount > 99 ? '99+' : unreadCount}
            </span>
          ) : (
            <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-slate-300" />
          )}
        </button>

        {/* User Profile Area */}
        <div className="relative">
          <button
            onClick={() => setProfileOpen(!profileOpen)}
            className="flex items-center space-x-2.5 p-1.5 rounded-lg hover:bg-slate-100 transition-colors focus:outline-none"
          >
            <div className="w-8 h-8 rounded-full bg-brand-100 text-brand-700 font-semibold flex items-center justify-center text-xs border border-brand-200">
              {user?.username ? user.username.substring(0, 2).toUpperCase() : <UserIcon className="w-4 h-4" />}
            </div>
            <div className="hidden md:flex flex-col text-left">
              <span className="text-xs font-semibold text-slate-800">{user?.full_name || user?.username}</span>
              <span className="text-[10px] text-slate-500 font-medium">{user?.role}</span>
            </div>
            <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
          </button>

          {profileOpen && (
            <div
              className="absolute right-0 mt-2 w-56 bg-white rounded-xl shadow-lg border border-slate-200 py-1 z-50 animate-in fade-in slide-in-from-top-1"
              onMouseLeave={() => setProfileOpen(false)}
            >
              <div className="px-4 py-3 border-b border-slate-100">
                <p className="text-xs text-slate-500">Signed in as</p>
                <p className="text-sm font-semibold text-slate-900 truncate">{user?.email}</p>
                <div className="mt-1.5">
                  <Badge variant="role">{user?.role}</Badge>
                </div>
              </div>
              <button
                onClick={() => {
                  setProfileOpen(false);
                  navigate('/settings');
                }}
                className="w-full text-left px-4 py-2 text-xs text-slate-700 hover:bg-slate-50 flex items-center"
              >
                <Shield className="w-4 h-4 mr-2.5 text-slate-400" />
                Account Settings
              </button>
              <button
                onClick={handleLogout}
                className="w-full text-left px-4 py-2 text-xs text-rose-600 hover:bg-rose-50 flex items-center border-t border-slate-100"
              >
                <LogOut className="w-4 h-4 mr-2.5 text-rose-500" />
                Sign Out
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
};
