export type AlertStatusFilter = 'all' | 'waiting' | 'sent' | 'failed';

export interface AlertFilters {
  status: AlertStatusFilter;
  page: number;
}

export const VALID_ALERT_STATUS_FILTERS: readonly AlertStatusFilter[] = [
  'all',
  'waiting',
  'sent',
  'failed',
];

export const DEFAULT_ALERT_FILTERS: AlertFilters = {
  status: 'all',
  page: 1,
};

export function parseAlertFilters(
  searchParams:
    | URLSearchParams
    | string
    | Record<string, string | string[] | undefined>
    | null
    | undefined
): AlertFilters {
  if (!searchParams) {
    return { ...DEFAULT_ALERT_FILTERS };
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
  const rawStatus = params.get('status') as AlertStatusFilter;
  const status: AlertStatusFilter = VALID_ALERT_STATUS_FILTERS.includes(rawStatus)
    ? rawStatus
    : DEFAULT_ALERT_FILTERS.status;

  // 2. Page
  const rawPage = params.get('page');
  let page = DEFAULT_ALERT_FILTERS.page;
  if (rawPage) {
    const parsed = parseInt(rawPage, 10);
    if (!Number.isNaN(parsed) && parsed >= 1) {
      page = parsed;
    }
  }

  return { status, page };
}

export function serializeAlertFilters(filters: AlertFilters): string {
  const params = new URLSearchParams();

  if (filters.status && filters.status !== DEFAULT_ALERT_FILTERS.status) {
    params.set('status', filters.status);
  }

  if (filters.page && filters.page > 1) {
    params.set('page', String(filters.page));
  }

  return params.toString();
}
