import React from 'react';
import { ShieldAlert, ArrowLeft } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { UserRole } from '../../types/auth';
import { useAuth } from '../../context/AuthContext';
import { Button } from '../common/Button';

interface AccessDeniedProps {
  requiredRoles?: UserRole[];
}

export const AccessDenied: React.FC<AccessDeniedProps> = ({ requiredRoles = [] }) => {
  const navigate = useNavigate();
  const { user } = useAuth();

  return (
    <div className="min-h-[70vh] flex flex-col items-center justify-center p-6 text-center">
      <div className="w-16 h-16 rounded-full bg-rose-50 text-rose-600 flex items-center justify-center mb-5 border border-rose-100 shadow-sm">
        <ShieldAlert className="w-8 h-8" />
      </div>
      <h2 className="text-2xl font-bold text-slate-900 mb-2">Access Restricted (403 Forbidden)</h2>
      <p className="text-sm text-slate-600 max-w-md mb-4">
        Your current role (<span className="font-semibold text-slate-800">{user?.role || 'Unknown'}</span>) does not have authorization to view this module.
      </p>
      {requiredRoles.length > 0 && (
        <div className="bg-slate-100 rounded-lg px-4 py-2 text-xs text-slate-700 mb-6 border border-slate-200">
          Required Role: <span className="font-semibold">{requiredRoles.join(' or ')}</span>
        </div>
      )}
      <div className="flex space-x-3">
        <Button variant="outline" leftIcon={<ArrowLeft className="w-4 h-4" />} onClick={() => navigate(-1)}>
          Go Back
        </Button>
        <Button variant="primary" onClick={() => navigate('/dashboard')}>
          Go to Dashboard
        </Button>
      </div>
    </div>
  );
};
