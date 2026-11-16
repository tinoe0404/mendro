import { describe, it, expect } from 'vitest';
import { routesFor, type ViewMode } from '@/lib/routes';

describe('routesFor', () => {
  it('returns exactly the specified local routes with nav flags', () => {
    const localRoutes = routesFor('local');
    const routesWithNav = localRoutes.map((r) => ({ path: r.path, nav: r.nav }));
    expect(routesWithNav).toEqual([
      { path: '/', nav: true },
      { path: '/incidents', nav: true },
      { path: '/incident', nav: true },
      { path: '/alerts', nav: true },
      { path: '/settings', nav: true },
      { path: '/demo', nav: true },
      { path: '/login', nav: false },
    ]);
  });

  it('returns exactly the specified remote routes with nav true', () => {
    const remoteRoutes = routesFor('remote');
    const routesWithNav = remoteRoutes.map((r) => ({ path: r.path, nav: r.nav }));
    expect(routesWithNav).toEqual([
      { path: '/', nav: true },
      { path: '/machine', nav: true },
      { path: '/counts', nav: true },
    ]);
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

