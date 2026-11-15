'use client';

import useSWR from 'swr';
import { useDataSource, POLLING_INTERVALS } from '@/data/provider';
import type { Incident } from '@/lib/types';

export function useIncident(id: string | null) {
  const source = useDataSource();

  const key = id ? ['incident', id] : null;

  const { data, error, isLoading, mutate } = useSWR<Incident | null>(
    key,
    () => (id ? source.getIncident(id) : null),
    {
      refreshInterval: POLLING_INTERVALS.incidents,
    }
  );

  return { data, error, isLoading, mutate };
}

