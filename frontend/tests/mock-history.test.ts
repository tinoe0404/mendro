import { describe, it, expect } from 'vitest';
import { FakeClock } from '@/lib/clock';
import {
  generateMockHistory,
  validateIncident,
  MOCK_OVERVIEW,
  MOCK_SETTINGS,
  MOCK_MACHINES,
  getMockMachines,
  getMachineDetail,
  generateIncidentCounts,
} from '@/data/mock';
import type { Incident } from '@/lib/types';

describe('Mock History Generation & Consistency', () => {
  const FIXED_NOW = 1700000000; // Reference timestamp in seconds
  const clock = new FakeClock(FIXED_NOW);

  it('generates exactly 30 incidents deterministically', () => {
    const history1 = generateMockHistory({ seed: 42, clock });
    const history2 = generateMockHistory({ seed: 42, clock });
    const historyDiff = generateMockHistory({ seed: 99, clock });

    expect(history1.length).toBe(30);
    expect(history2.length).toBe(30);
    expect(history1).toEqual(history2);
    expect(history1).not.toEqual(historyDiff);
  });

  it('generates IDs in strict time order from INC-0001 to INC-0030', () => {
    const history = generateMockHistory({ seed: 42, clock });
    const ids = history.map((inc) => inc.id);
    const expectedIds = Array.from({ length: 30 }, (_, i) => `INC-${String(i + 1).padStart(4, '0')}`);
    expect(ids).toEqual(expectedIds);

    // Assert strictly increasing opened_at timestamps
    for (let i = 1; i < history.length; i++) {
      expect(history[i].opened_at).toBeGreaterThan(history[i - 1].opened_at);
    }
  });

  it('matches exact outcome counts: 20 resolved (1 attempt), 4 blocked->resolved (2 attempts), 2 deferred, 2 rolled back, 2 cleared', () => {
    const history = generateMockHistory({ seed: 42, clock });

    const resolvedAttempt1 = history.filter(
      (inc) => inc.status === 'resolved' && inc.plans.length === 1 && inc.decisions[0]?.verdict === 'APPROVE'
    );
    const blockedThenResolved = history.filter(
      (inc) =>
        inc.status === 'resolved' &&
        inc.plans.length === 2 &&
        inc.decisions[0]?.verdict === 'BLOCK' &&
        inc.decisions[1]?.verdict === 'APPROVE'
    );
    const deferred = history.filter((inc) => inc.status === 'deferred');
    const rolledBack = history.filter((inc) => inc.status === 'rolled_back');
    const cleared = history.filter((inc) => inc.status === 'cleared');

    expect(resolvedAttempt1.length).toBe(20);
    expect(blockedThenResolved.length).toBe(4);
    expect(deferred.length).toBe(2);
    expect(rolledBack.length).toBe(2);
    expect(cleared.length).toBe(2);
  });

  it('matches exact fault mix across all 30 incidents', () => {
    const history = generateMockHistory({ seed: 42, clock });

    const counts: Record<string, number> = {};
    for (const inc of history) {
      counts[inc.fault_type] = (counts[inc.fault_type] || 0) + 1;
    }

    expect(counts['disk_temp_files']).toBe(8);
    expect(counts['disk_logs']).toBe(6);
    expect(counts['memory_leak']).toBe(6);
    expect(counts['service_down']).toBe(4);
    expect(counts['config_error']).toBe(3);
    expect(counts['unknown']).toBe(3);
  });

  it('plans all 3 unknown faults with source llm, and all other plans with source rule', () => {
    const history = generateMockHistory({ seed: 42, clock });

    const unknownIncidents = history.filter((inc) => inc.fault_type === 'unknown');
    expect(unknownIncidents.length).toBe(3);
    for (const inc of unknownIncidents) {
      expect(inc.status).toBe('resolved');
      expect(inc.plans.every((p) => p.source === 'llm')).toBe(true);
    }

    const otherIncidents = history.filter((inc) => inc.fault_type !== 'unknown');
    for (const inc of otherIncidents) {
      for (const p of inc.plans) {
        expect(p.source).toBe('rule');
      }
    }
  });

  it('validates all 30 generated incidents with validateIncident', () => {
    const history = generateMockHistory({ seed: 42, clock });
    for (const inc of history) {
      expect(() => validateIncident(inc)).not.toThrow();
    }
  });

  it('supports stopAtFirstFail option in generator', () => {
    const historyFull = generateMockHistory({ seed: 42, clock, stopAtFirstFail: false });
    const historyHalted = generateMockHistory({ seed: 42, clock, stopAtFirstFail: true });

    // In blocked decisions under stopAtFirstFail=true, checks after the first FAIL must be NOT_RUN
    const blockedDecisions = historyHalted
      .flatMap((inc) => inc.decisions)
      .filter((d) => d.verdict === 'BLOCK');

    expect(blockedDecisions.length).toBeGreaterThan(0);
    for (const d of blockedDecisions) {
      const failIndex = d.results.findIndex((r) => r.status === 'FAIL');
      expect(failIndex).toBeGreaterThanOrEqual(0);
      for (let i = failIndex + 1; i < d.results.length; i++) {
        expect(d.results[i].status).toBe('NOT_RUN');
      }
    }
  });

  describe('validateIncident negative checks', () => {
    const validIncident = generateMockHistory({ seed: 42, clock })[0];

    it('rejects a resolved incident with a BLOCK verdict', () => {
      const broken: Incident = {
        ...validIncident,
        status: 'resolved',
        decisions: [{ ...validIncident.decisions[0], verdict: 'BLOCK' }],
      };
      expect(() => validateIncident(broken)).toThrow();
    });

    it('rejects an incident with timestamps out of order', () => {
      const broken: Incident = {
        ...validIncident,
        closed_at: validIncident.opened_at - 100,
      };
      expect(() => validateIncident(broken)).toThrow();
    });

    it('rejects an incident with missing checks in decisions', () => {
      const broken: Incident = {
        ...validIncident,
        decisions: [
          {
            ...validIncident.decisions[0],
            results: validIncident.decisions[0].results.slice(0, 3), // Only 3 checks
          },
        ],
      };
      expect(() => validateIncident(broken)).toThrow();
    });

    it('rejects an incident with jargon or snake_case in explanation', () => {
      const broken: Incident = {
        ...validIncident,
        explanation: 'We need to resolve_this issue with symlink evidence.',
      };
      expect(() => validateIncident(broken)).toThrow();
    });
  });

  it('ensures notification uniqueness across all generated incidents', () => {
    const history = generateMockHistory({ seed: 42, clock });
    const allNotifs = history.flatMap((inc) => inc.notifications);
    const notifIds = allNotifs.map((n) => n.id);
    const uniqueIds = new Set(notifIds);
    expect(notifIds.length).toBe(uniqueIds.size);
    // 28 non-cleared incidents * 2 notifications = 56 notifications
    expect(notifIds.length).toBe(56);

    // At least one notification had a failed first attempt before delivery
    const retried = allNotifs.filter((n) => n.attempts > 1);
    expect(retried.length).toBeGreaterThan(0);
  });

  describe('Remote mock generator consistency', () => {
    it('generates 7 machines across 3 customers with unique IDs', () => {
      const machines = getMockMachines(FIXED_NOW);
      expect(machines).toHaveLength(7);

      const ids = machines.map((m) => m.id);
      expect(new Set(ids).size).toBe(7);

      const customerIds = new Set(machines.map((m) => m.customer_id));
      expect(customerIds).toEqual(new Set(['c-ndlovu', 'c-chikwanha', 'c-moyo']));
    });

    it('generates recent incident summaries for every machine', () => {
      const history = generateMockHistory({ seed: 42, clock });
      const machines = getMockMachines(FIXED_NOW);

      for (const machine of machines) {
        const detail = getMachineDetail(machine.id, history, FIXED_NOW);
        expect(detail).not.toBeNull();
        expect(detail?.recent.length).toBeGreaterThan(0);
        for (const summary of detail!.recent) {
          expect(summary.machine_id).toBe(machine.id);
        }
      }
    });

    it('generates deterministic IncidentCount rows referencing existing machines and customers', () => {
      const history = generateMockHistory({ seed: 42, clock });
      const machines = getMockMachines(FIXED_NOW);
      const machineMap = new Map(machines.map((m) => [m.id, m]));

      const counts1 = generateIncidentCounts(history, FIXED_NOW, 42);
      const counts2 = generateIncidentCounts(history, FIXED_NOW, 42);
      expect(counts1).toEqual(counts2);

      // 7 machines * 12 weeks * 6 faults = 504 entries
      expect(counts1).toHaveLength(504);

      for (const row of counts1) {
        const machine = machineMap.get(row.machine_id);
        expect(machine).toBeDefined();
        expect(row.customer_id).toBe(machine!.customer_id);
        expect(row.count).toBeGreaterThanOrEqual(0);
      }
    });
  });
});
