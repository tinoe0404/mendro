/**
 * Polling intervals in milliseconds per docs/FRONTEND_SPEC.md section 3 & task requirements.
 */
export const POLLING_INTERVALS = {
  overview: 2000,
  incidents: 3000,
  alerts: 3000,
  others: 5000,
} as const;

