import type { Role } from './types';

export function roleLabel(role: Role): string {
  if (role === 'admin') {
    return 'Admin';
  }
  return 'Owner';
}

export const ACCESS_DENIED_TITLE = 'You do not have access to this page.';
export const ACCESS_DENIED_BUTTON = 'Go to your machines';

export const NOT_FOUND_CUSTOMER_TITLE = 'We could not find that customer.';
export const NOT_FOUND_CUSTOMER_BUTTON = 'Go to customers';

export const ADMIN_PRIVACY_LINE =
  'This view shows counts and status only. Readings, safety checks and incident details stay on each machine.';

export const CUSTOMERS_HEADER_SENTENCE =
  'Everyone Mendro looks after, and how their machines are doing.';

export const COUNTS_HEADER_SENTENCE =
  'How many incidents Mendro handled for each customer.';

export const NO_CUSTOMERS_YET = 'No customers yet.';
export const FILTER_ALL_CUSTOMERS = 'All customers';
export const CSV_FILE_NAME = 'mendro-incident-counts-by-customer.csv';
