'use client';

import useSWR from 'swr';
import { useDataSource, POLLING_INTERVALS } from '@/data/provider';
import type { Settings } from '@/lib/types';

export function useSettings(enabled: boolean = true) {
  const source = useDataSource();

  const { data, error, isLoading, mutate } = useSWR<Settings>(
    enabled ? 'settings' : null,
    () => source.getSettings(),
    {
      refreshInterval: POLLING_INTERVALS.others,
    }
  );

  return { data, error, isLoading, mutate };
}

