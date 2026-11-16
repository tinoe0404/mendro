import { describe, it, expect } from 'vitest';
import { buildTimeline } from '@/lib/timeline';
import type { Incident, FixPlan, Decision, Execution, Notification } from '@/lib/types';

function createBaseIncident(overrides: Partial<Incident> = {}): Incident {
  return {
    id: 'INC-0001',
    fault_type: 'disk_temp_files',
    status: 'resolved',
    opened_at: 1700000000,
    closed_at: 1700000075,
    plans: [],
    decisions: [],
    execution: null,
    explanation: null,
    notifications: [],
    audit: [],
    ...overrides,
  };
}

describe('buildTimeline pure function', () => {
  it('builds a standard single-plan resolved incident timeline in correct chronological order', () => {
    const plan: FixPlan = {
      operation: 'clear_temp',
      target: '/sandbox/app/tmp',
      parameters: {},
      fault_type: 'disk_temp_files',
      source: 'rule',
      attempt: 1,
    };
    const decision: Decision = {
      verdict: 'APPROVE',
      results: [],
      policy_version: '1',
      decided_at: 1700000020,
    };
    const execution: Execution = {
      started_at: 1700000030,
      finished_at: 1700000050,
      outcome: 'fixed',
      before: {} as any,
      after: {} as any,
      rolled_back: false,
    };
    const notification: Notification = {
      id: 'NOTIF-1',
      channel: 'email',
      status: 'sent',
      attempts: 1,
      next_retry_at: null,
      message: 'Incident resolved.',
      created_at: 1700000075,
      sent_at: 1700000080,
    };

    const incident = createBaseIncident({
      plans: [plan],
      decisions: [decision],
      execution,
      explanation: 'Temporary files cleaned successfully.',
      notifications: [notification],
    });

    const timeline = buildTimeline(incident);

    // Should contain: Detected -> Plan proposed -> Checked -> Fix applied -> Fix result -> Explained -> Alert sent
    expect(timeline.map((e) => e.label)).toEqual([
      'Detected',
      'Plan proposed',
      'Checked',
      'Fix applied',
      'Fix result',
      'Explained',
      'Alert sent',
    ]);

    // Timestamps are sorted non-decreasing
    for (let i = 1; i < timeline.length; i++) {
      expect(timeline[i].at).toBeGreaterThanOrEqual(timeline[i - 1].at);
    }

    // Check detail formatting
    const planEvent = timeline.find((e) => e.label === 'Plan proposed')!;
    expect(planEvent.detail).toContain("from Mendro's rule list");

    const checkedEvent = timeline.find((e) => e.label === 'Checked')!;
    expect(checkedEvent.detail).toContain('Approved');

    const resultEvent = timeline.find((e) => e.label === 'Fix result')!;
    expect(resultEvent.detail).toBe('Fixed');
  });

  it('shows both plans and both decisions in order for a two-plan retried incident', () => {
    const plan1: FixPlan = {
      operation: 'clear_temp',
      target: '/sandbox/db/data',
      parameters: {},
      fault_type: 'disk_logs',
      source: 'rule',
      attempt: 1,
    };
    const dec1: Decision = {
      verdict: 'BLOCK',
      results: [],
      policy_version: '1',
      decided_at: 1700000010,
    };
    const plan2: FixPlan = {
      operation: 'rotate_logs',
      target: '/sandbox/app/logs',
      parameters: {},
      fault_type: 'disk_logs',
      source: 'rule',
      attempt: 2,
    };
    const dec2: Decision = {
      verdict: 'APPROVE',
      results: [],
      policy_version: '1',
      decided_at: 1700000025,
    };
    const execution: Execution = {
      started_at: 1700000035,
      finished_at: 1700000055,
      outcome: 'fixed',
      before: {} as any,
      after: {} as any,
      rolled_back: false,
    };

    const incident = createBaseIncident({
      plans: [plan1, plan2],
      decisions: [dec1, dec2],
      execution,
      explanation: 'Logs rotated after first plan blocked.',
    });

    const timeline = buildTimeline(incident);
    const labels = timeline.map((e) => e.label);

    expect(labels).toEqual([
      'Detected',
      'Plan proposed',
      'Checked',
      'Plan proposed',
      'Checked',
      'Fix applied',
      'Fix result',
      'Explained',
    ]);

    const planEvents = timeline.filter((e) => e.label === 'Plan proposed');
    expect(planEvents[0].detail).toContain("Mendro's rule list");
    expect(planEvents[1].detail).toContain('Attempt 2');

    const decEvents = timeline.filter((e) => e.label === 'Checked');
    expect(decEvents[0].detail).toContain('Blocked');
    expect(decEvents[1].detail).toContain('Approved');
  });

  it('formats LLM plan source as "from the local model"', () => {
    const plan: FixPlan = {
      operation: 'restart_application',
      target: 'shopapp.service',
      parameters: {},
      fault_type: 'unknown',
      source: 'llm',
      attempt: 1,
    };
    const dec: Decision = {
      verdict: 'APPROVE',
      results: [],
      policy_version: '1',
      decided_at: 1700000020,
    };

    const incident = createBaseIncident({
      plans: [plan],
      decisions: [dec],
    });

    const timeline = buildTimeline(incident);
    const planEvent = timeline.find((e) => e.label === 'Plan proposed')!;
    expect(planEvent.detail).toContain('from the local model');
  });

  it('contains only Detected and a closing event for a cleared incident', () => {
    const incident = createBaseIncident({
      status: 'cleared',
      plans: [],
      decisions: [],
      execution: null,
      explanation: 'Sensors normalized.',
      closed_at: 1700000120,
    });

    const timeline = buildTimeline(incident);
    expect(timeline).toHaveLength(2);
    expect(timeline[0].label).toBe('Detected');
    expect(timeline[1].label).toBe('Cleared');
    expect(timeline[1].at).toBe(1700000120);
  });

  it('ends on its latest event for an in-progress incident', () => {
    // Stage 1: planning
    const inPlanning = createBaseIncident({
      status: 'planning',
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
      closed_at: null,
    });
    const tlPlanning = buildTimeline(inPlanning);
    expect(tlPlanning[tlPlanning.length - 1].label).toBe('Plan proposed');

    // Stage 2: verifying
    const inVerifying = createBaseIncident({
      status: 'verifying',
      plans: inPlanning.plans,
      decisions: [
        {
          verdict: 'APPROVE',
          results: [],
          policy_version: '1',
          decided_at: 1700000020,
        },
      ],
      closed_at: null,
    });
    const tlVerifying = buildTimeline(inVerifying);
    expect(tlVerifying[tlVerifying.length - 1].label).toBe('Checked');

    // Stage 3: executing
    const inExecuting = createBaseIncident({
      status: 'executing',
      plans: inPlanning.plans,
      decisions: inVerifying.decisions,
      execution: {
        started_at: 1700000030,
        finished_at: 0,
        outcome: 'not_run',
        before: {} as any,
        after: null,
        rolled_back: false,
      },
      closed_at: null,
    });
    const tlExecuting = buildTimeline(inExecuting);
    expect(tlExecuting[tlExecuting.length - 1].label).toBe('Fix applied');
  });

  it('marks rolled_back fix result as "Undone"', () => {
    const incident = createBaseIncident({
      status: 'rolled_back',
      plans: [
        {
          operation: 'rollback_config',
          target: '/sandbox/app/config',
          parameters: {},
          fault_type: 'config_error',
          source: 'rule',
          attempt: 1,
        },
      ],
      decisions: [
        {
          verdict: 'APPROVE',
          results: [],
          policy_version: '1',
          decided_at: 1700000010,
        },
      ],
      execution: {
        started_at: 1700000020,
        finished_at: 1700000040,
        outcome: 'failed_rolled_back',
        before: {} as any,
        after: {} as any,
        rolled_back: true,
      },
      closed_at: 1700000050,
    });

    const timeline = buildTimeline(incident);
    const resultEvent = timeline.find((e) => e.label === 'Fix result')!;
    expect(resultEvent.detail).toBe('Undone');
  });
});
