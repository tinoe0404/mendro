'use client';

import useSWR from 'swr';
import { useDataSource, POLLING_INTERVALS } from '@/data/provider';
import type { IncidentFilter } from '@/data/source';
import type { Incident } from '@/lib/types';

export function useIncidents(filter?: IncidentFilter) {
  const source = useDataSource();

  const key = [
    'incidents',
    filter?.status || null,
    filter?.fault_type || null,
    filter?.q || null,
  ];

  const { data, error, isLoading, mutate } = useSWR<Incident[]>(
    key,
    () => source.listIncidents(filter),
    {
      refreshInterval: POLLING_INTERVALS.incidents,
    }
  );

  return { data, error, isLoading, mutate };
}

