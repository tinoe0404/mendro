import { describe, it, expect } from 'vitest';
import { stepState, StepStatus, StepInfo } from '@/lib/stepper';
import type { Incident, FixPlan, CheckResult } from '@/lib/types';

function createMockIncident(overrides: Partial<Incident> = {}): Incident {
  return {
    id: 'INC-TEST',
    fault_type: 'disk_temp_files',
    status: 'open',
    opened_at: 1000,
    closed_at: null,
    plans: [],
    decisions: [],
    execution: null,
    explanation: null,
    notifications: [],
    audit: [],
    ...overrides,
  };
}

describe('stepState pure function', () => {
  it('handles "open" status: Detected done, Planned current, others not started', () => {
    const inc = createMockIncident({ status: 'open' });
    const steps = stepState(inc);
    expect(steps).not.toBeNull();
    expect(steps).toHaveLength(5);

    expect(steps![0]).toEqual(expect.objectContaining({ id: 'detected', label: 'Detected', status: 'done' }));
    expect(steps![1]).toEqual(expect.objectContaining({ id: 'planned', label: 'Planned', status: 'current' }));
    expect(steps![2]).toEqual(expect.objectContaining({ id: 'checked', label: 'Checked', status: 'not-started' }));
    expect(steps![3]).toEqual(expect.objectContaining({ id: 'fixed', label: 'Fixed', status: 'not-started' }));
    expect(steps![4]).toEqual(expect.objectContaining({ id: 'explained', label: 'Explained', status: 'not-started' }));
  });

  it('handles "planning" status: Detected done, Planned current', () => {
    const inc = createMockIncident({ status: 'planning' });
    const steps = stepState(inc);
    expect(steps).not.toBeNull();
    expect(steps![0].status).toBe('done');
    expect(steps![1].status).toBe('current');
    expect(steps![2].status).toBe('not-started');
  });

  it('handles "verifying" status: Detected and Planned done, Checked current', () => {
    const inc = createMockIncident({ status: 'verifying' });
    const steps = stepState(inc);
    expect(steps).not.toBeNull();
    expect(steps![0].status).toBe('done');
    expect(steps![1].status).toBe('done');
    expect(steps![2].status).toBe('current');
    expect(steps![3].status).toBe('not-started');
  });

  it('handles "executing" status: Detected, Planned, Checked done, Fixed current', () => {
    const inc = createMockIncident({ status: 'executing' });
    const steps = stepState(inc);
    expect(steps).not.toBeNull();
    expect(steps![0].status).toBe('done');
    expect(steps![1].status).toBe('done');
    expect(steps![2].status).toBe('done');
    expect(steps![3].status).toBe('current');
    expect(steps![4].status).toBe('not-started');
  });

  it('handles "resolved" status: all done through Explained', () => {
    const inc = createMockIncident({ status: 'resolved', closed_at: 1200 });
    const steps = stepState(inc);
    expect(steps).not.toBeNull();
    expect(steps![0].status).toBe('done');
    expect(steps![1].status).toBe('done');
    expect(steps![2].status).toBe('done');
    expect(steps![3].status).toBe('done');
    expect(steps![4].status).toBe('done');
  });

  it('handles "blocked then retried" with attempt 2 during planning: Planned current with "Second attempt"', () => {
    const plans: FixPlan[] = [
      { operation: 'clear_temp', target: '/tmp', parameters: {}, fault_type: 'disk_temp_files', source: 'rule', attempt: 1 },
      { operation: 'rotate_logs', target: '/logs', parameters: {}, fault_type: 'disk_logs', source: 'rule', attempt: 2 },
    ];
    const inc = createMockIncident({ status: 'planning', plans });
    const steps = stepState(inc);
    expect(steps).not.toBeNull();
    expect(steps![0].status).toBe('done');
    expect(steps![1].status).toBe('current');
    expect(steps![1].sublabel).toBe('Second attempt');
    expect(steps![2].status).toBe('not-started');
  });

  it('handles "blocked then retried" with attempt 2 during verifying: Planned current with "Second attempt"', () => {
    const plans: FixPlan[] = [
      { operation: 'clear_temp', target: '/tmp', parameters: {}, fault_type: 'disk_temp_files', source: 'rule', attempt: 1 },
      { operation: 'rotate_logs', target: '/logs', parameters: {}, fault_type: 'disk_logs', source: 'rule', attempt: 2 },
    ];
    const inc = createMockIncident({ status: 'verifying', plans });
    const steps = stepState(inc);
    expect(steps).not.toBeNull();
    expect(steps![0].status).toBe('done');
    expect(steps![1].status).toBe('current');
    expect(steps![1].sublabel).toBe('Second attempt');
    expect(steps![2].status).toBe('not-started');
  });

  it('handles "deferred" status: Checked marked "Held", later steps not started, caption "Nothing was run."', () => {
    const inc = createMockIncident({ status: 'deferred', closed_at: 1200 });
    const steps = stepState(inc);
    expect(steps).not.toBeNull();
    expect(steps![0].status).toBe('done');
    expect(steps![1].status).toBe('done');
    expect(steps![2].status).toBe('held');
    expect(steps![2].caption).toBe('Nothing was run.');
    expect(steps![3].status).toBe('not-started');
    expect(steps![4].status).toBe('not-started');
  });

  it('handles "rolled_back" status: Fixed marked "Undone", Explained done', () => {
    const inc = createMockIncident({ status: 'rolled_back', closed_at: 1200 });
    const steps = stepState(inc);
    expect(steps).not.toBeNull();
    expect(steps![0].status).toBe('done');
    expect(steps![1].status).toBe('done');
    expect(steps![2].status).toBe('done');
    expect(steps![3].status).toBe('undone');
    expect(steps![4].status).toBe('done');
  });

  it('handles "cleared" status: returns null (not shown at all)', () => {
    const inc = createMockIncident({ status: 'cleared', closed_at: 1200 });
    const steps = stepState(inc);
    expect(steps).toBeNull();
  });
});
