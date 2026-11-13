import { describe, it, expect } from 'vitest';
import { routesFor, type ViewMode } from '@/lib/routes';

describe('routesFor', () => {
  it('returns exactly the specified local routes', () => {
    const localRoutes = routesFor('local');
    const paths = localRoutes.map((r) => r.path);
    expect(paths).toEqual([
      '/',
      '/incidents',
      '/incident',
      '/alerts',
      '/settings',
      '/demo',
      '/login',
    ]);
  });

  it('returns exactly the specified remote routes', () => {
    const remoteRoutes = routesFor('remote');
    const paths = remoteRoutes.map((r) => r.path);
    expect(paths).toEqual(['/', '/machine', '/counts']);
  });

  it('provides label and destination for every route', () => {
    for (const view of ['local', 'remote'] as ViewMode[]) {
      const routes = routesFor(view);
      expect(routes.length).toBeGreaterThan(0);
      for (const r of routes) {
        expect(r.path).toMatch(/^\//);
        expect(r.label).toBeTruthy();
        expect(typeof r.label).toBe('string');
      }
    }
  });

  it('throws or handles unknown view mode gracefully', () => {
    // @ts-expect-error testing invalid view argument
    expect(() => routesFor('invalid')).toThrow(/unknown view mode/i);
  });
});

