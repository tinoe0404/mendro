'use client';

import { useEffect, useRef } from 'react';
import type { DataSource } from '@/data/source';
import type { ScenarioId } from '@/lib/types';
import { SCENARIO_IDS } from '@/lib/types';

/**
 * In development, when the data source is mock and the URL has ?demo=S1..S7,
 * calls injectScenario once on mount.
 * Guards against React strict mode double-invocation.
 * Does nothing in production builds.
 */
export function useDevScenario(source: DataSource): void {
  const injectedRef = useRef(false);

  useEffect(() => {
    if (process.env.NODE_ENV !== 'development') return;

    // Remote view is strictly read-only: no scenario injection or dev commands
    const viewEnv = process.env.NEXT_PUBLIC_MENDRO_VIEW;
    if (viewEnv === 'remote') return;

    const dataSourceEnv =
      process.env.NEXT_PUBLIC_DATA_SOURCE || 'mock';
    if (dataSourceEnv !== 'mock') return;

    const params = new URLSearchParams(window.location.search);
    const demo = params.get('demo');
    if (!demo) return;

    if (!SCENARIO_IDS.includes(demo as ScenarioId)) return;

    // Guard against React strict mode double invocation
    if (injectedRef.current) return;
    injectedRef.current = true;

    source.injectScenario(demo as ScenarioId);
  }, [source]);
}
