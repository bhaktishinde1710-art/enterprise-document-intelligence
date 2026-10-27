import React from 'react';
import { User, Shield, Server, Activity, Bell } from 'lucide-react';
import { Card } from '../../components/common/Card';
import { Badge } from '../../components/common/Badge';
import { useAuth } from '../../context/AuthContext';
import { useHealth } from '../../hooks/useHealth';

export const SettingsPage: React.FC = () => {
  const { user } = useAuth();
  const { health } = useHealth();

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-xl font-bold text-slate-900">System & Account Settings</h1>
        <p className="text-xs text-slate-500 mt-1">
          Review operator credentials, backend connectivity configurations, and security policies.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* User Account Settings */}
        <Card title="Operator Profile" subtitle="Your active identity and authorization">
          <div className="space-y-3 text-xs">
            <div>
              <span className="text-slate-400 block text-[10px] uppercase font-bold">Full Name</span>
              <span className="font-semibold text-slate-900">{user?.full_name || '—'}</span>
            </div>
            <div>
              <span className="text-slate-400 block text-[10px] uppercase font-bold">Username</span>
              <span className="font-semibold text-slate-900">{user?.username}</span>
            </div>
            <div>
              <span className="text-slate-400 block text-[10px] uppercase font-bold">Work Email</span>
              <span className="font-semibold text-slate-900">{user?.email}</span>
            </div>
            <div>
              <span className="text-slate-400 block text-[10px] uppercase font-bold mb-1">Assigned Role</span>
              <Badge variant="role">{user?.role}</Badge>
            </div>
          </div>
        </Card>

        {/* Backend Environment Diagnostics */}
        <Card title="Backend Connectivity" subtitle="Live API environment probe">
          <div className="space-y-3 text-xs">
            <div>
              <span className="text-slate-400 block text-[10px] uppercase font-bold">Backend Host</span>
              <span className="font-mono text-slate-800">
                {import.meta.env.VITE_API_URL || 'http://localhost:8000'}
              </span>
            </div>
            <div>
              <span className="text-slate-400 block text-[10px] uppercase font-bold">PostgreSQL Status</span>
              <Badge statusValue={health?.database === 'connected' ? 'HEALTHY' : 'DEGRADED'}>
                {health?.database || 'Probing...'}
              </Badge>
            </div>
            <div>
              <span className="text-slate-400 block text-[10px] uppercase font-bold">Query Latency</span>
              <span className="font-semibold text-slate-900">{health?.latency_ms ? `${health.latency_ms} ms` : '—'}</span>
            </div>
            <div>
              <span className="text-slate-400 block text-[10px] uppercase font-bold">Environment</span>
              <span className="font-semibold text-slate-900 capitalize">{health?.environment || 'development'}</span>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
};
