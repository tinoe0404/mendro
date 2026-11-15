'use client';

import useSWR from 'swr';
import { useDataSource, POLLING_INTERVALS } from '@/data/provider';
import type { Notification } from '@/lib/types';

export function useAlerts() {
  const source = useDataSource();

  const { data, error, isLoading, mutate } = useSWR<Notification[]>(
    'alerts',
    () => source.listAlerts(),
    {
      refreshInterval: POLLING_INTERVALS.alerts,
    }
  );

  return { data, error, isLoading, mutate };
}

