'use client';

import useSWR from 'swr';
import { useDataSource, POLLING_INTERVALS } from '@/data/provider';
import type { MachineStatus, RemoteIncidentSummary } from '@/lib/types';

export function useMachine(id: string | null) {
  const source = useDataSource();

  const key = id ? ['machine', id] : null;

  const { data, error, isLoading, mutate } = useSWR<{
    machine: MachineStatus;
    recent: RemoteIncidentSummary[];
  } | null>(key, () => (id ? source.getMachine(id) : null), {
    refreshInterval: POLLING_INTERVALS.others,
  });

  return { data, error, isLoading, mutate };
}

