import React from 'react';
import { getStatusColor } from '../../utils/formatters';

interface BadgeProps {
  children: React.ReactNode;
  variant?: 'status' | 'role' | 'outline' | 'neutral';
  statusValue?: string;
  className?: string;
}

export const Badge: React.FC<BadgeProps> = ({
  children,
  variant = 'status',
  statusValue,
  className = '',
}) => {
  if (variant === 'status' && statusValue) {
    const { bg, text, border } = getStatusColor(statusValue);
    return (
      <span
        className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${bg} ${text} ${border} ${className}`}
      >
        <span className="w-1.5 h-1.5 rounded-full bg-current mr-1.5 opacity-80" />
        {children}
      </span>
    );
  }

  if (variant === 'role') {
    const roleColors: Record<string, string> = {
      ADMIN: 'bg-purple-50 text-purple-700 border-purple-200',
      REVIEWER: 'bg-indigo-50 text-indigo-700 border-indigo-200',
      EMPLOYEE: 'bg-sky-50 text-sky-700 border-sky-200',
      AUDITOR: 'bg-teal-50 text-teal-700 border-teal-200',
    };
    const color = roleColors[String(children).toUpperCase()] || 'bg-slate-50 text-slate-700 border-slate-200';
    return (
      <span
        className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-semibold uppercase tracking-wider border ${color} ${className}`}
      >
        {children}
      </span>
    );
  }

  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-md text-xs font-medium bg-slate-100 text-slate-700 border border-slate-200 ${className}`}
    >
      {children}
    </span>
  );
};
