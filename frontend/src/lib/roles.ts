import type { Role } from './types';
import type { ViewMode, RouteItem } from './routes';
import { LOCAL_ROUTES, REMOTE_OWNER_ROUTES, REMOTE_ADMIN_ROUTES } from './routes';

export function homeFor(role: Role): string {
  if (role === 'admin') {
    return '/admin/';
  }
  return '/';
}

export function canAccess(role: Role, pathname: string): boolean {
  const pathWithoutQuery = pathname.split('?')[0] || '/';
  const normalized = pathWithoutQuery.replace(/\/$/, '') || '/';

  if (role === 'admin') {
    const adminAllowed = ['/admin', '/admin/customer', '/admin/counts', '/login'];
    return adminAllowed.includes(normalized);
  }

  // Owner
  const ownerAllowed = ['/', '/machine', '/counts', '/login'];
  return ownerAllowed.includes(normalized);
}

export function routesFor(view: ViewMode, role?: Role): RouteItem[] {
  if (view === 'local') {
    return LOCAL_ROUTES;
  }
  if (view === 'remote') {
    if (role === 'admin') {
      return REMOTE_ADMIN_ROUTES;
    }
    return REMOTE_OWNER_ROUTES;
  }
  throw new Error(`Unknown view mode: ${String(view)}`);
}
