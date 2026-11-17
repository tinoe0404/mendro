import { describe, it, expect } from 'vitest';
import { homeFor, canAccess, routesFor } from '@/lib/roles';
import type { Role } from '@/lib/types';

describe('Role logic (src/lib/roles.ts)', () => {
  describe('homeFor', () => {
    it('returns / for owner role', () => {
      expect(homeFor('owner')).toBe('/');
    });

    it('returns /admin/ for admin role', () => {
      expect(homeFor('admin')).toBe('/admin/');
    });
  });

  describe('canAccess', () => {
    it('allows owner access to owner and shared routes only', () => {
      const ownerAllowed = ['/', '/machine', '/machine?id=m-01', '/counts', '/login'];
      for (const path of ownerAllowed) {
        expect(canAccess('owner', path)).toBe(true);
      }

      const ownerForbidden = ['/admin', '/admin/', '/admin/customer', '/admin/counts'];
      for (const path of ownerForbidden) {
        expect(canAccess('owner', path)).toBe(false);
      }
    });

    it('allows admin access to admin and shared routes only', () => {
      const adminAllowed = ['/admin', '/admin/', '/admin/customer', '/admin/customer?id=c-ndlovu', '/admin/counts', '/login'];
      for (const path of adminAllowed) {
        expect(canAccess('admin', path)).toBe(true);
      }

      const adminForbidden = ['/', '/machine', '/machine?id=m-01', '/counts'];
      for (const path of adminForbidden) {
        expect(canAccess('admin', path)).toBe(false);
      }
    });
  });

  describe('routesFor', () => {
    it('returns local routes for local view regardless of role', () => {
      const localOwner = routesFor('local', 'owner');
      const localAdmin = routesFor('local', 'admin');
      const localDefault = routesFor('local');

      expect(localOwner.map((r) => r.path)).toContain('/incidents');
      expect(localAdmin.map((r) => r.path)).toContain('/incidents');
      expect(localDefault.map((r) => r.path)).toContain('/incidents');
    });

    it('returns owner routes for remote view with owner role', () => {
      const routes = routesFor('remote', 'owner');
      const navRoutes = routes.filter((r) => r.nav).map((r) => r.path);
      const nonNavRoutes = routes.filter((r) => !r.nav).map((r) => r.path);

      expect(navRoutes).toEqual(['/', '/counts']);
      expect(nonNavRoutes).toContain('/machine');
      expect(nonNavRoutes).toContain('/login');
      expect(routes.some((r) => r.path.startsWith('/admin'))).toBe(false);
    });

    it('returns admin routes for remote view with admin role', () => {
      const routes = routesFor('remote', 'admin');
      const navRoutes = routes.filter((r) => r.nav).map((r) => r.path);
      const nonNavRoutes = routes.filter((r) => !r.nav).map((r) => r.path);

      expect(navRoutes).toEqual(['/admin/', '/admin/counts/']);
      expect(nonNavRoutes).toContain('/admin/customer');
      expect(nonNavRoutes).toContain('/login');
      expect(routes.some((r) => r.path === '/')).toBe(false);
      expect(routes.some((r) => r.path === '/machine')).toBe(false);
    });
  });
});
