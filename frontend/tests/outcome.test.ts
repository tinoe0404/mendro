import { describe, it, expect } from 'vitest';
import { outcomeFor, actionLabel } from '@/lib/outcome';
import type { Incident, FixPlan } from '@/lib/types';

function createMockIncident(overrides: Partial<Incident> = {}): Incident {
  return {
    id: 'INC-0001',
    fault_type: 'disk_temp_files',
    status: 'resolved',
    opened_at: 1000,
    closed_at: 1100,
    plans: [],
    decisions: [],
    execution: null,
    explanation: 'Test incident',
    notifications: [],
    audit: [],
    ...overrides,
  };
}

describe('outcomeFor mapping', () => {
  it('maps resolved with one plan: kind fixed, label Fixed, pill approve, no note', () => {
    const inc = createMockIncident({
      status: 'resolved',
      plans: [
        {
          operation: 'clear_temp',
          target: '/tmp',
          parameters: {},
          fault_type: 'disk_temp_files',
          source: 'rule',
          attempt: 1,
        },
      ],
    });
    const result = outcomeFor(inc);
    expect(result).toEqual({
      kind: 'fixed',
      label: 'Fixed',
      pill: 'approve',
      note: undefined,
    });
  });

  it('maps resolved with two plans (blocked first): kind fixed, label Fixed, pill approve, note Second attempt', () => {
    const plans: FixPlan[] = [
      {
        operation: 'clear_temp',
        target: '/tmp',
        parameters: {},
        fault_type: 'disk_temp_files',
        source: 'rule',
        attempt: 1,
      },
      {
        operation: 'rotate_logs',
        target: '/logs',
        parameters: {},
        fault_type: 'disk_logs',
        source: 'rule',
        attempt: 2,
      },
    ];
    const inc = createMockIncident({
      status: 'resolved',
      plans,
      decisions: [
        { verdict: 'BLOCK', results: [], policy_version: '1', decided_at: 1020 },
        { verdict: 'APPROVE', results: [], policy_version: '1', decided_at: 1040 },
      ],
    });
    const result = outcomeFor(inc);
    expect(result).toEqual({
      kind: 'fixed',
      label: 'Fixed',
      pill: 'approve',
      note: 'Second attempt',
    });
  });

  it('maps deferred: kind held, label Held, pill defer', () => {
    const inc = createMockIncident({ status: 'deferred' });
    expect(outcomeFor(inc)).toEqual({
      kind: 'held',
      label: 'Held',
      pill: 'defer',
      note: undefined,
    });
  });

  it('maps rolled_back: kind undone, label Undone, pill rolled-back', () => {
    const inc = createMockIncident({ status: 'rolled_back' });
    expect(outcomeFor(inc)).toEqual({
      kind: 'undone',
      label: 'Undone',
      pill: 'rolled-back',
      note: undefined,
    });
  });

  it('maps cleared: kind cleared, label Cleared, pill not-run', () => {
    const inc = createMockIncident({ status: 'cleared' });
    expect(outcomeFor(inc)).toEqual({
      kind: 'cleared',
      label: 'Cleared',
      pill: 'not-run',
      note: undefined,
    });
  });

  it('maps in_progress statuses (open, planning, verifying, executing): kind in_progress, label In progress, pill in-progress', () => {
    const statuses = ['open', 'planning', 'verifying', 'executing'] as const;
    for (const status of statuses) {
      const inc = createMockIncident({ status });
      expect(outcomeFor(inc)).toEqual({
        kind: 'in_progress',
        label: 'In progress',
        pill: 'in-progress',
        note: undefined,
      });
    }
  });

  it('maps blocked (final, no retry): kind blocked, label Stopped, pill block', () => {
    const inc = createMockIncident({ status: 'blocked' });
    expect(outcomeFor(inc)).toEqual({
      kind: 'blocked',
      label: 'Stopped',
      pill: 'block',
      note: undefined,
    });
  });
});

describe('actionLabel function', () => {
  it('returns plain operation name of the last plan', () => {
    const inc1 = createMockIncident({
      plans: [
        {
          operation: 'clear_temp',
          target: '/tmp',
          parameters: {},
          fault_type: 'disk_temp_files',
          source: 'rule',
          attempt: 1,
        },
      ],
    });
    expect(actionLabel(inc1)).toBe('Clean temporary files');

    const inc2 = createMockIncident({
      plans: [
        {
          operation: 'clear_temp',
          target: '/tmp',
          parameters: {},
          fault_type: 'disk_temp_files',
          source: 'rule',
          attempt: 1,
        },
        {
          operation: 'rotate_logs',
          target: '/logs',
          parameters: {},
          fault_type: 'disk_logs',
          source: 'rule',
          attempt: 2,
        },
      ],
    });
    expect(actionLabel(inc2)).toBe('Archive log files');
  });

  it('returns "None" when there are no plans', () => {
    const inc = createMockIncident({ plans: [] });
    expect(actionLabel(inc)).toBe('None');
  });
});
