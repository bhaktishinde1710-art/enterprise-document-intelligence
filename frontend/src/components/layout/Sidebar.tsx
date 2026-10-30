import React, { useState, useEffect } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  FileText,
  FileSearch,
  Building2,
  Sparkles,
  Bot,
  TrendingUp,
  CheckSquare,
  ShieldCheck,
  Settings,
  ChevronDown,
  X,
  LogOut,
  ChevronLeft,
  ChevronRight,
  Shield,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { UserRole } from '../../types/auth';
import { tenantService } from '../../services/tenantService';
import { TenantItem } from '../../types/tenant';

interface SidebarProps {
  isOpen: boolean;
  onClose: () => void;
  isCollapsed?: boolean;
  onToggleCollapse?: () => void;
}

interface NavItem {
  name: string;
  path: string;
  icon: React.ComponentType<{ className?: string }>;
  roles?: UserRole[];
  badge?: string;
}

interface NavSection {
  title: string;
  items: NavItem[];
}

export const Sidebar: React.FC<SidebarProps> = ({
  isOpen,
  onClose,
  isCollapsed = false,
  onToggleCollapse,
}) => {
  const { hasRole, user, logout } = useAuth();
  const navigate = useNavigate();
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

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  // Canonical 3-Tier Enterprise Navigation Structure
  const sections: NavSection[] = [
    {
      title: 'WORKSPACE',
      items: [
        {
          name: 'Overview',
          path: '/dashboard',
          icon: LayoutDashboard,
        },
        {
          name: 'Documents',
          path: '/documents',
          icon: FileText,
        },
        {
          name: 'Investigations',
          path: '/investigations',
          icon: FileSearch,
        },
        {
          name: 'Suppliers',
          path: '/suppliers',
          icon: Building2,
        },
      ],
    },
    {
      title: 'INTELLIGENCE',
      items: [
        {
          name: 'Finance Copilot',
          path: '/copilot',
          icon: Sparkles,
          badge: 'AI',
        },
        {
          name: 'AI Agents',
          path: '/agents',
          icon: Bot,
        },
        {
          name: 'Analytics',
          path: '/analytics',
          icon: TrendingUp,
        },
      ],
    },
    {
      title: 'ADMINISTRATION',
      items: [
        {
          name: 'Review Queue',
          path: '/reviews',
          icon: CheckSquare,
          roles: ['ADMIN', 'REVIEWER'],
        },
        {
          name: 'Audit Log',
          path: '/audit-logs',
          icon: ShieldCheck,
          roles: ['ADMIN', 'AUDITOR'],
        },
        {
          name: 'Settings',
          path: '/settings',
          icon: Settings,
        },
      ],
    },
  ];

  return (
    <>
      {/* Mobile backdrop */}
      {isOpen && (
        <div
          className="fixed inset-0 bg-slate-900/40 backdrop-blur-sm z-40 lg:hidden"
          onClick={onClose}
        />
      )}

      {/* Sidebar container */}
      <aside
        className={`fixed lg:sticky top-0 left-0 z-40 h-screen bg-white text-slate-700 flex flex-col border-r border-slate-200 transition-all duration-200 ease-in-out shrink-0 select-none ${
          isCollapsed ? 'lg:w-[72px]' : 'lg:w-64'
        } ${isOpen ? 'translate-x-0 w-64 shadow-xl' : '-translate-x-full lg:translate-x-0'}`}
      >
        {/* Brand header */}
        <div className="h-16 flex items-center justify-between px-4 border-b border-slate-200 shrink-0">
          <div className="flex items-center space-x-3 overflow-hidden">
            <div className="w-8 h-8 rounded-lg bg-brand-600 text-white flex items-center justify-center font-bold text-xs shrink-0 shadow-sm">
              ED
            </div>
            {!isCollapsed && (
              <div className="flex flex-col truncate">
                <span className="text-xs font-bold text-slate-900 tracking-tight truncate leading-tight">
                  Document Intelligence
                </span>
                <span className="text-[10px] text-slate-500 font-medium tracking-wide truncate leading-tight mt-0.5">
                  Finance & Risk Platform
                </span>
              </div>
            )}
          </div>

          {/* Desktop collapse toggle button */}
          <div className="flex items-center">
            {onToggleCollapse && (
              <button
                onClick={onToggleCollapse}
                className="hidden lg:flex p-1.5 rounded-md text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors"
                title={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
                aria-label={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              >
                {isCollapsed ? (
                  <ChevronRight className="w-4 h-4" />
                ) : (
                  <ChevronLeft className="w-4 h-4" />
                )}
              </button>
            )}

            {/* Mobile close button */}
            <button
              onClick={onClose}
              className="lg:hidden p-1.5 rounded-md text-slate-400 hover:text-slate-700 hover:bg-slate-100 focus:outline-none"
              aria-label="Close navigation"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Tenant Organization Selector (when expanded) */}
        {!isCollapsed && tenants.length > 0 && (
          <div className="px-3.5 py-2.5 border-b border-slate-100 bg-slate-50/60">
            <div className="relative">
              <button
                onClick={() => setTenantDropdownOpen(!tenantDropdownOpen)}
                className="w-full flex items-center justify-between px-2.5 py-1.5 rounded-md bg-white hover:bg-slate-50 text-slate-700 text-xs font-medium border border-slate-200 shadow-2xs transition-colors"
              >
                <div className="flex items-center space-x-2 truncate">
                  <Shield className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                  <span className="truncate">
                    {tenants.find((t) => t.tenant_id === activeTenant)?.name || 'Default Organization'}
                  </span>
                </div>
                <ChevronDown className="w-3.5 h-3.5 text-slate-400 shrink-0 ml-1" />
              </button>

              {tenantDropdownOpen && (
                <div
                  className="absolute top-full left-0 mt-1 w-full bg-white border border-slate-200 rounded-lg shadow-lg py-1 z-50 text-xs"
                  onMouseLeave={() => setTenantDropdownOpen(false)}
                >
                  <div className="px-3 py-1 text-[10px] uppercase font-bold tracking-wider text-slate-400 border-b border-slate-100">
                    Switch Organization
                  </div>
                  {tenants.map((t) => (
                    <button
                      key={t.tenant_id}
                      onClick={() => {
                        setActiveTenant(t.tenant_id);
                        setTenantDropdownOpen(false);
                      }}
                      className={`w-full text-left px-3 py-1.5 flex items-center justify-between hover:bg-slate-50 transition-colors ${
                        t.tenant_id === activeTenant
                          ? 'text-brand-600 font-semibold bg-brand-50/50'
                          : 'text-slate-600'
                      }`}
                    >
                      <span className="truncate">{t.name}</span>
                      <span className="text-[10px] text-slate-400 font-mono">{t.deployment_profile}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {/* Scrollable nav items */}
        <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-4">
          {sections.map((section) => {
            const filteredItems = section.items.filter(
              (item) => !item.roles || hasRole(item.roles)
            );

            if (filteredItems.length === 0) return null;

            return (
              <div key={section.title} className="space-y-0.5">
                {!isCollapsed && (
                  <p className="px-3 text-[10px] font-bold uppercase tracking-wider text-slate-400 mb-1">
                    {section.title}
                  </p>
                )}
                {filteredItems.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.path}
                      to={item.path}
                      onClick={() => {
                        if (window.innerWidth < 1024) onClose();
                      }}
                      title={isCollapsed ? item.name : undefined}
                      className={({ isActive }) =>
                        `flex items-center ${
                          isCollapsed ? 'justify-center px-2 py-2.5' : 'justify-between px-3 py-2'
                        } rounded-lg text-xs font-medium transition-colors ${
                          isActive
                            ? 'bg-brand-50 text-brand-700 font-semibold border border-brand-100'
                            : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
                        }`
                      }
                    >
                      <div className="flex items-center space-x-2.5 truncate">
                        <Icon className={`w-4 h-4 shrink-0 transition-colors`} />
                        {!isCollapsed && <span className="truncate">{item.name}</span>}
                      </div>
                      {!isCollapsed && item.badge && (
                        <span className="text-[9px] px-1.5 py-0.2 rounded-full bg-brand-100 text-brand-700 font-bold shrink-0 ml-1">
                          {item.badge}
                        </span>
                      )}
                    </NavLink>
                  );
                })}
              </div>
            );
          })}
        </nav>

        {/* User Session Footer */}
        <div className="p-3 border-t border-slate-200 bg-slate-50/50">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-2.5 overflow-hidden">
              <div className="w-7 h-7 rounded-full bg-slate-200 text-slate-700 font-semibold flex items-center justify-center text-xs shrink-0">
                {user?.username ? user.username.substring(0, 2).toUpperCase() : 'U'}
              </div>
              {!isCollapsed && (
                <div className="flex flex-col truncate">
                  <span className="text-xs font-semibold text-slate-800 truncate leading-tight">
                    {user?.full_name || user?.username || 'Operator'}
                  </span>
                  <span className="text-[10px] text-slate-400 font-medium truncate leading-tight mt-0.5">
                    {user?.role || 'EMPLOYEE'}
                  </span>
                </div>
              )}
            </div>

            {!isCollapsed && (
              <button
                onClick={handleLogout}
                className="p-1.5 rounded-md text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors"
                title="Sign out"
                aria-label="Sign out"
              >
                <LogOut className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      </aside>
    </>
  );
};

export default Sidebar;
