import { describe, it, expect } from 'vitest';
import {
  HEALTHY_HEADLINE,
  HEALTHY_SUBTITLE,
  INCIDENT_HEADLINE,
  INCIDENT_STAGE_TEXT,
  ATTENTION_HEADLINE,
  ATTENTION_CAUSE_TEXT,
  ATTENTION_CTA,
} from '@/lib/bannerText';

describe('bannerText library', () => {
  const allSentences: string[] = [
    HEALTHY_HEADLINE,
    HEALTHY_SUBTITLE,
    INCIDENT_HEADLINE,
    ...Object.values(INCIDENT_STAGE_TEXT).filter((s): s is string => typeof s === 'string'),
    ATTENTION_HEADLINE,
    ...Object.values(ATTENTION_CAUSE_TEXT),
    ATTENTION_CTA,
  ];

  it('provides all required wording constants', () => {
    expect(HEALTHY_HEADLINE).toBe('Everything is running normally');
    expect(HEALTHY_SUBTITLE).toBe('Mendro is watching this computer.');
    expect(INCIDENT_HEADLINE).toBe('Mendro is fixing a problem');
    expect(INCIDENT_STAGE_TEXT.planning).toBe('Working out the safest fix');
    expect(INCIDENT_STAGE_TEXT.verifying).toBe('Checking the fix is safe');
    expect(INCIDENT_STAGE_TEXT.executing).toBe('Applying the fix');
    expect(ATTENTION_HEADLINE).toBe('Needs your attention');
    expect(ATTENTION_CAUSE_TEXT.deferred).toBe(
      'Mendro did not run a fix because it could not confirm it was safe.'
    );
    expect(ATTENTION_CAUSE_TEXT.rolled_back).toBe(
      'A fix did not work and Mendro undid it.'
    );
    expect(ATTENTION_CTA).toBe('Please contact your technician.');
  });

  it('obeys plain-language rules: no snake_case, no UPPER_CASE tokens, no jargon', () => {
    const SNAKE_CASE_REGEX = /\b[a-z]+_[a-z]+\b/;
    const UPPER_CASE_REGEX = /\b[A-Z]{2,}\b/;
    const FORBIDDEN_WORDS = [
      /\bresolve\b/i,
      /\bresolving\b/i,
      /\bsymlink\b/i,
      /\bevidence\b/i,
      /\brollback\b/i, // plain is "undid it" or "rolled back"
      /\bdefer\b/i,    // plain is "did not run a fix"
      /\bverdict\b/i,
      /\btelemetry\b/i,
      /\banomaly\b/i,
    ];

    for (const text of allSentences) {
      expect(
        SNAKE_CASE_REGEX.test(text),
        `Sentence contains snake_case: "${text}"`
      ).toBe(false);

      expect(
        UPPER_CASE_REGEX.test(text),
        `Sentence contains UPPER_CASE token: "${text}"`
      ).toBe(false);

      for (const forbidden of FORBIDDEN_WORDS) {
        expect(
          forbidden.test(text),
          `Sentence contains forbidden jargon ${forbidden}: "${text}"`
        ).toBe(false);
      }

      // Sentence case: starts with capital letter
      expect(text[0]).toBe(text[0].toUpperCase());
    }
  });
});
