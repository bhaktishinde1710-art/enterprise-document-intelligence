import React, { useState, useEffect } from 'react';
import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard,
  FileSearch,
  Bot,
  Receipt,
  Users2,
  TrendingUp,
  FileText,
  Upload,
  CheckSquare,
  FileCheck2,
  Search,
  Bell,
  Clock,
  Activity,
  GitBranch,
  Layers,
  Shield,
  Users,
  Settings,
  X,
  Share2,
  Building2,
  ChevronDown,
  Sparkles,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { UserRole } from '../../types/auth';
import { tenantService } from '../../services/tenantService';
import { TenantItem } from '../../types/tenant';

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
  const { hasRole, user } = useAuth();
  const [tenants, setTenants] = useState<TenantItem[]>([]);
  const [activeTenant, setActiveTenant] = useState<string>('default_tenant');
  const [tenantDropdownOpen, setTenantDropdownOpen] = useState(false);

  useEffect(() => {
    tenantService
      .listTenants(false)
      .then((data) => {
        if (data && data.length > 0) {
          setTenants(data);
          setActiveTenant(data[0].tenant_id);
        }
      })
      .catch(() => {
        // Fallback to default tenant
      });
  }, []);

  const sections: NavSection[] = [
    {
      title: 'FINANCE & RISK OPERATIONS',
      items: [
        {
          name: 'Executive Overview',
          path: '/dashboard',
          icon: <LayoutDashboard className="w-4 h-4 text-sky-400" />,
        },
        {
          name: 'Investigation Center',
          path: '/investigations',
          icon: <FileSearch className="w-4 h-4 text-amber-400" />,
          badge: 'ACTIVE',
        },
        {
          name: 'Specialist Agents',
          path: '/agents',
          icon: <Bot className="w-4 h-4 text-indigo-400" />,
        },
        {
          name: 'Finance Copilot',
          path: '/copilot',
          icon: <Sparkles className="w-4 h-4 text-purple-400" />,
          badge: 'AI',
        },
        {
          name: '3-Way AP Matching',
          path: '/accounts-payable',
          icon: <Receipt className="w-4 h-4 text-emerald-400" />,
          roles: ['ADMIN', 'REVIEWER', 'EMPLOYEE'],
        },
        {
          name: 'Suppliers & Vendors',
          path: '/suppliers',
          icon: <Users2 className="w-4 h-4 text-blue-400" />,
        },
        {
          name: 'Analytics & Forecasting',
          path: '/analytics',
          icon: <TrendingUp className="w-4 h-4 text-teal-400" />,
        },
      ],
    },
    {
      title: 'DOCUMENTS & OCR',
      items: [
        {
          name: 'Document Registry',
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
          name: 'Human Review Queue',
          path: '/reviews',
          icon: <CheckSquare className="w-4 h-4" />,
          roles: ['ADMIN', 'REVIEWER'],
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
          name: 'Deadlines & Terms',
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
      title: 'GOVERNANCE & MLOPS',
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
          name: 'Audit Trail Logs',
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
          name: 'API & Integrations',
          path: '/integrations',
          icon: <Share2 className="w-4 h-4" />,
          roles: ['ADMIN'],
        },
        {
          name: 'Organizations',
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
          className="fixed inset-0 bg-slate-950/60 backdrop-blur-sm z-40 lg:hidden"
          onClick={onClose}
        />
      )}

      {/* Sidebar container */}
      <aside
        className={`fixed lg:sticky top-0 left-0 z-40 h-screen w-64 bg-slate-900 text-slate-300 flex flex-col border-r border-slate-800 transition-transform duration-200 ease-in-out shrink-0 select-none ${
          isOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        }`}
      >
        {/* Brand header */}
        <div className="h-16 flex items-center justify-between px-5 border-b border-slate-800/80 shrink-0 bg-slate-950/40">
          <div className="flex items-center space-x-3">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-brand-700 to-brand-500 text-white flex items-center justify-center font-bold text-xs tracking-wider shadow-sm ring-1 ring-white/10">
              FI
            </div>
            <div className="flex flex-col">
              <span className="text-[10px] tracking-widest uppercase font-semibold text-slate-400">
                Finance & Risk
              </span>
              <span className="text-sm font-bold text-white tracking-tight leading-none">
                Intelligence
              </span>
            </div>
          </div>
          <button
            onClick={onClose}
            className="lg:hidden p-1 rounded-md text-slate-400 hover:text-white hover:bg-slate-800 focus:outline-none"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Tenant Organization Selector */}
        <div className="px-4 py-2.5 border-b border-slate-800/70 bg-slate-900/60">
          <div className="relative">
            <button
              onClick={() => setTenantDropdownOpen(!tenantDropdownOpen)}
              className="w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-slate-800/70 hover:bg-slate-800 text-slate-200 text-xs font-medium border border-slate-700/60 transition-colors"
            >
              <div className="flex items-center space-x-2 truncate">
                <Building2 className="w-3.5 h-3.5 text-brand-400 shrink-0" />
                <span className="truncate">
                  {tenants.find((t) => t.tenant_id === activeTenant)?.name || 'Default Organization'}
                </span>
              </div>
              <ChevronDown className="w-3.5 h-3.5 text-slate-400 shrink-0 ml-1" />
            </button>

            {tenantDropdownOpen && (
              <div
                className="absolute top-full left-0 mt-1 w-full bg-slate-800 border border-slate-700 rounded-lg shadow-xl py-1 z-50 text-xs"
                onMouseLeave={() => setTenantDropdownOpen(false)}
              >
                <div className="px-3 py-1.5 text-[10px] uppercase font-bold tracking-wider text-slate-400 border-b border-slate-700/60">
                  Select Organization
                </div>
                {tenants.map((t) => (
                  <button
                    key={t.tenant_id}
                    onClick={() => {
                      setActiveTenant(t.tenant_id);
                      setTenantDropdownOpen(false);
                    }}
                    className={`w-full text-left px-3 py-1.5 flex items-center justify-between hover:bg-slate-700/70 transition-colors ${
                      t.tenant_id === activeTenant ? 'text-brand-400 font-semibold bg-slate-700/40' : 'text-slate-300'
                    }`}
                  >
                    <span className="truncate">{t.name}</span>
                    <span className="text-[10px] text-slate-500 font-mono">{t.deployment_profile}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Scrollable nav items */}
        <nav className="flex-1 overflow-y-auto px-3.5 py-4 space-y-5 scrollbar-thin scrollbar-thumb-slate-800">
          {sections.map((section) => {
            const filteredItems = section.items.filter(
              (item) => !item.roles || hasRole(item.roles)
            );

            if (filteredItems.length === 0) return null;

            return (
              <div key={section.title} className="space-y-0.5">
                <p className="px-2.5 text-[9px] font-bold uppercase tracking-wider text-slate-400/90 mb-1.5">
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
                      `flex items-center justify-between px-2.5 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                        isActive
                          ? 'bg-brand-600 text-white font-semibold shadow-sm'
                          : 'text-slate-300 hover:bg-slate-800/80 hover:text-white'
                      }`
                    }
                  >
                    <div className="flex items-center space-x-2.5 truncate">
                      <span className="shrink-0">{item.icon}</span>
                      <span className="truncate">{item.name}</span>
                    </div>
                    {item.badge && (
                      <span className="text-[9px] px-1.5 py-0.2 rounded-full bg-amber-500/20 text-amber-300 border border-amber-500/30 font-bold shrink-0 ml-1">
                        {item.badge}
                      </span>
                    )}
                  </NavLink>
                ))}
              </div>
            );
          })}
        </nav>

        {/* User Session Footer */}
        <div className="p-3 border-t border-slate-800/80 bg-slate-950/40 text-[10px] text-slate-400 flex items-center justify-between">
          <div className="flex items-center space-x-2 truncate">
            <span className="w-2 h-2 rounded-full bg-emerald-400 shrink-0 animate-pulse" />
            <span className="truncate font-medium text-slate-300">{user?.username || 'Operator'}</span>
          </div>
          <span className="px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 border border-slate-700 font-mono text-[9px]">
            {user?.role || 'USER'}
          </span>
        </div>
      </aside>
    </>
  );
};

export default Sidebar;
