import { FAULT_TYPES, type Incident, type IncidentCount, type MachineStatus, type RemoteIncidentSummary } from '@/lib/types';

export function getMockMachines(now: number): MachineStatus[] {
  return [
    {
      id: 'm-01',
      name: 'Front counter PC',
      health: 'healthy',
      last_seen: now - 15,
      open_incidents: 0,
    },
    {
      id: 'm-02',
      name: 'Back office workstation',
      health: 'attention',
      last_seen: now - 45,
      open_incidents: 1,
    },
    {
      id: 'm-03',
      name: 'Inventory scanner terminal',
      health: 'unreachable',
      last_seen: now - 4 * 3600, // 4 hours ago (>= 3h)
      open_incidents: 0,
    },
  ];
}

export const MOCK_MACHINES = getMockMachines(1700000000);

export function getMachineDetail(
  id: string,
  history: Incident[],
  now: number
): { machine: MachineStatus; recent: RemoteIncidentSummary[] } | null {
  const machines = getMockMachines(now);
  const machine = machines.find((m) => m.id === id);
  if (!machine) return null;

  const recent: RemoteIncidentSummary[] = history.slice(0, 10).map((inc) => {
    let outcome: RemoteIncidentSummary['outcome'] = 'cleared';
    if (inc.status === 'resolved') outcome = 'fixed';
    else if (inc.status === 'rolled_back') outcome = 'rolled_back';
    else if (inc.status === 'blocked') outcome = 'blocked';
    else if (inc.status === 'deferred') outcome = 'deferred';

    const lastPlan = inc.plans[inc.plans.length - 1] ?? null;
    const lastDecision = inc.decisions[inc.decisions.length - 1] ?? null;

    return {
      id: inc.id,
      machine_id: id,
      fault_type: inc.fault_type,
      operation: lastPlan ? lastPlan.operation : null,
      verdict: lastDecision ? lastDecision.verdict : null,
      outcome,
      opened_at: inc.opened_at,
      closed_at: inc.closed_at,
    };
  });

  return { machine, recent };
}

export function generateIncidentCounts(
  history: Incident[],
  now: number = 1700000000
): IncidentCount[] {
  const result: IncidentCount[] = [];
  const nowDate = new Date(now * 1000);
  const dayMs = 24 * 60 * 60 * 1000;
  const weekMs = 7 * dayMs;

  const currentUtcDay = nowDate.getUTCDay();
  const daysSinceMonday = (currentUtcDay + 6) % 7;
  const currentMondayUtc = new Date(
    Date.UTC(
      nowDate.getUTCFullYear(),
      nowDate.getUTCMonth(),
      nowDate.getUTCDate() - daysSinceMonday
    )
  );

  // 12 weeks: from 11 weeks ago to current week
  for (let w = 11; w >= 0; w--) {
    const weekStartTime = new Date(currentMondayUtc.getTime() - w * weekMs);
    const weekEndTime = new Date(weekStartTime.getTime() + weekMs);

    const weekStartSec = Math.floor(weekStartTime.getTime() / 1000);
    const weekEndSec = Math.floor(weekEndTime.getTime() / 1000);

    const yyyy = weekStartTime.getUTCFullYear();
    const mm = String(weekStartTime.getUTCMonth() + 1).padStart(2, '0');
    const dd = String(weekStartTime.getUTCDate()).padStart(2, '0');
    const weekStartStr = `${yyyy}-${mm}-${dd}`;

    for (const fault of FAULT_TYPES) {
      const count = history.filter(
        (inc) =>
          inc.fault_type === fault &&
          inc.opened_at >= weekStartSec &&
          inc.opened_at < weekEndSec
      ).length;

      result.push({
        week_start: weekStartStr,
        fault_type: fault,
        count,
      });
    }
  }

  return result;
}
