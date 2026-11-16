import type { StatusPillState } from '@/components/ui/StatusPill';
import type { Verdict, RemoteIncidentSummary } from './types';
import type { ComputedMachineState } from './fleet';

export const PRIVACY_LINE =
  'This view shows summaries only. Detailed readings and safety checks stay on each machine.';

export interface RemotePillConfig {
  state: StatusPillState;
  label: string;
}

/**
 * State pills for remote machine cards and status headers.
 */
export function machineStatePill(state: ComputedMachineState): RemotePillConfig {
  switch (state) {
    case 'healthy':
      return { state: 'approve', label: 'Healthy' };
    case 'incident':
      return { state: 'in-progress', label: 'Fixing a problem' };
    case 'attention':
      return { state: 'block', label: 'Needs attention' };
    case 'unreachable':
      return { state: 'not-run', label: 'Not heard from' };
  }
}

/**
 * Formats silence text for unreachable machines.
 * Example: "Not heard from for 3 hours. The machine may be offline or switched off."
 */
export function silenceText(duration: number | string): string {
  let formattedDuration = '';

  if (typeof duration === 'string') {
    formattedDuration = duration;
  } else {
    const totalSecs = Math.max(0, duration);
    if (totalSecs >= 86400) {
      const days = Math.floor(totalSecs / 86400);
      formattedDuration = days === 1 ? '1 day' : `${days} days`;
    } else if (totalSecs >= 3600) {
      const hours = Math.floor(totalSecs / 3600);
      formattedDuration = hours === 1 ? '1 hour' : `${hours} hours`;
    } else {
      const mins = Math.max(1, Math.floor(totalSecs / 60));
      formattedDuration = mins === 1 ? '1 minute' : `${mins} minutes`;
    }
  }

  return `Not heard from for ${formattedDuration}. The machine may be offline or switched off.`;
}

/**
 * Last known open incidents status for unreachable machines.
 */
export function lastKnownText(openIncidents: number): string {
  if (openIncidents <= 0) {
    return 'Last known: no open problems.';
  }
  if (openIncidents === 1) {
    return 'Last known: 1 problem being fixed.';
  }
  return `Last known: ${openIncidents} problems being fixed.`;
}

/**
 * Open problems description for reachable machines.
 */
export function openProblemsText(openIncidents: number): string {
  if (openIncidents <= 0) {
    return 'No open problems';
  }
  if (openIncidents === 1) {
    return '1 problem being fixed';
  }
  return `${openIncidents} problems being fixed`;
}

/**
 * Status pill mapping for incident summaries in remote views.
 */
export function outcomePill(outcome: RemoteIncidentSummary['outcome']): RemotePillConfig {
  switch (outcome) {
    case 'fixed':
      return { state: 'approve', label: 'Fixed' };
    case 'rolled_back':
      return { state: 'rolled-back', label: 'Undone' };
    case 'blocked':
      return { state: 'block', label: 'Stopped' };
    case 'deferred':
      return { state: 'defer', label: 'Held' };
    case 'cleared':
      return { state: 'not-run', label: 'Cleared' };
  }
}

/**
 * Plain-language words for safety checks column.
 */
export function safetyCheckWord(verdict: Verdict | null | undefined): string {
  if (!verdict) return 'None';
  switch (verdict) {
    case 'APPROVE':
      return 'Approved';
    case 'BLOCK':
      return 'Stopped';
    case 'DEFER':
      return 'Held';
    default:
      return 'None';
  }
}
