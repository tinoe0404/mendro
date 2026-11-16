import { describe, it, expect } from 'vitest';
import { buildCheckRows } from '@/lib/checkRows';
import { CHECK_ORDER } from '@/lib/names';
import type { Decision, CheckResult } from '@/lib/types';

describe('checkRows', () => {
  it('returns exactly 6 rows in CHECK_ORDER for an approved decision', () => {
    const passResults: CheckResult[] = CHECK_ORDER.map((id) => ({
      check_name: id,
      status: 'PASS',
      reason_code: 'OK',
      detail: `Detail for ${id}`,
      evidence_used: ['telemetry.sample'],
    }));

    const decision: Decision = {
      verdict: 'APPROVE',
      results: passResults,
      policy_version: '1',
      decided_at: 1000,
    };

    const rows = buildCheckRows(decision, 'resolved');
    expect(rows).toHaveLength(6);
    expect(rows.map((r) => r.id)).toEqual(CHECK_ORDER);

    for (const row of rows) {
      expect(row.status).toBe('PASS');
      expect(row.statusWord).toBe('Passed');
      expect(row.isPending).toBe(false);
      expect(row.answer).toBeTruthy();
      expect(row.evidenceKeys).toEqual(['telemetry.sample']);
    }
  });

  it('preserves CHECK_ORDER even if decision results are in a different order', () => {
    // Reverse results order
    const reversedResults: CheckResult[] = [...CHECK_ORDER].reverse().map((id) => ({
      check_name: id,
      status: 'PASS',
      reason_code: 'OK',
      detail: `Detail for ${id}`,
      evidence_used: [],
    }));

    const decision: Decision = {
      verdict: 'APPROVE',
      results: reversedResults,
      policy_version: '1',
      decided_at: 1000,
    };

    const rows = buildCheckRows(decision, 'resolved');
    expect(rows.map((r) => r.id)).toEqual(CHECK_ORDER);
  });

  it('handles stop-at-first-fail: earlier passed, failing check has reason code, rest NOT_RUN', () => {
    const results: CheckResult[] = [
      { check_name: 'well_formed', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
      { check_name: 'problem_is_real', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
      {
        check_name: 'action_fits_fault',
        status: 'FAIL',
        reason_code: 'ACTION_NOT_ALLOWED_FOR_FAULT',
        detail: 'Action does not fit fault',
        evidence_used: ['policy.actions'],
      },
      {
        check_name: 'target_allowed',
        status: 'NOT_RUN',
        reason_code: 'OK',
        detail: 'Not run because an earlier check failed.',
        evidence_used: [],
      },
      {
        check_name: 'risk_is_low',
        status: 'NOT_RUN',
        reason_code: 'OK',
        detail: 'Not run because an earlier check failed.',
        evidence_used: [],
      },
      {
        check_name: 'can_be_undone',
        status: 'NOT_RUN',
        reason_code: 'OK',
        detail: 'Not run because an earlier check failed.',
        evidence_used: [],
      },
    ];

    const decision: Decision = {
      verdict: 'BLOCK',
      results,
      policy_version: '1',
      decided_at: 1000,
    };

    const rows = buildCheckRows(decision, 'blocked');
    expect(rows).toHaveLength(6);
    expect(rows[0].status).toBe('PASS');
    expect(rows[1].status).toBe('PASS');
    expect(rows[2].status).toBe('FAIL');
    expect(rows[2].statusWord).toBe('Failed');
    expect(rows[2].reasonCode).toBe('ACTION_NOT_ALLOWED_FOR_FAULT');
    expect(rows[3].status).toBe('NOT_RUN');
    expect(rows[3].statusWord).toBe('Not run');
    expect(rows[3].answer).toBe('Not run because an earlier check failed.');
    expect(rows[4].status).toBe('NOT_RUN');
    expect(rows[5].status).toBe('NOT_RUN');
  });

  it('marks missing checks during verifying status as pending (first is checking, rest waiting)', () => {
    // Only 2 checks have arrived yet
    const partialResults: CheckResult[] = [
      { check_name: 'well_formed', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
      { check_name: 'problem_is_real', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
    ];

    const decision: Decision = {
      verdict: 'APPROVE', // temporary or in-progress
      results: partialResults,
      policy_version: '1',
      decided_at: 1000,
    };

    const rows = buildCheckRows(decision, 'verifying');
    expect(rows).toHaveLength(6);
    expect(rows[0].status).toBe('PASS');
    expect(rows[1].status).toBe('PASS');
    expect(rows[2].status).toBe('pending');
    expect(rows[2].statusWord).toBe('Checking…');
    expect(rows[2].isPendingFirst).toBe(true);

    expect(rows[3].status).toBe('pending');
    expect(rows[3].statusWord).toBe('Waiting');
    expect(rows[3].isPendingFirst).toBe(false);

    expect(rows[4].status).toBe('pending');
    expect(rows[4].statusWord).toBe('Waiting');
    expect(rows[5].status).toBe('pending');
    expect(rows[5].statusWord).toBe('Waiting');
  });

  it('marks all checks as pending when decision is null and status is verifying', () => {
    const rows = buildCheckRows(null, 'verifying');
    expect(rows).toHaveLength(6);
    expect(rows[0].status).toBe('pending');
    expect(rows[0].statusWord).toBe('Checking…');
    expect(rows[0].isPendingFirst).toBe(true);

    for (let i = 1; i < 6; i++) {
      expect(rows[i].status).toBe('pending');
      expect(rows[i].statusWord).toBe('Waiting');
      expect(rows[i].isPendingFirst).toBe(false);
    }
  });

  it('marks missing checks as NOT_RUN when status is not verifying', () => {
    const partialResults: CheckResult[] = [
      { check_name: 'well_formed', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
    ];
    const decision: Decision = {
      verdict: 'BLOCK',
      results: partialResults,
      policy_version: '1',
      decided_at: 1000,
    };

    const rows = buildCheckRows(decision, 'blocked');
    expect(rows[0].status).toBe('PASS');
    for (let i = 1; i < 6; i++) {
      expect(rows[i].status).toBe('NOT_RUN');
      expect(rows[i].statusWord).toBe('Not run');
      expect(rows[i].answer).toBe('Not run because an earlier check failed.');
    }
  });
});
