import { describe, it, expect } from 'vitest';
import * as adminText from '@/lib/adminText';

describe('Admin plain language wording (src/lib/adminText.ts)', () => {
  it('defines role labels as Owner and Admin', () => {
    expect(adminText.roleLabel('owner')).toBe('Owner');
    expect(adminText.roleLabel('admin')).toBe('Admin');
  });

  it('defines calm access-denied and not-found strings', () => {
    expect(adminText.ACCESS_DENIED_TITLE).toBe('You do not have access to this page.');
    expect(adminText.ACCESS_DENIED_BUTTON).toBe('Go to your machines');
    expect(adminText.NOT_FOUND_CUSTOMER_TITLE).toBe('We could not find that customer.');
    expect(adminText.NOT_FOUND_CUSTOMER_BUTTON).toBe('Go to customers');
  });

  it('defines privacy line matching the required text', () => {
    expect(adminText.ADMIN_PRIVACY_LINE).toBe(
      'This view shows counts and status only. Readings, safety checks and incident details stay on each machine.'
    );
  });

  it('defines header sentences matching the required text', () => {
    expect(adminText.CUSTOMERS_HEADER_SENTENCE).toBe(
      'Everyone Mendro looks after, and how their machines are doing.'
    );
    expect(adminText.COUNTS_HEADER_SENTENCE).toBe(
      'How many incidents Mendro handled for each customer.'
    );
    expect(adminText.NO_CUSTOMERS_YET).toBe('No customers yet.');
  });

  it('verifies all exported text passes plain language rules', () => {
    const textValues = Object.entries(adminText)
      .filter(([_, val]) => typeof val === 'string')
      .map(([_, val]) => val as string);

    for (const text of textValues) {
      // No snake_case identifiers
      expect(text).not.toMatch(/\b[a-z]+_[a-z]+\b/);
      // No UPPER_CASE screaming tokens
      expect(text).not.toMatch(/\b[A-Z]{3,}\b/);
      // No technical jargon
      expect(text.toLowerCase()).not.toContain('telemetry');
      expect(text.toLowerCase()).not.toContain('socket');
      expect(text.toLowerCase()).not.toContain('daemon');
      expect(text.toLowerCase()).not.toContain('billing');
    }
  });
});
