export type ViewMode = 'local' | 'remote';

export interface RouteItem {
  path: string;
  label: string;
  description: string;
}

export const LOCAL_ROUTES: RouteItem[] = [
  { path: '/', label: 'Overview', description: 'System health, gauges, and recent events' },
  { path: '/incidents', label: 'Incidents', description: 'Incident history and active status' },
  { path: '/incident', label: 'Incident Detail', description: 'Deep-dive into verification and evidence' },
  { path: '/alerts', label: 'Alerts', description: 'Notification outbox and delivery status' },
  { path: '/settings', label: 'Settings', description: 'Agent configuration and policy limits' },
  { path: '/demo', label: 'Demo', description: 'Interactive fault injection and verifier demo' },
  { path: '/login', label: 'Login', description: 'Authentication and session management' },
];

export const REMOTE_ROUTES: RouteItem[] = [
  { path: '/', label: 'Fleet', description: 'Multi-machine overview and fleet health' },
  { path: '/machine', label: 'Machine', description: 'Individual machine status and history' },
  { path: '/counts', label: 'Counts', description: 'Aggregated incident metrics and analytics' },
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

