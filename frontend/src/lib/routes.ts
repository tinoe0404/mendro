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
  { path: '/incident', label: 'Incident Detail', description: 'Deep-dive into verification and evidence', nav: false },
  { path: '/alerts', label: 'Alerts', description: 'Notification outbox and delivery status', nav: true },
  { path: '/settings', label: 'Settings', description: 'Agent configuration and policy limits', nav: true },
  { path: '/demo', label: 'Demo', description: 'Interactive fault injection and verifier demo', nav: true },
  { path: '/login', label: 'Login', description: 'Authentication and session management', nav: false },
];

export const REMOTE_ROUTES: RouteItem[] = [
  { path: '/', label: 'Machines', description: 'Multi-machine overview and fleet health', nav: true },
  { path: '/machine', label: 'Machine', description: 'Individual machine status and history', nav: false },
  { path: '/counts', label: 'Incident counts', description: 'Aggregated incident metrics and analytics', nav: true },
  { path: '/login', label: 'Login', description: 'Authentication and session management', nav: false },
];

export function routesFor(view: ViewMode): RouteItem[] {
  if (view === 'local') {
    return LOCAL_ROUTES;
  }
  if (view === 'remote') {
    return REMOTE_ROUTES;
  }
  throw new Error(`Unknown view mode: ${String(view)}`);
}
