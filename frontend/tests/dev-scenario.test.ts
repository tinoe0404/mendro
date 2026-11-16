import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderHook } from '@testing-library/react';
import { useDevScenario } from '@/hooks/useDevScenario';
import type { DataSource } from '@/data/source';

describe('useDevScenario hook', () => {
  const originalLocation = window.location;
  let mockSource: Partial<DataSource>;

  beforeEach(() => {
    mockSource = {
      injectScenario: vi.fn().mockResolvedValue(undefined),
    };
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    Object.defineProperty(window, 'location', {
      writable: true,
      value: originalLocation,
    });
  });

  it('calls injectScenario when in development, mock source, and URL has valid ?demo=S1', () => {
    vi.stubEnv('NODE_ENV', 'development');
    delete (window as any).location;
    window.location = new URL('http://localhost:3000/?demo=S1') as any;

    renderHook(() => useDevScenario(mockSource as DataSource));

    expect(mockSource.injectScenario).toHaveBeenCalledTimes(1);
    expect(mockSource.injectScenario).toHaveBeenCalledWith('S1');
  });

  it('guards against double invocation in React strict mode', () => {
    vi.stubEnv('NODE_ENV', 'development');
    delete (window as any).location;
    window.location = new URL('http://localhost:3000/?demo=S3') as any;

    const { rerender } = renderHook(() => useDevScenario(mockSource as DataSource));
    rerender();

    expect(mockSource.injectScenario).toHaveBeenCalledTimes(1);
    expect(mockSource.injectScenario).toHaveBeenCalledWith('S3');
  });

  it('does nothing in production builds', () => {
    vi.stubEnv('NODE_ENV', 'production');
    delete (window as any).location;
    window.location = new URL('http://localhost:3000/?demo=S1') as any;

    renderHook(() => useDevScenario(mockSource as DataSource));

    expect(mockSource.injectScenario).not.toHaveBeenCalled();
  });

  it('does nothing if demo param is missing or not a valid ScenarioId', () => {
    vi.stubEnv('NODE_ENV', 'development');
    delete (window as any).location;
    window.location = new URL('http://localhost:3000/?demo=INVALID') as any;

    renderHook(() => useDevScenario(mockSource as DataSource));

    expect(mockSource.injectScenario).not.toHaveBeenCalled();
  });
});
