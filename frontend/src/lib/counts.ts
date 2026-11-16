import type { FaultType, IncidentCount } from './types';

export interface WeekTotal {
  week: string;
  count: number;
}

export interface FaultTotal {
  fault: FaultType;
  count: number;
}

/**
 * Sums incident counts across faults per week, sorted oldest to newest.
 */
export function totalsByWeek(data: IncidentCount[]): WeekTotal[] {
  const map = new Map<string, number>();

  for (const item of data) {
    const current = map.get(item.week_start) || 0;
    map.set(item.week_start, current + item.count);
  }

  const result: WeekTotal[] = [];
  map.forEach((count, week) => {
    result.push({ week, count });
  });

  return result.sort((a, b) => a.week.localeCompare(b.week));
}

/**
 * Sums incident counts across all weeks per fault, sorted highest to lowest, stable.
 */
export function totalsByFault(data: IncidentCount[]): FaultTotal[] {
  const map = new Map<FaultType, number>();

  for (const item of data) {
    const current = map.get(item.fault_type) || 0;
    map.set(item.fault_type, current + item.count);
  }

  const result: FaultTotal[] = [];
  map.forEach((count, fault) => {
    result.push({ fault, count });
  });

  return result.sort((a, b) => b.count - a.count);
}

/**
 * Sums counts in the last N distinct weeks (from latest week backwards).
 */
export function windowTotal(data: IncidentCount[], weeks: number): number {
  if (data.length === 0 || weeks <= 0) return 0;

  const distinctWeeks = Array.from(new Set(data.map((d) => d.week_start))).sort();
  const targetWeeks = new Set(distinctWeeks.slice(-weeks));

  let total = 0;
  for (const item of data) {
    if (targetWeeks.has(item.week_start)) {
      total += item.count;
    }
  }

  return total;
}

/**
 * Returns the fault with the highest total count in the last N weeks, or null if no counts.
 */
export function mostCommon(
  data: IncidentCount[],
  weeks: number
): { fault: FaultType; count: number } | null {
  if (data.length === 0 || weeks <= 0) return null;

  const distinctWeeks = Array.from(new Set(data.map((d) => d.week_start))).sort();
  const targetWeeks = new Set(distinctWeeks.slice(-weeks));

  const faultCounts = new Map<FaultType, number>();
  let hasAnyCount = false;

  for (const item of data) {
    if (targetWeeks.has(item.week_start)) {
      const current = faultCounts.get(item.fault_type) || 0;
      const updated = current + item.count;
      faultCounts.set(item.fault_type, updated);
      if (updated > 0) hasAnyCount = true;
    }
  }

  if (!hasAnyCount) return null;

  let topFault: FaultType | null = null;
  let topCount = -1;

  faultCounts.forEach((count, fault) => {
    if (count > topCount) {
      topCount = count;
      topFault = fault;
    }
  });

  if (!topFault || topCount <= 0) return null;
  return { fault: topFault, count: topCount };
}

function escapeCsvField(val: string): string {
  if (val.includes(',') || val.includes('"') || val.includes('\n')) {
    return `"${val.replace(/"/g, '""')}"`;
  }
  return val;
}

/**
 * Generates CSV text with header "Week,Fault,Count\n" and one row per record,
 * sorted week asc then fault asc.
 */
export function toCsv(data: IncidentCount[]): string {
  const header = 'Week,Fault,Count\n';
  if (data.length === 0) return header;

  const sorted = [...data].sort((a, b) => {
    const weekCmp = a.week_start.localeCompare(b.week_start);
    if (weekCmp !== 0) return weekCmp;
    return a.fault_type.localeCompare(b.fault_type);
  });

  const rows = sorted.map(
    (item) =>
      `${escapeCsvField(item.week_start)},${escapeCsvField(item.fault_type)},${item.count}`
  );

  return header + rows.join('\n') + '\n';
}
