import { describe, it, expect } from 'vitest';
import {
  validateThresholds,
  validateRecipient,
  maskRecipient,
  type ThresholdsDraft,
} from '@/lib/settingsValidation';

describe('settingsValidation', () => {
  describe('validateThresholds', () => {
    it('accepts valid whole number thresholds between 50 and 99 and valid growth', () => {
      const valid: ThresholdsDraft = {
        disk_pct: '90',
        ram_pct: '85',
        cpu_pct: '70',
        disk_growth_pct_per_min: '2.5',
      };
      const errors = validateThresholds(valid);
      expect(errors.disk_pct).toBeNull();
      expect(errors.ram_pct).toBeNull();
      expect(errors.cpu_pct).toBeNull();
      expect(errors.disk_growth_pct_per_min).toBeNull();
    });

    it('accepts numeric boundaries for percent fields (50 and 99)', () => {
      const lowerBoundary: ThresholdsDraft = {
        disk_pct: '50',
        ram_pct: '50',
        cpu_pct: '50',
        disk_growth_pct_per_min: '0.5',
      };
      const upperBoundary: ThresholdsDraft = {
        disk_pct: '99',
        ram_pct: '99',
        cpu_pct: '99',
        disk_growth_pct_per_min: '20',
      };

      const errorsLower = validateThresholds(lowerBoundary);
      expect(errorsLower.disk_pct).toBeNull();
      expect(errorsLower.ram_pct).toBeNull();
      expect(errorsLower.cpu_pct).toBeNull();
      expect(errorsLower.disk_growth_pct_per_min).toBeNull();

      const errorsUpper = validateThresholds(upperBoundary);
      expect(errorsUpper.disk_pct).toBeNull();
      expect(errorsUpper.ram_pct).toBeNull();
      expect(errorsUpper.cpu_pct).toBeNull();
      expect(errorsUpper.disk_growth_pct_per_min).toBeNull();
    });

    it('rejects percent fields below 50, above 99, or with decimals', () => {
      const invalid: ThresholdsDraft = {
        disk_pct: '49',
        ram_pct: '100',
        cpu_pct: '75.5',
        disk_growth_pct_per_min: '2',
      };
      const errors = validateThresholds(invalid);
      expect(errors.disk_pct).toBe('Choose a whole number between 50 and 99.');
      expect(errors.ram_pct).toBe('Choose a whole number between 50 and 99.');
      expect(errors.cpu_pct).toBe('Choose a whole number between 50 and 99.');
    });

    it('rejects non-numeric and empty inputs for percent fields', () => {
      const invalid: ThresholdsDraft = {
        disk_pct: '',
        ram_pct: 'abc',
        cpu_pct: '   ',
        disk_growth_pct_per_min: '2',
      };
      const errors = validateThresholds(invalid);
      expect(errors.disk_pct).toBe('Choose a whole number between 50 and 99.');
      expect(errors.ram_pct).toBe('Choose a whole number between 50 and 99.');
      expect(errors.cpu_pct).toBe('Choose a whole number between 50 and 99.');
    });

    it('validates growth limit between 0.5 and 20 with at most one decimal', () => {
      // Valid growth values
      expect(validateThresholds({ disk_pct: 90, ram_pct: 90, cpu_pct: 90, disk_growth_pct_per_min: '0.5' }).disk_growth_pct_per_min).toBeNull();
      expect(validateThresholds({ disk_pct: 90, ram_pct: 90, cpu_pct: 90, disk_growth_pct_per_min: '20' }).disk_growth_pct_per_min).toBeNull();
      expect(validateThresholds({ disk_pct: 90, ram_pct: 90, cpu_pct: 90, disk_growth_pct_per_min: '20.0' }).disk_growth_pct_per_min).toBeNull();
      expect(validateThresholds({ disk_pct: 90, ram_pct: 90, cpu_pct: 90, disk_growth_pct_per_min: 5 }).disk_growth_pct_per_min).toBeNull();

      // Invalid growth values
      const errorMsg = 'Choose a number between 0.5 and 20 with at most one decimal.';
      expect(validateThresholds({ disk_pct: 90, ram_pct: 90, cpu_pct: 90, disk_growth_pct_per_min: '0.4' }).disk_growth_pct_per_min).toBe(errorMsg);
      expect(validateThresholds({ disk_pct: 90, ram_pct: 90, cpu_pct: 90, disk_growth_pct_per_min: '20.1' }).disk_growth_pct_per_min).toBe(errorMsg);
      expect(validateThresholds({ disk_pct: 90, ram_pct: 90, cpu_pct: 90, disk_growth_pct_per_min: '1.25' }).disk_growth_pct_per_min).toBe(errorMsg);
      expect(validateThresholds({ disk_pct: 90, ram_pct: 90, cpu_pct: 90, disk_growth_pct_per_min: 'invalid' }).disk_growth_pct_per_min).toBe(errorMsg);
      expect(validateThresholds({ disk_pct: 90, ram_pct: 90, cpu_pct: 90, disk_growth_pct_per_min: '' }).disk_growth_pct_per_min).toBe(errorMsg);
    });
  });

  describe('validateRecipient', () => {
    it('validates email addresses', () => {
      expect(validateRecipient('owner@example.com', 'email')).toBeNull();
      expect(validateRecipient('user.name+tag@sub.domain.co', 'email')).toBeNull();

      expect(validateRecipient('', 'email')).toBe('Enter a valid email address.');
      expect(validateRecipient('plainaddress', 'email')).toBe('Enter a valid email address.');
      expect(validateRecipient('@missinguser.com', 'email')).toBe('Enter a valid email address.');
      expect(validateRecipient('user@.com', 'email')).toBe('Enter a valid email address.');
    });

    it('validates WhatsApp phone numbers (plus followed by 8 to 15 digits)', () => {
      expect(validateRecipient('+15551234567', 'whatsapp')).toBeNull(); // 11 digits
      expect(validateRecipient('+12345678', 'whatsapp')).toBeNull(); // 8 digits (boundary)
      expect(validateRecipient('+123456789012345', 'whatsapp')).toBeNull(); // 15 digits (boundary)

      const errorMsg = 'Enter a plus sign followed by 8 to 15 digits.';
      expect(validateRecipient('15551234567', 'whatsapp')).toBe(errorMsg); // missing plus
      expect(validateRecipient('+1234567', 'whatsapp')).toBe(errorMsg); // 7 digits (too short)
      expect(validateRecipient('+1234567890123456', 'whatsapp')).toBe(errorMsg); // 16 digits (too long)
      expect(validateRecipient('+1555abc1234', 'whatsapp')).toBe(errorMsg); // letters
      expect(validateRecipient('', 'whatsapp')).toBe(errorMsg);
    });
  });

  describe('maskRecipient', () => {
    it('masks email addresses preserving first letter, domain, and hiding the middle', () => {
      expect(maskRecipient('owner@example.com', 'email')).toBe('o***r@example.com');
      expect(maskRecipient('support@test.org', 'email')).toBe('s***t@test.org');
      expect(maskRecipient('me@me.com', 'email')).toBe('m*@me.com');
    });

    it('masks WhatsApp numbers preserving country/prefix and ending digits', () => {
      const masked = maskRecipient('+15551234567', 'whatsapp');
      expect(masked).toContain('+1555');
      expect(masked).toContain('567');
      expect(masked).toContain('****');
    });
  });
});
