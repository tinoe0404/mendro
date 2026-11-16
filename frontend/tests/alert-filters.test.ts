import { describe, it, expect } from 'vitest';
import {
  parseAlertFilters,
  serializeAlertFilters,
  DEFAULT_ALERT_FILTERS,
  VALID_ALERT_STATUS_FILTERS,
} from '@/lib/alertFilters';

describe('alertFilters', () => {
  it('parses empty or missing parameters to defaults', () => {
    expect(parseAlertFilters(null)).toEqual(DEFAULT_ALERT_FILTERS);
    expect(parseAlertFilters(undefined)).toEqual(DEFAULT_ALERT_FILTERS);
    expect(parseAlertFilters('')).toEqual(DEFAULT_ALERT_FILTERS);
    expect(parseAlertFilters(new URLSearchParams())).toEqual(DEFAULT_ALERT_FILTERS);
  });

  it('parses valid status and page correctly', () => {
    expect(parseAlertFilters('?status=waiting&page=2')).toEqual({
      status: 'waiting',
      page: 2,
    });
    expect(parseAlertFilters('?status=sent&page=1')).toEqual({
      status: 'sent',
      page: 1,
    });
    expect(parseAlertFilters('?status=failed&page=5')).toEqual({
      status: 'failed',
      page: 5,
    });
  });

  it('falls back to defaults on invalid status or page values', () => {
    expect(parseAlertFilters('?status=unknown&page=abc')).toEqual({
      status: 'all',
      page: 1,
    });
    expect(parseAlertFilters('?status=invalid&page=-3')).toEqual({
      status: 'all',
      page: 1,
    });
  });

  it('serializes filters omitting default values', () => {
    expect(serializeAlertFilters(DEFAULT_ALERT_FILTERS)).toBe('');
    expect(serializeAlertFilters({ status: 'waiting', page: 1 })).toBe('status=waiting');
    expect(serializeAlertFilters({ status: 'failed', page: 3 })).toBe('status=failed&page=3');
    expect(serializeAlertFilters({ status: 'all', page: 2 })).toBe('page=2');
  });

  it('round-trips filters reliably', () => {
    for (const status of VALID_ALERT_STATUS_FILTERS) {
      const initial = { status, page: 3 };
      const serialized = serializeAlertFilters(initial);
      const parsed = parseAlertFilters(serialized);
      expect(parsed).toEqual(initial);
    }
  });
});
