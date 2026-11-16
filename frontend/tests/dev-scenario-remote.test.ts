import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderHook } from '@testing-library/react';
import { useDevScenario } from '@/hooks/useDevScenario';
import type { DataSource } from '@/data/source';

describe('useDevScenario in remote view', () => {
  const originalLocation = window.location;
  let mockSource: Partial<DataSource>;

  beforeEach(() => {
    mockSource = {
      injectScenario: vi.fn().mockResolvedValue(undefined),
      setOffline: vi.fn().mockResolvedValue(undefined),
      resetDemo: vi.fn().mockResolvedValue(undefined),
    };
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    Object.defineProperty(window, 'location', {
      writable: true,
      value: originalLocation,
    });
  });

  it('does nothing in remote view even in development with ?demo=S1', () => {
    vi.stubEnv('NODE_ENV', 'development');
    vi.stubEnv('NEXT_PUBLIC_MENDRO_VIEW', 'remote');
    vi.stubEnv('NEXT_PUBLIC_DATA_SOURCE', 'mock');

    delete (window as any).location;
    window.location = new URL('http://localhost:3001/?demo=S1') as any;

    renderHook(() => useDevScenario(mockSource as DataSource));

    expect(mockSource.injectScenario).not.toHaveBeenCalled();
    expect(mockSource.setOffline).not.toHaveBeenCalled();
    expect(mockSource.resetDemo).not.toHaveBeenCalled();
  });
});
