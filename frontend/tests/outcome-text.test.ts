import { describe, it, expect } from 'vitest';
import { outcomeHeadline, outcomeSubtext } from '@/lib/outcomeText';
import type { Incident, FixPlan, Decision } from '@/lib/types';

function createMockIncident(overrides: Partial<Incident> = {}): Incident {
  return {
    id: 'INC-0001',
    fault_type: 'disk_temp_files',
    status: 'resolved',
    opened_at: 1700000000,
    closed_at: 1700000060,
    plans: [
      {
        operation: 'clear_temp',
        target: '/sandbox/app/tmp',
        parameters: {},
        fault_type: 'disk_temp_files',
        source: 'rule',
        attempt: 1,
      },
    ],
    decisions: [
      {
        verdict: 'APPROVE',
        results: [],
        policy_version: '1',
        decided_at: 1700000020,
      },
    ],
    execution: {
      started_at: 1700000030,
      finished_at: 1700000050,
      outcome: 'fixed',
      before: {} as any,
      after: {} as any,
      rolled_back: false,
    },
    explanation: 'Cleaned up temporary cache files.',
    notifications: [],
    audit: [],
    ...overrides,
  };
}

describe('Outcome text plain language rules and mapping', () => {
  it('returns "Fixed" for resolved incident with one plan', () => {
    const inc = createMockIncident({ status: 'resolved' });
    expect(outcomeHeadline(inc)).toBe('Fixed');
  });

  it('returns second attempt headline for resolved incident with two plans', () => {
    const plan2: FixPlan = {
      operation: 'rotate_logs',
      target: '/sandbox/app/logs',
      parameters: {},
      fault_type: 'disk_logs',
      source: 'rule',
      attempt: 2,
    };
    const dec1: Decision = {
      verdict: 'BLOCK',
      results: [],
      policy_version: '1',
      decided_at: 1700000010,
    };
    const dec2: Decision = {
      verdict: 'APPROVE',
      results: [],
      policy_version: '1',
      decided_at: 1700000020,
    };
    const inc = createMockIncident({
      status: 'resolved',
      plans: [createMockIncident().plans[0], plan2],
      decisions: [dec1, dec2],
    });
    expect(outcomeHeadline(inc)).toBe(
      'Fixed on the second attempt. Mendro stopped the first plan because it was not safe.'
    );
  });

  it('returns "Held. Nothing was run." for deferred incident', () => {
    const inc = createMockIncident({
      status: 'deferred',
      execution: null,
    });
    expect(outcomeHeadline(inc)).toBe('Held. Nothing was run.');
  });

  it('returns "Undone. The fix did not work, so Mendro put things back." for rolled back incident', () => {
    const inc = createMockIncident({
      status: 'rolled_back',
      execution: {
        started_at: 1700000030,
        finished_at: 1700000050,
        outcome: 'failed_rolled_back',
        before: {} as any,
        after: {} as any,
        rolled_back: true,
      },
    });
    expect(outcomeHeadline(inc)).toBe(
      'Undone. The fix did not work, so Mendro put things back.'
    );
  });

  it('returns "Cleared by itself. No fix was needed." for cleared incident', () => {
    const inc = createMockIncident({
      status: 'cleared',
      plans: [],
      decisions: [],
      execution: null,
    });
    expect(outcomeHeadline(inc)).toBe('Cleared by itself. No fix was needed.');
  });

  it('returns "Stopped. Mendro did not run this fix because it was not safe." for blocked incident', () => {
    const inc = createMockIncident({
      status: 'blocked',
      execution: null,
    });
    expect(outcomeHeadline(inc)).toBe(
      'Stopped. Mendro did not run this fix because it was not safe.'
    );
  });

  it('returns "Still in progress." and subtext for open/planning/verifying/executing', () => {
    const statuses: Array<Incident['status']> = [
      'open',
      'planning',
      'verifying',
      'executing',
    ];
    for (const status of statuses) {
      const inc = createMockIncident({ status, closed_at: null });
      expect(outcomeHeadline(inc)).toBe('Still in progress.');
      expect(outcomeSubtext(inc)).toBe('Mendro is still working on this.');
    }
  });

  it('enforces plain language rules across all headline outputs', () => {
    const allHeadlines = [
      outcomeHeadline(createMockIncident({ status: 'resolved' })),
      outcomeHeadline(
        createMockIncident({
          status: 'resolved',
          plans: [createMockIncident().plans[0], { ...createMockIncident().plans[0], attempt: 2 }],
        })
      ),
      outcomeHeadline(createMockIncident({ status: 'deferred' })),
      outcomeHeadline(createMockIncident({ status: 'rolled_back' })),
      outcomeHeadline(createMockIncident({ status: 'cleared' })),
      outcomeHeadline(createMockIncident({ status: 'blocked' })),
      outcomeHeadline(createMockIncident({ status: 'open' })),
    ];

    for (const headline of allHeadlines) {
      // No snake_case
      expect(headline).not.toMatch(/[a-z]+_[a-z]+/);
      // No uppercase technical tokens like APPROVE, BLOCK, DEFER
      expect(headline).not.toMatch(/\b[A-Z]{2,}\b/);
      // No raw technical words
      expect(headline.toLowerCase()).not.toContain('null');
      expect(headline.toLowerCase()).not.toContain('undefined');
    }
  });
});
