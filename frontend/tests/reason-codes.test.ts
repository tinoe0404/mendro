import { describe, it, expect } from 'vitest';
import { REASON_CODES, type ReasonCode } from '@/lib/types';
import { REASON_CODE_DESCRIPTIONS, getReasonCodeDescription } from '@/lib/reasonCodes';

describe('reasonCodes library', () => {
  it('covers all 17 reason codes', () => {
    expect(REASON_CODES.length).toBe(17);
    for (const code of REASON_CODES) {
      expect(REASON_CODE_DESCRIPTIONS[code]).toBeDefined();
    }
  });

  it('provides non-empty owner and technical sentences for each code', () => {
    for (const code of REASON_CODES) {
      const desc = getReasonCodeDescription(code);
      expect(desc.owner.trim().length).toBeGreaterThan(0);
      expect(desc.technical.trim().length).toBeGreaterThan(0);
    }
  });

  it('ensures owner sentences contain no snake_case, UPPER_CASE tokens, or jargon', () => {
    // Forbidden jargon words for owner sentences
    const FORBIDDEN_WORDS = [
      /\bresolve\b/i,
      /\bresolving\b/i,
      /\bsymlink\b/i,
      /\bevidence\b/i,
    ];

    // snake_case pattern: lower_lower
    const SNAKE_CASE_REGEX = /\b[a-z]+_[a-z]+\b/;

    // UPPER_CASE pattern: words of 2+ capital letters (e.g. OK is allowed only if standalone OK or avoid)
    // Wait: "OK" might appear if someone writes "Everything is OK", but prompt says: "no UPPER_CASE tokens"
    const UPPER_CASE_REGEX = /\b[A-Z]{2,}\b/;

    for (const code of REASON_CODES) {
      const desc = getReasonCodeDescription(code);
      const owner = desc.owner;

      // Check snake_case
      expect(SNAKE_CASE_REGEX.test(owner), `ReasonCode ${code} owner sentence contains snake_case: "${owner}"`).toBe(false);

      // Check UPPER_CASE tokens
      expect(UPPER_CASE_REGEX.test(owner), `ReasonCode ${code} owner sentence contains UPPER_CASE token: "${owner}"`).toBe(false);

      // Check forbidden jargon words
      for (const forbidden of FORBIDDEN_WORDS) {
        expect(forbidden.test(owner), `ReasonCode ${code} owner sentence contains forbidden jargon ${forbidden}: "${owner}"`).toBe(false);
      }

      // Check sentence case: first letter capitalized
      expect(owner[0]).toBe(owner[0].toUpperCase());
    }
  });
});

