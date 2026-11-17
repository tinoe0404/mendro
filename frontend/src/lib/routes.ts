import type { Role } from './types';

export type ViewMode = 'local' | 'remote';

export interface RouteItem {
  path: string;
  label: string;
  description: string;
  nav: boolean;
}

export const LOCAL_ROUTES: RouteItem[] = [
  { path: '/', label: 'Overview', description: 'System health, gauges, and recent events', nav: true },
  { path: '/incidents', label: 'Incidents', description: 'Incident history and active status', nav: true },
  { path: '/incident', label: 'Incident Detail', description: 'Deep-dive into verification and evidence', nav: true },
  { path: '/alerts', label: 'Alerts', description: 'Notification outbox and delivery status', nav: true },
  { path: '/settings', label: 'Settings', description: 'Agent configuration and policy limits', nav: true },
  { path: '/demo', label: 'Demo', description: 'Interactive fault injection and verifier demo', nav: true },
  { path: '/login', label: 'Login', description: 'Authentication and session management', nav: false },
];

export const REMOTE_OWNER_ROUTES: RouteItem[] = [
  { path: '/', label: 'Machines', description: 'Multi-machine overview and fleet health', nav: true },
  { path: '/machine', label: 'Machine', description: 'Individual machine status and history', nav: false },
  { path: '/counts', label: 'Incident counts', description: 'Aggregated incident metrics and analytics', nav: true },
  { path: '/login', label: 'Login', description: 'Authentication and session management', nav: false },
];

export const REMOTE_ADMIN_ROUTES: RouteItem[] = [
  { path: '/admin/', label: 'Customers', description: 'All customers and machine health status', nav: true },
  { path: '/admin/customer', label: 'Customer', description: 'Customer machines and incident counts', nav: false },
  { path: '/admin/counts/', label: 'Incident counts', description: 'Incident counts by customer and week', nav: true },
  { path: '/login', label: 'Login', description: 'Authentication and session management', nav: false },
];

export const REMOTE_ROUTES = REMOTE_OWNER_ROUTES;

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
