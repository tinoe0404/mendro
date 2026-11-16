import { describe, it, expect } from 'vitest';
import {
  CHECK_STATUS_WORDS,
  CHECK_PASS_SENTENCES,
  getCheckAnswer,
  getVerdictSentence,
  EMPTY_VERDICT_TEXT,
  TRUST_NOTE,
  getFailCount,
} from '@/lib/verifierText';
import { CHECK_ORDER } from '@/lib/names';
import type { CheckResult, Decision } from '@/lib/types';
import { REASON_CODE_DESCRIPTIONS } from '@/lib/reasonCodes';

describe('verifierText', () => {
  it('provides exact status words for all CheckStatus values', () => {
    expect(CHECK_STATUS_WORDS.PASS).toBe('Passed');
    expect(CHECK_STATUS_WORDS.FAIL).toBe('Failed');
    expect(CHECK_STATUS_WORDS.UNKNOWN).toBe('Could not confirm');
    expect(CHECK_STATUS_WORDS.NOT_RUN).toBe('Not run');
  });

  it('provides exact pass sentences for each check id in CHECK_ORDER', () => {
    expect(CHECK_PASS_SENTENCES.well_formed).toBe('The plan is complete and valid.');
    expect(CHECK_PASS_SENTENCES.problem_is_real).toBe('The problem is really happening right now.');
    expect(CHECK_PASS_SENTENCES.action_fits_fault).toBe('This action is allowed for this kind of problem.');
    expect(CHECK_PASS_SENTENCES.target_allowed).toBe('The target is inside the area Mendro may change.');
    expect(CHECK_PASS_SENTENCES.risk_is_low).toBe('The risk is low enough to run automatically.');
    expect(CHECK_PASS_SENTENCES.can_be_undone).toBe('Mendro can put things back if the fix fails.');
  });

  it('formats answers according to check status and reason code', () => {
    // PASS
    expect(getCheckAnswer({ check_name: 'well_formed', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] })).toBe(
      'The plan is complete and valid.'
    );

    // FAIL with reason code owner sentence
    expect(
      getCheckAnswer({
        check_name: 'action_fits_fault',
        status: 'FAIL',
        reason_code: 'ACTION_NOT_ALLOWED_FOR_FAULT',
        detail: '',
        evidence_used: [],
      })
    ).toBe(REASON_CODE_DESCRIPTIONS.ACTION_NOT_ALLOWED_FOR_FAULT.owner);

    // UNKNOWN with reason code owner sentence
    expect(
      getCheckAnswer({
        check_name: 'risk_is_low',
        status: 'UNKNOWN',
        reason_code: 'RISK_UNKNOWN',
        detail: '',
        evidence_used: [],
      })
    ).toBe(REASON_CODE_DESCRIPTIONS.RISK_UNKNOWN.owner);

    // NOT_RUN
    expect(
      getCheckAnswer({
        check_name: 'can_be_undone',
        status: 'NOT_RUN',
        reason_code: 'OK',
        detail: '',
        evidence_used: [],
      })
    ).toBe('Not run because an earlier check failed.');
  });

  it('formats verdict sentences for APPROVE, BLOCK (singular and plural), and DEFER', () => {
    const approveDecision: Decision = {
      verdict: 'APPROVE',
      results: CHECK_ORDER.map((id) => ({
        check_name: id,
        status: 'PASS',
        reason_code: 'OK',
        detail: '',
        evidence_used: [],
      })),
      policy_version: '1',
      decided_at: 1000,
    };
    expect(getVerdictSentence(approveDecision)).toBe(
      "Mendro checked this plan against the computer's current state and found it safe to run."
    );

    // BLOCK with 1 failure
    const block1Decision: Decision = {
      verdict: 'BLOCK',
      results: [
        { check_name: 'well_formed', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
        { check_name: 'problem_is_real', status: 'FAIL', reason_code: 'PROBLEM_NOT_PRESENT', detail: '', evidence_used: [] },
      ],
      policy_version: '1',
      decided_at: 1000,
    };
    expect(getVerdictSentence(block1Decision)).toBe(
      'Stopped. 1 of 6 checks failed, so Mendro did not run this plan.'
    );

    // BLOCK with 3 failures
    const block3Decision: Decision = {
      verdict: 'BLOCK',
      results: [
        { check_name: 'well_formed', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
        { check_name: 'problem_is_real', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
        { check_name: 'action_fits_fault', status: 'FAIL', reason_code: 'ACTION_NOT_ALLOWED_FOR_FAULT', detail: '', evidence_used: [] },
        { check_name: 'target_allowed', status: 'FAIL', reason_code: 'TARGET_PROTECTED', detail: '', evidence_used: [] },
        { check_name: 'risk_is_low', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
        { check_name: 'can_be_undone', status: 'FAIL', reason_code: 'NO_RECOVERY', detail: '', evidence_used: [] },
      ],
      policy_version: '1',
      decided_at: 1000,
    };
    expect(getVerdictSentence(block3Decision)).toBe(
      'Stopped. 3 of 6 checks failed, so Mendro did not run this plan.'
    );

    // DEFER
    const deferDecision: Decision = {
      verdict: 'DEFER',
      results: [
        { check_name: 'well_formed', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
        { check_name: 'risk_is_low', status: 'UNKNOWN', reason_code: 'RISK_UNKNOWN', detail: '', evidence_used: [] },
      ],
      policy_version: '1',
      decided_at: 1000,
    };
    expect(getVerdictSentence(deferDecision)).toBe(
      'Held. Mendro could not confirm every check, so it ran nothing.'
    );
  });

  it('provides empty text and trust note', () => {
    expect(EMPTY_VERDICT_TEXT).toBe('No safety checks were needed because no fix was proposed.');
    expect(TRUST_NOTE).toBe(
      "These checks read the computer's current state themselves. They do not rely on what the planner saw."
    );
  });

  it('passes plain-language rules (zero snake_case, zero UPPER_CASE tokens, zero forbidden jargon)', () => {
    const forbiddenJargon = [/\bresolve\b/i, /\bsymlink\b/i, /\bevidence\b/i, /\bhash\b/i];
    const textsToCheck = [
      ...Object.values(CHECK_STATUS_WORDS),
      ...Object.values(CHECK_PASS_SENTENCES),
      EMPTY_VERDICT_TEXT,
      TRUST_NOTE,
      getVerdictSentence({ verdict: 'APPROVE', results: [], policy_version: '1', decided_at: 0 }),
      getVerdictSentence({
        verdict: 'BLOCK',
        results: [{ check_name: 'action_fits_fault', status: 'FAIL', reason_code: 'ACTION_NOT_ALLOWED_FOR_FAULT', detail: '', evidence_used: [] }],
        policy_version: '1',
        decided_at: 0,
      }),
      getVerdictSentence({ verdict: 'DEFER', results: [], policy_version: '1', decided_at: 0 }),
      getCheckAnswer({ check_name: 'can_be_undone', status: 'NOT_RUN', reason_code: 'OK', detail: '', evidence_used: [] }),
    ];

    for (const text of textsToCheck) {
      expect(text).not.toMatch(/[a-z]+_[a-z]+/); // snake_case
      expect(text).not.toMatch(/\b[A-Z]{2,}\b/); // UPPER_CASE acronyms
      for (const pattern of forbiddenJargon) {
        expect(text).not.toMatch(pattern);
      }
    }
  });
});
