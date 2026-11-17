import { describe, it, expect } from 'vitest';
import { routesFor } from '@/lib/routes';

// Map each route to its expected document title in the format specified by Task 15
export function expectedTitleForRoute(
  path: string,
  view: 'local' | 'remote',
  params?: { incidentId?: string; machineName?: string; customerName?: string }
): string {
  // Normalize trailing slashes
  const cleanPath = path !== '/' && path.endsWith('/') ? path.slice(0, -1) : path;

  if (cleanPath === '/') {
    return view === 'local' ? 'Overview · Mendro' : 'Your machines · Mendro';
  }
  if (cleanPath === '/incidents') {
    return 'Incidents · Mendro';
  }
  if (cleanPath === '/incident') {
    return params?.incidentId ? `${params.incidentId} · Mendro` : 'Incident detail · Mendro';
  }
  if (cleanPath === '/alerts') {
    return 'Alerts · Mendro';
  }
  if (cleanPath === '/settings') {
    return 'Settings · Mendro';
  }
  if (cleanPath === '/demo') {
    return 'Demonstration · Mendro';
  }
  if (cleanPath === '/login') {
    return 'Sign in · Mendro';
  }
  if (cleanPath === '/counts') {
    return 'Incident counts · Mendro';
  }
  if (cleanPath === '/machine') {
    return params?.machineName ? `${params.machineName} · Mendro` : 'Machine detail · Mendro';
  }
  if (cleanPath === '/admin') {
    return 'Customers · Mendro';
  }
  if (cleanPath === '/admin/customer') {
    return params?.customerName ? `${params.customerName} · Mendro` : 'Customer detail · Mendro';
  }
  if (cleanPath === '/admin/counts') {
    return 'Incident counts · Mendro';
  }
  if (cleanPath === '/404' || cleanPath === '/404.html') {
    return 'Page not found · Mendro';
  }
  return 'Mendro';
}

describe('Document metadata and route titles', () => {
  it('defines unique expected titles in "[Name] · Mendro" format for all local routes', () => {
    const localRoutes = routesFor('local');
    const titles = new Set<string>();

    for (const route of localRoutes) {
      const title = expectedTitleForRoute(route.path, 'local');
      expect(title).toMatch(/ · Mendro$/);
      titles.add(title);
    }

    // Every defined route has a unique title
    expect(titles.size).toBe(localRoutes.length);

    // Specific parameter variations
    const incidentWithIdTitle = expectedTitleForRoute('/incident', 'local', { incidentId: 'INC-0012' });
    const notFoundTitle = expectedTitleForRoute('/404', 'local');

    expect(expectedTitleForRoute('/', 'local')).toBe('Overview · Mendro');
    expect(expectedTitleForRoute('/login', 'local')).toBe('Sign in · Mendro');
    expect(expectedTitleForRoute('/demo', 'local')).toBe('Demonstration · Mendro');
    expect(incidentWithIdTitle).toBe('INC-0012 · Mendro');
    expect(notFoundTitle).toBe('Page not found · Mendro');
  });

  it('defines unique expected titles for all remote owner routes', () => {
    const ownerRoutes = routesFor('remote', 'owner');
    const titles = new Set<string>();

    for (const route of ownerRoutes) {
      const title = expectedTitleForRoute(route.path, 'remote');
      expect(title).toMatch(/ · Mendro$/);
      titles.add(title);
    }

    // Every defined owner route has a unique title
    expect(titles.size).toBe(ownerRoutes.length);

    expect(expectedTitleForRoute('/', 'remote')).toBe('Your machines · Mendro');
    expect(expectedTitleForRoute('/counts', 'remote')).toBe('Incident counts · Mendro');

    const machineTitle = expectedTitleForRoute('/machine', 'remote', { machineName: 'Till 1' });
    expect(machineTitle).toBe('Till 1 · Mendro');
  });

  it('defines unique expected titles for all remote admin routes', () => {
    const adminRoutes = routesFor('remote', 'admin');
    const titles = new Set<string>();

    for (const route of adminRoutes) {
      const title = expectedTitleForRoute(route.path, 'remote');
      expect(title).toMatch(/ · Mendro$/);
      titles.add(title);
    }

    expect(titles.size).toBe(adminRoutes.length);

    expect(expectedTitleForRoute('/admin', 'remote')).toBe('Customers · Mendro');
    expect(expectedTitleForRoute('/admin/counts', 'remote')).toBe('Incident counts · Mendro');

    const customerTitle = expectedTitleForRoute('/admin/customer', 'remote', { customerName: 'Ndlovu Pharmacy' });
    expect(customerTitle).toBe('Ndlovu Pharmacy · Mendro');
  });
});
