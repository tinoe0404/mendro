import {
  FAULT_TYPES,
  type Incident,
  type IncidentCount,
  type MachineStatus,
  type RemoteIncidentSummary,
} from '@/lib/types';
import { Mulberry32 } from './prng';

export function getMockMachines(now: number): MachineStatus[] {
  return [
    {
      id: 'm-01',
      name: 'Front counter PC',
      health: 'healthy',
      last_seen: now - 15,
      open_incidents: 0,
      customer_id: 'c-ndlovu',
      customer_name: 'Ndlovu Pharmacy',
    },
    {
      id: 'm-02',
      name: 'Back office workstation',
      health: 'attention',
      last_seen: now - 45,
      open_incidents: 1,
      customer_id: 'c-ndlovu',
      customer_name: 'Ndlovu Pharmacy',
    },
    {
      id: 'm-03',
      name: 'Inventory scanner terminal',
      health: 'unreachable',
      last_seen: now - 4 * 3600, // 4 hours ago (>= 3h)
      open_incidents: 0,
      customer_id: 'c-ndlovu',
      customer_name: 'Ndlovu Pharmacy',
    },
    {
      id: 'm-04',
      name: 'Till 1',
      health: 'healthy',
      last_seen: now - 30,
      open_incidents: 0,
      customer_id: 'c-chikwanha',
      customer_name: 'Chikwanha Hardware',
    },
    {
      id: 'm-05',
      name: 'Back office',
      health: 'unreachable',
      last_seen: now - 5 * 3600, // 5 hours ago
      open_incidents: 0,
      customer_id: 'c-chikwanha',
      customer_name: 'Chikwanha Hardware',
    },
    {
      id: 'm-06',
      name: 'Reception PC',
      health: 'healthy',
      last_seen: now - 60,
      open_incidents: 0,
      customer_id: 'c-moyo',
      customer_name: 'Moyo Clinic',
    },
    {
      id: 'm-07',
      name: 'Records PC',
      health: 'incident',
      last_seen: now - 20,
      open_incidents: 1,
      customer_id: 'c-moyo',
      customer_name: 'Moyo Clinic',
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

  const machineIdx = machines.findIndex((m) => m.id === id);

  // Distribute history incidents so that recent incident summaries exist for every machine
  const machineIncidents = history.filter((_, idx) => idx % machines.length === machineIdx);

  const recent: RemoteIncidentSummary[] = machineIncidents.map((inc) => {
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
  now: number = 1700000000,
  seed: number = 42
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

  const machines = getMockMachines(now);
  const rng = new Mulberry32(seed);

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

    for (const machine of machines) {
      for (const fault of FAULT_TYPES) {
        let count = 0;
        if (machine.id === 'm-01') {
          // m-01 retains the historical incident counts so Ndlovu Pharmacy owner view does not change
          count = history.filter(
            (inc) =>
              inc.fault_type === fault &&
              inc.opened_at >= weekStartSec &&
              inc.opened_at < weekEndSec
          ).length;
        } else if (machine.customer_id === 'c-ndlovu') {
          count = 0;
        } else {
          // Seeded deterministic counts for other customers
          count = rng.nextInt(0, 3);
        }

        result.push({
          week_start: weekStartStr,
          fault_type: fault,
          count,
          customer_id: machine.customer_id,
          machine_id: machine.id,
        });
      }
    }
  }

  return result;
}
