import type { FaultType } from './types';
import { FAULT_TYPES } from './types';

export type StatusFilter =
  | 'all'
  | 'fixed'
  | 'held'
  | 'undone'
  | 'cleared'
  | 'in_progress';

export type FaultFilter = 'all' | FaultType;

export interface IncidentFilters {
  status: StatusFilter;
  fault: FaultFilter;
  q: string;
  page: number;
}

export const VALID_STATUS_FILTERS: readonly StatusFilter[] = [
  'all',
  'fixed',
  'held',
  'undone',
  'cleared',
  'in_progress',
];

export const VALID_FAULT_FILTERS: readonly FaultFilter[] = [
  'all',
  ...FAULT_TYPES,
];

export const DEFAULT_FILTERS: IncidentFilters = {
  status: 'all',
  fault: 'all',
  q: '',
  page: 1,
};

/**
 * Parses URL search parameters into structured IncidentFilters with fallback to defaults.
 */
export function parseFilters(
  searchParams:
    | URLSearchParams
    | string
    | Record<string, string | string[] | undefined>
    | null
    | undefined
): IncidentFilters {
  if (!searchParams) {
    return { ...DEFAULT_FILTERS };
  }

  let params: URLSearchParams;
  if (typeof searchParams === 'string') {
    const clean = searchParams.startsWith('?') ? searchParams.slice(1) : searchParams;
    params = new URLSearchParams(clean);
  } else if (searchParams instanceof URLSearchParams) {
    params = searchParams;
  } else {
    params = new URLSearchParams();
    for (const [key, value] of Object.entries(searchParams)) {
      if (typeof value === 'string') {
        params.set(key, value);
      } else if (Array.isArray(value) && value.length > 0) {
        params.set(key, value[0]);
      }
    }
  }

  // 1. Status
  const rawStatus = params.get('status') as StatusFilter;
  const status: StatusFilter = VALID_STATUS_FILTERS.includes(rawStatus)
    ? rawStatus
    : DEFAULT_FILTERS.status;

  // 2. Fault
  const rawFault = params.get('fault') as FaultFilter;
  const fault: FaultFilter = VALID_FAULT_FILTERS.includes(rawFault)
    ? rawFault
    : DEFAULT_FILTERS.fault;

  // 3. Search query
  const rawQ = params.get('q');
  const q = rawQ ? rawQ.trim() : DEFAULT_FILTERS.q;

  // 4. Page number
  const rawPage = params.get('page');
  let page = DEFAULT_FILTERS.page;
  if (rawPage) {
    const parsed = parseInt(rawPage, 10);
    if (!Number.isNaN(parsed) && parsed >= 1) {
      page = parsed;
    }
  }

  return { status, fault, q, page };
}

/**
 * Serializes IncidentFilters into a URL query string, omitting default values.
 */
export function serializeFilters(filters: IncidentFilters): string {
  const params = new URLSearchParams();

  if (filters.status && filters.status !== DEFAULT_FILTERS.status) {
    params.set('status', filters.status);
  }

  if (filters.fault && filters.fault !== DEFAULT_FILTERS.fault) {
    params.set('fault', filters.fault);
  }

  if (filters.q && filters.q.trim() !== '') {
    params.set('q', filters.q.trim());
  }

  if (filters.page && filters.page > 1) {
    params.set('page', String(filters.page));
  }

  return params.toString();
}
