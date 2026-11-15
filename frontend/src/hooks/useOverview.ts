'use client';

import useSWR from 'swr';
import { useDataSource, POLLING_INTERVALS } from '@/data/provider';
import type { Overview } from '@/lib/types';

export function useOverview() {
  const source = useDataSource();

  const { data, error, isLoading, mutate } = useSWR<Overview>(
    'overview',
    () => source.getOverview(),
    {
      refreshInterval: POLLING_INTERVALS.overview,
    }
  );

  return { data, error, isLoading, mutate };
}

