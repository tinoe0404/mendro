import type { FaultType, IncidentCount, MachineStatus } from './types';
import { type ComputedMachineState, machineState, fleetSummary } from './fleet';
import { windowTotal, mostCommon } from './counts';

export interface CustomerGroup {
  customer_id: string;
  customer_name: string;
  machines: MachineStatus[];
}

const STATE_PRIORITY: Record<ComputedMachineState, number> = {
  attention: 0,
  incident: 1,
  unreachable: 2,
  healthy: 3,
};

/**
 * Groups a flat list of machines by customer_id and customer_name.
 */
export function groupByCustomer(machines: MachineStatus[]): CustomerGroup[] {
  const map = new Map<string, CustomerGroup>();

  for (const machine of machines) {
    let group = map.get(machine.customer_id);
    if (!group) {
      group = {
        customer_id: machine.customer_id,
        customer_name: machine.customer_name,
        machines: [],
      };
      map.set(machine.customer_id, group);
    }
    group.machines.push(machine);
  }

  const result: CustomerGroup[] = [];
  map.forEach((g) => result.push(g));
  return result;
}

/**
 * Computes the worst state among a customer's machines (taking staleness into account).
 * Priority: attention > incident > unreachable > healthy.
 */
export function customerState(
  machines: MachineStatus[],
  now: number
): ComputedMachineState {
  if (machines.length === 0) return 'healthy';

  let worstState: ComputedMachineState = 'healthy';
  let minPriority = STATE_PRIORITY.healthy;

  for (const machine of machines) {
    const { state } = machineState(machine, now);
    const priority = STATE_PRIORITY[state];
    if (priority < minPriority) {
      minPriority = priority;
      worstState = state;
    }
  }

  return worstState;
}

/**
 * Builds a plain sentence summarizing how a customer's machines are doing.
 */
export function customerSummary(machines: MachineStatus[], now: number): string {
  return fleetSummary(machines, now).sentence;
}

/**
 * Computes the total incident count for a specific customer in the last N weeks.
 */
export function windowTotalFor(
  counts: IncidentCount[],
  customerId: string,
  windowWeeks: number
): number {
  const customerCounts = counts.filter((c) => c.customer_id === customerId);
  return windowTotal(customerCounts, windowWeeks);
}

/**
 * Returns the most common fault for a specific customer in the given window (default 12 weeks).
 */
export function mostCommonFor(
  counts: IncidentCount[],
  customerId: string,
  windowWeeks: number = 12
): { fault: FaultType; count: number } | null {
  const customerCounts = counts.filter((c) => c.customer_id === customerId);
  return mostCommon(customerCounts, windowWeeks);
}

/**
 * Generates CSV string for customer incident counts.
 * Columns: Customer, Week starting, Problem, Incidents
 */
export function adminCountsToCsv(
  counts: IncidentCount[],
  customerMap: Map<string, string>,
  faultNameMap: Record<FaultType, string>
): string {
  const headers = ['Customer', 'Week starting', 'Problem', 'Incidents'];
  const rows = counts.map((item) => {
    const customer = customerMap.get(item.customer_id) || item.customer_id;
    const problem = faultNameMap[item.fault_type] || item.fault_type;
    return [
      `"${customer.replace(/"/g, '""')}"`,
      `"${item.week_start}"`,
      `"${problem.replace(/"/g, '""')}"`,
      String(item.count),
    ].join(',');
  });

  return [headers.join(','), ...rows].join('\n');
}
