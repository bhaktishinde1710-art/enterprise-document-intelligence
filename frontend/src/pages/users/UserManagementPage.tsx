import React, { useState } from 'react';
import { Users, Plus, Search, ShieldCheck } from 'lucide-react';
import { Card } from '../../components/common/Card';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { useAuth } from '../../context/AuthContext';
import { formatDate } from '../../utils/formatters';

export const UserManagementPage: React.FC = () => {
  const { user: currentUser } = useAuth();
  const [users, setUsers] = useState([
    {
      id: currentUser?.id || 1,
      username: currentUser?.username || 'admin',
      email: currentUser?.email || 'admin@enterprise.com',
      full_name: currentUser?.full_name || 'System Administrator',
      role: currentUser?.role || 'ADMIN',
      is_active: true,
      created_at: currentUser?.created_at || new Date().toISOString(),
    },
  ]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2">
            <h1 className="text-xl font-bold text-slate-900">User & Access Management</h1>
            <Badge variant="role">ADMIN ONLY</Badge>
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Manage enterprise operators, grant role-based authorizations, and audit user activations.
          </p>
        </div>
        <Button variant="primary" size="sm" leftIcon={<Plus className="w-4 h-4" />} onClick={() => alert('New user registration can also be invoked via /register or API.')}>
          Create New User
        </Button>
      </div>

      <Card title="Registered Enterprise Users">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-xs">
            <thead className="bg-slate-50 font-semibold text-slate-600">
              <tr>
                <th className="px-4 py-3 text-left">User</th>
                <th className="px-4 py-3 text-left">Role</th>
                <th className="px-4 py-3 text-left">Status</th>
                <th className="px-4 py-3 text-left">Created Date</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {users.map((u) => (
                <tr key={u.id} className="hover:bg-slate-50/80">
                  <td className="px-4 py-3">
                    <p className="font-semibold text-slate-900">{u.full_name || u.username}</p>
                    <p className="text-[11px] text-slate-400">{u.email}</p>
                  </td>
                  <td className="px-4 py-3">
                    <Badge variant="role">{u.role}</Badge>
                  </td>
                  <td className="px-4 py-3">
                    <Badge variant="status" statusValue={u.is_active ? 'HEALTHY' : 'UNHEALTHY'}>
                      {u.is_active ? 'Active' : 'Deactivated'}
                    </Badge>
                  </td>
                  <td className="px-4 py-3 text-slate-500">{formatDate(u.created_at)}</td>
                  <td className="px-4 py-3 text-right">
                    <Button variant="ghost" size="sm" onClick={() => alert(`Managing permissions for ${u.username}`)}>
                      Manage
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
};
