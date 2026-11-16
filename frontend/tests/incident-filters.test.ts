import { describe, it, expect } from 'vitest';
import {
  parseFilters,
  serializeFilters,
  DEFAULT_FILTERS,
  IncidentFilters,
} from '@/lib/incidentFilters';

describe('incidentFilters URL state helpers', () => {
  it('parses empty or missing search params to default filters', () => {
    expect(parseFilters('')).toEqual(DEFAULT_FILTERS);
    expect(parseFilters('?')).toEqual(DEFAULT_FILTERS);
    expect(parseFilters(new URLSearchParams())).toEqual(DEFAULT_FILTERS);
  });

  it('parses valid status, fault, q, and page parameters', () => {
    const params = new URLSearchParams({
      status: 'fixed',
      fault: 'disk_temp_files',
      q: 'tmp error',
      page: '3',
    });
    expect(parseFilters(params)).toEqual({
      status: 'fixed',
      fault: 'disk_temp_files',
      q: 'tmp error',
      page: 3,
    });
  });

  it('falls back to defaults for invalid parameter values', () => {
    const params = new URLSearchParams({
      status: 'invalid_status_xyz',
      fault: 'super_cpu_blowup',
      q: '   ',
      page: '-5',
    });
    expect(parseFilters(params)).toEqual({
      status: 'all',
      fault: 'all',
      q: '',
      page: 1,
    });

    const nanPage = new URLSearchParams({ page: 'not_a_number' });
    expect(parseFilters(nanPage).page).toBe(1);

    const zeroPage = new URLSearchParams({ page: '0' });
    expect(parseFilters(zeroPage).page).toBe(1);
  });

  it('serializes default filters to an empty query string', () => {
    expect(serializeFilters(DEFAULT_FILTERS)).toBe('');
  });

  it('serializes active filters omitting default values', () => {
    const filters: IncidentFilters = {
      status: 'held',
      fault: 'service_down',
      q: 'nginx',
      page: 2,
    };
    const serialized = serializeFilters(filters);
    expect(serialized).toContain('status=held');
    expect(serialized).toContain('fault=service_down');
    expect(serialized).toContain('q=nginx');
    expect(serialized).toContain('page=2');
  });

  it('round-trips filters through serialization and parsing', () => {
    const original: IncidentFilters = {
      status: 'undone',
      fault: 'memory_leak',
      q: 'daemon worker',
      page: 4,
    };
    const serialized = serializeFilters(original);
    const roundTripped = parseFilters(serialized);
    expect(roundTripped).toEqual(original);
  });
});
