import { describe, it, expect } from 'vitest';
import { attemptsOf } from '@/lib/attempts';
import type { Incident, FixPlan, Decision } from '@/lib/types';

describe('attemptsOf', () => {
  it('returns empty array when incident has no plans', () => {
    const incident: Incident = {
      id: 'INC-0001',
      status: 'cleared',
      fault_type: 'disk_temp_files',
      opened_at: 1000,
      closed_at: 1050,
      plans: [],
      decisions: [],
      execution: null,
      explanation: 'Cleared on its own.',
      notifications: [],
      audit: [],
    };

    expect(attemptsOf(incident)).toEqual([]);
  });

  it('pairs 1 plan with 1 decision', () => {
    const plan: FixPlan = {
      attempt: 1,
      operation: 'clear_temp',
      target: '/tmp',
      parameters: {},
      fault_type: 'disk_temp_files',
      source: 'rule',
    };
    const decision: Decision = {
      verdict: 'APPROVE',
      results: [],
      policy_version: '1',
      decided_at: 1020,
    };

    const incident: Incident = {
      id: 'INC-0002',
      status: 'resolved',
      fault_type: 'disk_temp_files',
      opened_at: 1000,
      closed_at: 1100,
      plans: [plan],
      decisions: [decision],
      execution: null,
      explanation: 'Resolved.',
      notifications: [],
      audit: [],
    };

    const attempts = attemptsOf(incident);
    expect(attempts).toHaveLength(1);
    expect(attempts[0]).toEqual({
      attempt: 1,
      plan,
      decision,
    });
  });

  it('pairs 2 plans with 2 decisions in order', () => {
    const plan1: FixPlan = {
      attempt: 1,
      operation: 'clear_temp',
      target: '/sandbox/db/data',
      parameters: {},
      fault_type: 'disk_logs',
      source: 'rule',
    };
    const decision1: Decision = {
      verdict: 'BLOCK',
      results: [],
      policy_version: '1',
      decided_at: 1020,
    };
    const plan2: FixPlan = {
      attempt: 2,
      operation: 'rotate_logs',
      target: '/sandbox/app/logs',
      parameters: {},
      fault_type: 'disk_logs',
      source: 'rule',
    };
    const decision2: Decision = {
      verdict: 'APPROVE',
      results: [],
      policy_version: '1',
      decided_at: 1060,
    };

    const incident: Incident = {
      id: 'INC-0003',
      status: 'resolved',
      fault_type: 'disk_logs',
      opened_at: 1000,
      closed_at: 1150,
      plans: [plan1, plan2],
      decisions: [decision1, decision2],
      execution: null,
      explanation: 'Resolved on second attempt.',
      notifications: [],
      audit: [],
    };

    const attempts = attemptsOf(incident);
    expect(attempts).toHaveLength(2);
    expect(attempts[0]).toEqual({ attempt: 1, plan: plan1, decision: decision1 });
    expect(attempts[1]).toEqual({ attempt: 2, plan: plan2, decision: decision2 });
  });

  it('handles plan without decision (e.g. during planning or early verifying)', () => {
    const plan: FixPlan = {
      attempt: 1,
      operation: 'restart_service',
      target: 'test.service',
      parameters: {},
      fault_type: 'service_down',
      source: 'rule',
    };

    const incident: Incident = {
      id: 'INC-0004',
      status: 'planning',
      fault_type: 'service_down',
      opened_at: 1000,
      closed_at: null,
      plans: [plan],
      decisions: [],
      execution: null,
      explanation: null,
      notifications: [],
      audit: [],
    };

    const attempts = attemptsOf(incident);
    expect(attempts).toHaveLength(1);
    expect(attempts[0]).toEqual({ attempt: 1, plan, decision: null });
  });

  it('handles mismatched lengths (2 plans, 1 decision)', () => {
    const plan1: FixPlan = {
      attempt: 1,
      operation: 'clear_temp',
      target: '/sandbox/db/data',
      parameters: {},
      fault_type: 'disk_logs',
      source: 'rule',
    };
    const decision1: Decision = {
      verdict: 'BLOCK',
      results: [],
      policy_version: '1',
      decided_at: 1020,
    };
    const plan2: FixPlan = {
      attempt: 2,
      operation: 'rotate_logs',
      target: '/sandbox/app/logs',
      parameters: {},
      fault_type: 'disk_logs',
      source: 'rule',
    };

    const incident: Incident = {
      id: 'INC-0005',
      status: 'verifying',
      fault_type: 'disk_logs',
      opened_at: 1000,
      closed_at: null,
      plans: [plan1, plan2],
      decisions: [decision1],
      execution: null,
      explanation: null,
      notifications: [],
      audit: [],
    };

    const attempts = attemptsOf(incident);
    expect(attempts).toHaveLength(2);
    expect(attempts[0]).toEqual({ attempt: 1, plan: plan1, decision: decision1 });
    expect(attempts[1]).toEqual({ attempt: 2, plan: plan2, decision: null });
  });
});
