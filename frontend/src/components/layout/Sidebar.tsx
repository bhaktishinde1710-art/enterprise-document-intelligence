import React from 'react';
import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard,
  FileText,
  Upload,
  CheckSquare,
  Receipt,
  Bot,
  Sparkles,
  FileCheck2,
  Search,
  Bell,
  Clock,
  Activity,
  GitBranch,
  Layers,
  RefreshCw,
  Shield,
  Users,
  Settings,
  X,
  Share2,
  Building2,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { UserRole } from '../../types/auth';

interface SidebarProps {
  isOpen: boolean;
  onClose: () => void;
}

interface NavItem {
  name: string;
  path: string;
  icon: React.ReactNode;
  roles?: UserRole[];
  badge?: string;
}

interface NavSection {
  title: string;
  items: NavItem[];
}

export const Sidebar: React.FC<SidebarProps> = ({ isOpen, onClose }) => {
  const { hasRole } = useAuth();

  const sections: NavSection[] = [
    {
      title: 'CORE PLATFORM',
      items: [
        {
          name: 'Dashboard',
          path: '/dashboard',
          icon: <LayoutDashboard className="w-4 h-4" />,
        },
        {
          name: 'Documents',
          path: '/documents',
          icon: <FileText className="w-4 h-4" />,
        },
        {
          name: 'Upload Document',
          path: '/documents/upload',
          icon: <Upload className="w-4 h-4" />,
          roles: ['ADMIN', 'EMPLOYEE'],
        },
        {
          name: 'Review Queue',
          path: '/reviews',
          icon: <CheckSquare className="w-4 h-4" />,
          roles: ['ADMIN', 'REVIEWER'],
        },
        {
          name: 'Accounts Payable',
          path: '/accounts-payable',
          icon: <Receipt className="w-4 h-4" />,
          roles: ['ADMIN', 'REVIEWER', 'EMPLOYEE'],
        },
        {
          name: 'Multi-Agent Intelligence',
          path: '/multi-agent',
          icon: <Sparkles className="w-4 h-4 text-indigo-400" />,
          roles: ['ADMIN', 'REVIEWER', 'EMPLOYEE', 'AUDITOR'],
        },
        {
          name: 'DocOps Agent',
          path: '/agent',
          icon: <Bot className="w-4 h-4" />,
          roles: ['ADMIN', 'REVIEWER', 'EMPLOYEE', 'AUDITOR'],
        },
        {
          name: 'Contract Intelligence',
          path: '/contracts',
          icon: <FileCheck2 className="w-4 h-4" />,
        },
        {
          name: 'Enterprise Search',
          path: '/search',
          icon: <Search className="w-4 h-4" />,
        },
        {
          name: 'Deadlines',
          path: '/deadlines',
          icon: <Clock className="w-4 h-4" />,
        },
        {
          name: 'Notifications',
          path: '/notifications',
          icon: <Bell className="w-4 h-4" />,
        },
      ],
    },
    {
      title: 'MLOPS & MONITORING',
      items: [
        {
          name: 'System Monitoring',
          path: '/monitoring',
          icon: <Activity className="w-4 h-4" />,
          roles: ['ADMIN', 'AUDITOR'],
        },
        {
          name: 'Data Drift Detection',
          path: '/drift',
          icon: <GitBranch className="w-4 h-4" />,
          roles: ['ADMIN', 'AUDITOR'],
        },
        {
          name: 'Model Catalog',
          path: '/models',
          icon: <Layers className="w-4 h-4" />,
          roles: ['ADMIN'],
        },
        {
          name: 'Retraining Pipeline',
          path: '/retraining',
          icon: <RefreshCw className="w-4 h-4" />,
          roles: ['ADMIN'],
        },
      ],
    },
    {
      title: 'GOVERNANCE & ADMIN',
      items: [
        {
          name: 'Audit Logs',
          path: '/audit-logs',
          icon: <Shield className="w-4 h-4" />,
          roles: ['ADMIN', 'AUDITOR'],
        },
        {
          name: 'User Management',
          path: '/users',
          icon: <Users className="w-4 h-4" />,
          roles: ['ADMIN'],
        },
        {
          name: 'Integrations & Webhooks',
          path: '/integrations',
          icon: <Share2 className="w-4 h-4" />,
          roles: ['ADMIN'],
        },
        {
          name: 'Organizations & Tenancy',
          path: '/tenants',
          icon: <Building2 className="w-4 h-4" />,
          roles: ['ADMIN'],
        },
        {
          name: 'Settings',
          path: '/settings',
          icon: <Settings className="w-4 h-4" />,
        },
      ],
    },
  ];

  return (
    <>
      {/* Mobile backdrop */}
      {isOpen && (
        <div
          className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-40 lg:hidden"
          onClick={onClose}
        />
      )}

      {/* Sidebar container */}
      <aside
        className={`fixed lg:sticky top-0 left-0 z-40 h-screen w-64 bg-slate-900 text-slate-300 flex flex-col border-r border-slate-800 transition-transform duration-200 ease-in-out ${
          isOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        }`}
      >
        {/* Brand header */}
        <div className="h-16 flex items-center justify-between px-6 border-b border-slate-800 shrink-0">
          <div className="flex items-center space-x-2.5">
            <div className="w-8 h-8 rounded-lg bg-brand-500 text-white flex items-center justify-center font-bold text-sm shadow-sm">
              ED
            </div>
            <div className="flex flex-col">
              <span className="text-xs tracking-wider uppercase font-semibold text-slate-400">DocIntel</span>
              <span className="text-sm font-bold text-white tracking-tight leading-tight">Enterprise AI</span>
            </div>
          </div>
          <button
            onClick={onClose}
            className="lg:hidden text-slate-400 hover:text-white focus:outline-none"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Scrollable nav items */}
        <nav className="flex-1 overflow-y-auto px-4 py-5 space-y-6">
          {sections.map((section) => {
            const filteredItems = section.items.filter(
              (item) => !item.roles || hasRole(item.roles)
            );

            if (filteredItems.length === 0) return null;

            return (
              <div key={section.title} className="space-y-1">
                <p className="px-3 text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-2">
                  {section.title}
                </p>
                {filteredItems.map((item) => (
                  <NavLink
                    key={item.path}
                    to={item.path}
                    onClick={() => {
                      if (window.innerWidth < 1024) onClose();
                    }}
                    className={({ isActive }) =>
                      `flex items-center justify-between px-3 py-2 rounded-lg text-xs font-medium transition-colors ${
                        isActive
                          ? 'bg-brand-600 text-white shadow-sm'
                          : 'text-slate-300 hover:bg-slate-800/80 hover:text-white'
                      }`
                    }
                  >
                    <div className="flex items-center space-x-3">
                      <span>{item.icon}</span>
                      <span>{item.name}</span>
                    </div>
                    {item.badge && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700 font-semibold">
                        {item.badge}
                      </span>
                    )}
                  </NavLink>
                ))}
              </div>
            );
          })}
        </nav>

        {/* Footer info */}
        <div className="p-4 border-t border-slate-800 text-[10px] text-slate-500 flex justify-between items-center">
          <span>v1.0.0-enterprise</span>
          <span className="inline-flex items-center px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 border border-slate-700">
            SECURE
          </span>
        </div>
      </aside>
    </>
  );
};
