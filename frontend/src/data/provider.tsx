'use client';

import React, { createContext, useContext, useMemo } from 'react';
import type { DataSource } from './source';
import { LocalAgentSource, RelaySource } from './live';
import { MockSource } from './mock/MockSource';
import { SystemClock } from '@/lib/clock';
import { POLLING_INTERVALS } from './constants';

export { POLLING_INTERVALS };

/** Alias used by layout wiring (Task 6). */
export const createDataSource = createDefaultSource;

export function createDefaultSource(
  dataSourceEnv?: string,
  viewEnv?: string
): DataSource {
  const dataSource =
    dataSourceEnv || process.env.NEXT_PUBLIC_DATA_SOURCE || 'mock';
  const view = viewEnv || process.env.NEXT_PUBLIC_MENDRO_VIEW || 'local';

  if (dataSource === 'mock') {
    return new MockSource({ seed: 42, clock: new SystemClock() });
  }

  if (dataSource === 'live') {
    if (view === 'remote') {
      return new RelaySource();
    }
    return new LocalAgentSource();
  }

  throw new Error(`Unknown NEXT_PUBLIC_DATA_SOURCE: "${dataSource}"`);
}

const DataContext = createContext<DataSource | null>(null);

export interface DataProviderProps {
  source?: DataSource;
  children: React.ReactNode;
}

export const DataProvider: React.FC<DataProviderProps> = ({
  source,
  children,
}) => {
  const activeSource = useMemo(() => {
    if (source) return source;
    return createDefaultSource();
  }, [source]);

  return (
    <DataContext.Provider value={activeSource}>{children}</DataContext.Provider>
  );
};

export function useDataSource(): DataSource {
  const context = useContext(DataContext);
  if (context) return context;
  return createDefaultSource();
}

