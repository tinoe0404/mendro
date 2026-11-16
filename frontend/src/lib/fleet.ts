import type { MachineStatus } from './types';

/**
 * Snapshots are sent when a connection allows, so some silence is normal.
 * A machine not seen for longer than 15 minutes is considered stale.
 */
export const STALE_AFTER_MINUTES = 15;

export type ComputedMachineState = 'healthy' | 'incident' | 'attention' | 'unreachable';

export interface MachineStateResult {
  state: ComputedMachineState;
  stale: boolean;
  silentFor: number;
}

/**
 * Computes machine operational state based on reported health and silence duration.
 * A machine is unreachable when its health is 'unreachable' or silence exceeds STALE_AFTER_MINUTES.
 */
export function machineState(machine: MachineStatus, now: number): MachineStateResult {
  const silentFor = Math.max(0, now - machine.last_seen);
  const stale = silentFor > STALE_AFTER_MINUTES * 60;
  const state: ComputedMachineState =
    machine.health === 'unreachable' || stale ? 'unreachable' : machine.health;

  return { state, stale, silentFor };
}

const STATE_PRIORITY: Record<ComputedMachineState, number> = {
  attention: 0,
  incident: 1,
  unreachable: 2,
  healthy: 3,
};

/**
 * Sorts machines: attention first, then incident, then unreachable, then healthy.
 * Alphabetical by name within a group, stable.
 */
export function sortMachines(machines: MachineStatus[], now: number): MachineStatus[] {
  return machines
    .map((machine, index) => ({
      machine,
      state: machineState(machine, now).state,
      index,
    }))
    .sort((a, b) => {
      const priorityDiff = STATE_PRIORITY[a.state] - STATE_PRIORITY[b.state];
      if (priorityDiff !== 0) return priorityDiff;
      const nameDiff = a.machine.name.localeCompare(b.machine.name);
      if (nameDiff !== 0) return nameDiff;
      return a.index - b.index;
    })
    .map((item) => item.machine);
}

export interface FleetCounts {
  healthy: number;
  incident: number;
  attention: number;
  unreachable: number;
  total: number;
}

export interface FleetSummaryResult {
  counts: FleetCounts;
  sentence: string;
}

/**
 * Summarizes the fleet counts per state and builds a plain-language sentence.
 * Singular "1 machine." Omit zero groups.
 * Example: "3 machines. 1 healthy, 1 fixing a problem, 1 not heard from."
 */
export function fleetSummary(machines: MachineStatus[], now: number): FleetSummaryResult {
  const counts: FleetCounts = {
    healthy: 0,
    incident: 0,
    attention: 0,
    unreachable: 0,
    total: machines.length,
  };

  for (const machine of machines) {
    const { state } = machineState(machine, now);
    counts[state]++;
  }

  const noun = counts.total === 1 ? 'machine' : 'machines';
  const prefix = `${counts.total} ${noun}.`;

  if (counts.total === 0) {
    return { counts, sentence: prefix };
  }

  const parts: string[] = [];
  if (counts.healthy > 0) {
    parts.push(`${counts.healthy} healthy`);
  }
  if (counts.incident > 0) {
    parts.push(
      `${counts.incident} ${counts.incident === 1 ? 'fixing a problem' : 'fixing problems'}`
    );
  }
  if (counts.attention > 0) {
    parts.push(
      `${counts.attention} ${counts.attention === 1 ? 'needs attention' : 'need attention'}`
    );
  }
  if (counts.unreachable > 0) {
    parts.push(`${counts.unreachable} not heard from`);
  }

  const sentence = parts.length > 0 ? `${prefix} ${parts.join(', ')}.` : prefix;
  return { counts, sentence };
}
