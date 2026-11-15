import { describe, it, expect } from 'vitest';
import {
  formatRelative,
  formatExact,
  formatPercent,
  formatDuration,
  formatScore,
} from '@/lib/format';

describe('format library', () => {
  const BASE_TIME = 1700000000; // Reference timestamp in seconds

  describe('formatRelative', () => {
    it('handles "just now" for differences under 30 seconds', () => {
      expect(formatRelative(BASE_TIME, BASE_TIME)).toBe('just now');
      expect(formatRelative(BASE_TIME - 15, BASE_TIME)).toBe('just now');
    });

    it('formats minutes ago', () => {
      expect(formatRelative(BASE_TIME - 60, BASE_TIME)).toBe('1 minute ago');
      expect(formatRelative(BASE_TIME - 240, BASE_TIME)).toBe('4 minutes ago');
    });

    it('formats hours ago', () => {
      expect(formatRelative(BASE_TIME - 3600, BASE_TIME)).toBe('1 hour ago');
      expect(formatRelative(BASE_TIME - 7200, BASE_TIME)).toBe('2 hours ago');
    });

    it('formats yesterday', () => {
      expect(formatRelative(BASE_TIME - 86400, BASE_TIME)).toBe('yesterday');
    });

    it('formats days ago for older times', () => {
      expect(formatRelative(BASE_TIME - 86400 * 3, BASE_TIME)).toBe('3 days ago');
    });

    it('handles future timestamps gracefully without negative values', () => {
      expect(formatRelative(BASE_TIME + 60, BASE_TIME)).toBe('in the future');
    });

    it('handles zero timestamp gracefully', () => {
      expect(formatRelative(0, BASE_TIME)).toMatch(/days ago|never/);
    });

    it('handles very old timestamp gracefully', () => {
      const veryOld = 946684800; // Year 2000
      expect(formatRelative(veryOld, BASE_TIME)).toMatch(/days ago/);
    });

    it('handles midnight boundaries cleanly', () => {
      // Midnight boundary: exactly 1 second before midnight
      const midnight = 1700006400; // Some boundary
      expect(formatRelative(midnight - 1, midnight)).toBe('just now');
    });
  });

  describe('formatExact', () => {
    it('formats 24-hour format with date', () => {
      const str = formatExact(BASE_TIME, 'UTC');
      // 1700000000 is 2023-11-14 22:13:20 UTC
      expect(str).toContain('2023-11-14');
      expect(str).toContain('22:13');
    });

    it('handles zero timestamp', () => {
      const str = formatExact(0, 'UTC');
      expect(str).toContain('1970-01-01');
    });
  });

  describe('formatPercent', () => {
    it('formats integer and decimal percentages rounded', () => {
      expect(formatPercent(96)).toBe('96%');
      expect(formatPercent(96.4)).toBe('96%');
      expect(formatPercent(96.8)).toBe('97%');
      expect(formatPercent(0)).toBe('0%');
      expect(formatPercent(100)).toBe('100%');
    });
  });

  describe('formatDuration', () => {
    it('formats seconds, minutes and hours', () => {
      expect(formatDuration(0)).toBe('0s');
      expect(formatDuration(45)).toBe('45s');
      expect(formatDuration(60)).toBe('1m 0s');
      expect(formatDuration(252)).toBe('4m 12s');
      expect(formatDuration(3665)).toBe('1h 1m 5s');
    });

    it('handles negative durations by clamping to 0s', () => {
      expect(formatDuration(-10)).toBe('0s');
    });
  });

  describe('formatScore', () => {
    it('formats numbers with exactly two decimals', () => {
      expect(formatScore(0)).toBe('0.00');
      expect(formatScore(0.5)).toBe('0.50');
      expect(formatScore(0.852)).toBe('0.85');
      expect(formatScore(0.858)).toBe('0.86');
      expect(formatScore(1)).toBe('1.00');
    });
  });
});

