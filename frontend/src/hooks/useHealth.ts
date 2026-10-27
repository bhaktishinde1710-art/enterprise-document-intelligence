import { useState, useEffect, useCallback } from 'react';
import api from '../services/api';
import { HealthResponse } from '../types/monitoring';

export const useHealth = (pollIntervalMs = 30000) => {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchHealth = useCallback(async () => {
    try {
      const response = await api.get<HealthResponse>('/health');
      setHealth(response.data);
      setError(null);
    } catch (err: any) {
      setError(err?.message || 'Unable to connect to backend service.');
      setHealth(null);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchHealth();
    if (pollIntervalMs > 0) {
      const interval = setInterval(fetchHealth, pollIntervalMs);
      return () => clearInterval(interval);
    }
  }, [fetchHealth, pollIntervalMs]);

  return { health, isLoading, error, refresh: fetchHealth };
};
