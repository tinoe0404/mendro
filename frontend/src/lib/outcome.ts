import type { Incident } from './types';
import type { StatusPillState } from '@/components/ui/StatusPill';
import { OPERATION_NAMES } from './names';

export type OutcomeKind =
  | 'fixed'
  | 'held'
  | 'undone'
  | 'cleared'
  | 'in_progress'
  | 'blocked';

export interface OutcomeInfo {
  kind: OutcomeKind;
  label: string;
  pill: StatusPillState;
  note?: string;
}

/**
 * Pure function mapping an incident to its user-facing outcome representation.
 */
export function outcomeFor(incident: Incident): OutcomeInfo {
  switch (incident.status) {
    case 'resolved': {
      const isRetried =
        (incident.plans && incident.plans.length >= 2) ||
        incident.plans.some((p) => p.attempt === 2) ||
        incident.decisions.some((d) => d.verdict === 'BLOCK');

      return {
        kind: 'fixed',
        label: 'Fixed',
        pill: 'approve',
        note: isRetried ? 'Second attempt' : undefined,
      };
    }

    case 'deferred':
      return {
        kind: 'held',
        label: 'Held',
        pill: 'defer',
      };

    case 'rolled_back':
      return {
        kind: 'undone',
        label: 'Undone',
        pill: 'rolled-back',
      };

    case 'cleared':
      return {
        kind: 'cleared',
        label: 'Cleared',
        pill: 'not-run',
      };

    case 'open':
    case 'planning':
    case 'verifying':
    case 'executing':
      return {
        kind: 'in_progress',
        label: 'In progress',
        pill: 'in-progress',
      };

    case 'blocked':
      return {
        kind: 'blocked',
        label: 'Stopped',
        pill: 'block',
      };

    default:
      return {
        kind: 'cleared',
        label: 'Cleared',
        pill: 'not-run',
      };
  }
}

/**
 * Returns the plain operation name of the last plan, or "None" when there is no plan.
 */
export function actionLabel(incident: Incident): string {
  if (incident.plans && incident.plans.length > 0) {
    const lastPlan = incident.plans[incident.plans.length - 1];
    return OPERATION_NAMES[lastPlan.operation] ?? lastPlan.operation;
  }
  return 'None';
}
