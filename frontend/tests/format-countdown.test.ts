import { describe, it, expect } from 'vitest';
import { formatCountdown } from '@/lib/format';

describe('formatCountdown', () => {
  it('returns "any moment now" when due or past due', () => {
    expect(formatCountdown(100, 100)).toBe('any moment now');
    expect(formatCountdown(99, 100)).toBe('any moment now');
    expect(formatCountdown(0, 100)).toBe('any moment now');
    expect(formatCountdown(null, 100)).toBe('any moment now');
    expect(formatCountdown(undefined, 100)).toBe('any moment now');
  });

  it('formats seconds correctly', () => {
    expect(formatCountdown(101, 100)).toBe('in 1 second');
    expect(formatCountdown(120, 100)).toBe('in 20 seconds');
    expect(formatCountdown(159, 100)).toBe('in 59 seconds');
  });

  it('formats minutes correctly', () => {
    expect(formatCountdown(160, 100)).toBe('in 1 minute');
    expect(formatCountdown(220, 100)).toBe('in 2 minutes');
    expect(formatCountdown(280, 100)).toBe('in 3 minutes');
    expect(formatCountdown(3599, 0)).toBe('in 60 minutes');
  });

  it('formats hours correctly', () => {
    expect(formatCountdown(3600, 0)).toBe('in 1 hour');
    expect(formatCountdown(7200, 0)).toBe('in 2 hours');
  });
});
