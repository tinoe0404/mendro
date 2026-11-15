'use client';

import useSWR from 'swr';
import { useDataSource, POLLING_INTERVALS } from '@/data/provider';
import type { MachineStatus } from '@/lib/types';

export function useMachines() {
  const source = useDataSource();

  const { data, error, isLoading, mutate } = useSWR<MachineStatus[]>(
    'machines',
    () => source.listMachines(),
    {
      refreshInterval: POLLING_INTERVALS.others,
    }
  );

  return { data, error, isLoading, mutate };
}

