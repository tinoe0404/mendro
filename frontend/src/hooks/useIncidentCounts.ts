'use client';

import useSWR from 'swr';
import { useDataSource, POLLING_INTERVALS } from '@/data/provider';
import type { IncidentCount } from '@/lib/types';

export function useIncidentCounts() {
  const source = useDataSource();

  const { data, error, isLoading, mutate } = useSWR<IncidentCount[]>(
    'incident_counts',
    () => source.getIncidentCounts(),
    {
      refreshInterval: POLLING_INTERVALS.others,
    }
  );

  return { data, error, isLoading, mutate };
}

