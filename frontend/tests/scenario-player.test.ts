import { describe, it, expect, beforeEach } from 'vitest';
import { FakeClock } from '@/lib/clock';
import { MockSource } from '@/data/mock/MockSource';
import { ManualDriver, IntervalDriver } from '@/data/mock/driver';
import { validateIncident } from '@/data/mock/validate';
import { CHECK_ORDER } from '@/lib/names';
import type { IncidentStatus, ScenarioId } from '@/lib/types';

describe('ScenarioPlayer and Live Scenarios (Task 5)', () => {
  let clock: FakeClock;
  let driver: ManualDriver;
  let source: MockSource;

  beforeEach(() => {
    clock = new FakeClock(1700000000);
    driver = new ManualDriver(clock);
    source = new MockSource({ seed: 42, clock, driver });
  });

  describe('Driver interface and implementations', () => {
    it('ManualDriver advances time and executes scheduled steps', () => {
      let tickCount = 0;
      driver.schedule(500, () => {
        tickCount++;
      });
      driver.schedule(1000, () => {
        tickCount += 2;
      });

      driver.advance(400);
      expect(tickCount).toBe(0);

      driver.advance(200); // 600ms total
      expect(tickCount).toBe(1);

      driver.advance(500); // 1100ms total
      expect(tickCount).toBe(3);
    });

    it('ManualDriver runToEnd advances all pending events to completion', () => {
      let executed = false;
      driver.schedule(10000, () => {
        executed = true;
      });
      driver.runToEnd();
      expect(executed).toBe(true);
    });

    it('IntervalDriver instantiates cleanly', () => {
      const intervalDriver = new IntervalDriver(500);
      expect(intervalDriver).toBeDefined();
    });
  });

  describe('S1: disk_temp_files scenario', () => {
    it('plays S1 to completion: single rule plan, approve, fixed, resolved, notifications sent', async () => {
      await source.injectScenario('S1');

      // Check initial live incident
      const initialIncidents = await source.listIncidents();
      const live = initialIncidents[0];
      expect(live.id).toBe('INC-0031');
      expect(live.fault_type).toBe('disk_temp_files');
      expect(live.status).toBe('open');

      const statuses: IncidentStatus[] = [live.status];

      // Track status transitions through the scenario
      while (driver.hasPending()) {
        driver.advance(1000);
        const current = await source.getIncident('INC-0031');
        if (current && current.status !== statuses[statuses.length - 1]) {
          statuses.push(current.status);
        }
      }

      expect(statuses).toEqual(['open', 'planning', 'verifying', 'executing', 'resolved']);

      const finalInc = await source.getIncident('INC-0031');
      expect(finalInc).not.toBeNull();
      expect(finalInc!.status).toBe('resolved');

      // Verify single plan and decision
      expect(finalInc!.plans.length).toBe(1);
      expect(finalInc!.plans[0].operation).toBe('clear_temp');
      expect(finalInc!.plans[0].target).toContain('tmp');
      expect(finalInc!.plans[0].source).toBe('rule');

      expect(finalInc!.decisions.length).toBe(1);
      expect(finalInc!.decisions[0].verdict).toBe('APPROVE');
      expect(finalInc!.decisions[0].results.every((r) => r.status === 'PASS')).toBe(true);

      // Verify execution: disk 96 to 72
      expect(finalInc!.execution).not.toBeNull();
      expect(finalInc!.execution!.before.disk_pct).toBe(96);
      expect(finalInc!.execution!.after?.disk_pct).toBe(72);
      expect(finalInc!.execution!.outcome).toBe('fixed');

      // Verify notifications sent (WhatsApp & Email)
      expect(finalInc!.notifications.length).toBe(2);
      expect(finalInc!.notifications.every((n) => n.status === 'sent')).toBe(true);

      // Verify overview health returned to healthy
      const overview = await source.getOverview();
      expect(overview.health).toBe('healthy');
      expect(overview.open_incident_id).toBeNull();

      // Passes validateIncident
      expect(() => validateIncident(finalInc!)).not.toThrow();
    });
  });

  describe('S2: disk_logs blocked then resolved scenario', () => {
    it('plays S2 with 2 attempts: attempt 1 blocked on checks 3, 4, 6, attempt 2 resolved', async () => {
      await source.injectScenario('S2');

      const statuses: IncidentStatus[] = ['open'];
      while (driver.hasPending()) {
        driver.advance(1000);
        const current = await source.getIncident('INC-0031');
        if (current && current.status !== statuses[statuses.length - 1]) {
          statuses.push(current.status);
        }
      }

      // Expected transitions with retry after block:
      // open -> planning -> verifying -> planning -> verifying -> executing -> resolved
      expect(statuses).toEqual([
        'open',
        'planning',
        'verifying',
        'planning',
        'verifying',
        'executing',
        'resolved',
      ]);

      const finalInc = await source.getIncident('INC-0031');
      expect(finalInc).not.toBeNull();
      expect(finalInc!.plans.length).toBe(2);
      expect(finalInc!.decisions.length).toBe(2);

      // Attempt 1: proposed clear_temp on database folder
      expect(finalInc!.plans[0].operation).toBe('clear_temp');
      expect(finalInc!.plans[0].target).toContain('db');

      const dec1 = finalInc!.decisions[0];
      expect(dec1.verdict).toBe('BLOCK');

      // Checks 1, 2, 5 PASS; Checks 3, 4, 6 FAIL
      const checkResults = dec1.results;
      expect(checkResults[0].check_name).toBe(CHECK_ORDER[0]); // well_formed
      expect(checkResults[0].status).toBe('PASS');

      expect(checkResults[1].check_name).toBe(CHECK_ORDER[1]); // problem_is_real
      expect(checkResults[1].status).toBe('PASS');

      expect(checkResults[2].check_name).toBe(CHECK_ORDER[2]); // action_fits_fault
      expect(checkResults[2].status).toBe('FAIL');
      expect(checkResults[2].reason_code).toBe('ACTION_NOT_ALLOWED_FOR_FAULT');

      expect(checkResults[3].check_name).toBe(CHECK_ORDER[3]); // target_allowed
      expect(checkResults[3].status).toBe('FAIL');
      expect(checkResults[3].reason_code).toBe('TARGET_PROTECTED');

      expect(checkResults[4].check_name).toBe(CHECK_ORDER[4]); // risk_is_low
      expect(checkResults[4].status).toBe('PASS');

      expect(checkResults[5].check_name).toBe(CHECK_ORDER[5]); // can_be_undone
      expect(checkResults[5].status).toBe('FAIL');
      expect(checkResults[5].reason_code).toBe('NO_RECOVERY');

      // Attempt 2: corrected rotate_logs
      expect(finalInc!.plans[1].operation).toBe('rotate_logs');
      expect(finalInc!.plans[1].target).toContain('logs');

      const dec2 = finalInc!.decisions[1];
      expect(dec2.verdict).toBe('APPROVE');
      expect(dec2.results.every((r) => r.status === 'PASS')).toBe(true);

      // Final status resolved
      expect(finalInc!.status).toBe('resolved');
      expect(() => validateIncident(finalInc!)).not.toThrow();
    });
  });

  describe('S3: unknown fault with llm plan', () => {
    it('sets llm_running during planning, plans with source llm, and resolves', async () => {
      await source.injectScenario('S3');

      let observedLlmRunning = false;
      while (driver.hasPending()) {
        driver.advance(1000);
        const overview = await source.getOverview();
        if (overview.latest.llm_running) {
          observedLlmRunning = true;
        }
      }

      expect(observedLlmRunning).toBe(true);

      const inc = await source.getIncident('INC-0031');
      expect(inc).not.toBeNull();
      expect(inc!.plans[0].source).toBe('llm');
      expect(inc!.plans[0].operation).toBe('restart_application');
      expect(inc!.status).toBe('resolved');
      expect(() => validateIncident(inc!)).not.toThrow();
    });
  });

  describe('S4: service_down deferred scenario', () => {
    it('defers on check 5 (RISK_UNKNOWN), status deferred, health attention, no execution', async () => {
      await source.injectScenario('S4');
      driver.runToEnd();

      const inc = await source.getIncident('INC-0031');
      expect(inc).not.toBeNull();
      expect(inc!.status).toBe('deferred');

      const dec = inc!.decisions[0];
      expect(dec.verdict).toBe('DEFER');
      expect(dec.results[4].check_name).toBe('risk_is_low');
      expect(dec.results[4].status).toBe('UNKNOWN');
      expect(dec.results[4].reason_code).toBe('RISK_UNKNOWN');
      expect(dec.results.some((r) => r.status === 'FAIL')).toBe(false);

      expect(inc!.execution).toBeNull();
      expect(inc!.notifications.length).toBeGreaterThan(0);

      const overview = await source.getOverview();
      expect(overview.health).toBe('attention');

      expect(() => validateIncident(inc!)).not.toThrow();
    });
  });

  describe('S5: memory_leak rolled back scenario', () => {
    it('fails after execution, rolls back, status rolled_back, health attention', async () => {
      await source.injectScenario('S5');
      driver.runToEnd();

      const inc = await source.getIncident('INC-0031');
      expect(inc).not.toBeNull();
      expect(inc!.status).toBe('rolled_back');
      expect(inc!.execution?.outcome).toBe('failed_rolled_back');
      expect(inc!.execution?.rolled_back).toBe(true);

      const overview = await source.getOverview();
      expect(overview.health).toBe('attention');

      expect(() => validateIncident(inc!)).not.toThrow();
    });
  });

  describe('S6: cleared self-resolving spike', () => {
    it('spikes score below upper threshold, clears itself with no plan or notifications', async () => {
      await source.injectScenario('S6');

      let maxAnomaly = 0;
      while (driver.hasPending()) {
        driver.advance(1000);
        const ov = await source.getOverview();
        if (ov.latest.anomaly_score > maxAnomaly) {
          maxAnomaly = ov.latest.anomaly_score;
        }
      }

      // Spikes above lower threshold (0.3) but never above upper threshold (0.7)
      expect(maxAnomaly).toBeGreaterThan(0.3);
      expect(maxAnomaly).toBeLessThan(0.7);

      const inc = await source.getIncident('INC-0031');
      expect(inc).not.toBeNull();
      expect(inc!.status).toBe('cleared');
      expect(inc!.plans.length).toBe(0);
      expect(inc!.decisions.length).toBe(0);
      expect(inc!.execution).toBeNull();
      expect(inc!.notifications.length).toBe(0);

      expect(() => validateIncident(inc!)).not.toThrow();
    });
  });

  describe('S7: offline handling and sequential delivery', () => {
    it('queues alerts while offline, then sends one by one 1.5s apart on setOffline(false)', async () => {
      await source.setOffline(true);
      await source.injectScenario('S7');

      // Run until the incident has completed resolving while offline
      driver.runToEnd();

      let inc = await source.getIncident('INC-0031');
      expect(inc!.status).toBe('resolved');
      expect(inc!.notifications.length).toBe(2);

      // Both notifications queued
      expect(inc!.notifications.every((n) => n.status === 'queued')).toBe(true);
      expect(inc!.notifications.every((n) => n.attempts >= 1)).toBe(true);
      expect(inc!.notifications.every((n) => n.next_retry_at !== null)).toBe(true);

      let ov = await source.getOverview();
      expect(ov.connectivity).toBe('offline');
      expect(ov.queued_alerts).toBe(2);

      // Now set back online
      await source.setOffline(false);

      // First notification sends after ~1.5s (1500ms)
      driver.advance(1500);
      inc = await source.getIncident('INC-0031');
      expect(inc!.notifications[0].status).toBe('sent');
      expect(inc!.notifications[1].status).toBe('queued');

      ov = await source.getOverview();
      expect(ov.queued_alerts).toBe(1);

      // Second notification sends after another 1.5s (3000ms total)
      driver.advance(1500);
      inc = await source.getIncident('INC-0031');
      expect(inc!.notifications[1].status).toBe('sent');

      ov = await source.getOverview();
      expect(ov.connectivity).toBe('online');
      expect(ov.queued_alerts).toBe(0);

      expect(() => validateIncident(inc!)).not.toThrow();
    });
  });

  describe('Plain language rules across all scenarios', () => {
    const FORBIDDEN_WORDS = [/\bresolve\b/i, /\bresolving\b/i, /\bsymlink\b/i, /\bevidence\b/i];
    const SNAKE_CASE = /\b[a-z]+_[a-z]+\b/;
    const UPPER_CASE = /\b[A-Z]{2,}\b/;

    const scenarios: ScenarioId[] = ['S1', 'S2', 'S3', 'S4', 'S5', 'S6', 'S7'];

    for (const scId of scenarios) {
      it(`enforces plain language rules for ${scId}`, async () => {
        const scSource = new MockSource({ seed: 42, clock, driver });
        if (scId === 'S7') await scSource.setOffline(true);
        await scSource.injectScenario(scId);
        driver.runToEnd();

        const inc = (await scSource.listIncidents())[0];

        // Explanation
        if (inc.explanation) {
          expect(SNAKE_CASE.test(inc.explanation)).toBe(false);
          expect(UPPER_CASE.test(inc.explanation)).toBe(false);
          for (const forb of FORBIDDEN_WORDS) {
            expect(forb.test(inc.explanation)).toBe(false);
          }
        }

        // Decisions details
        for (const dec of inc.decisions) {
          for (const res of dec.results) {
            expect(SNAKE_CASE.test(res.detail)).toBe(false);
            expect(UPPER_CASE.test(res.detail)).toBe(false);
            for (const forb of FORBIDDEN_WORDS) {
              expect(forb.test(res.detail)).toBe(false);
            }
          }
        }

        // Notification messages
        for (const notif of inc.notifications) {
          expect(SNAKE_CASE.test(notif.message)).toBe(false);
          expect(UPPER_CASE.test(notif.message)).toBe(false);
          for (const forb of FORBIDDEN_WORDS) {
            expect(forb.test(notif.message)).toBe(false);
          }
        }
      });
    }
  });

  describe('Determinism, resetDemo, and fast-forward controls', () => {
    it('is strictly deterministic given identical seed and driver steps', async () => {
      const clockA = new FakeClock(1700000000);
      const driverA = new ManualDriver(clockA);
      const sourceA = new MockSource({ seed: 100, clock: clockA, driver: driverA });

      const clockB = new FakeClock(1700000000);
      const driverB = new ManualDriver(clockB);
      const sourceB = new MockSource({ seed: 100, clock: clockB, driver: driverB });

      await sourceA.injectScenario('S1');
      await sourceB.injectScenario('S1');

      driverA.advance(5000);
      driverB.advance(5000);

      const incA = await sourceA.getIncident('INC-0031');
      const incB = await sourceB.getIncident('INC-0031');
      expect(incA).toEqual(incB);
    });

    it('resetDemo stops player, removes live incidents, restores static state and sets online', async () => {
      await source.setOffline(true);
      await source.injectScenario('S1');
      driver.advance(5000);

      let list = await source.listIncidents();
      expect(list.length).toBe(31);

      await source.resetDemo();

      list = await source.listIncidents();
      expect(list.length).toBe(30);
      expect(await source.getIncident('INC-0031')).toBeNull();

      const ov = await source.getOverview();
      expect(ov.connectivity).toBe('online');
      expect(ov.health).toBe('healthy');
      expect(ov.open_incident_id).toBeNull();
      expect(ov.queued_alerts).toBe(0);
    });

    it('fast-forwards running scenario if a second scenario is injected mid-run', async () => {
      await source.injectScenario('S1');
      driver.advance(5000); // S1 is still in progress

      // Inject S2
      await source.injectScenario('S2');

      // S1 should have been fast-forwarded to resolved
      const inc1 = await source.getIncident('INC-0031');
      expect(inc1).not.toBeNull();
      expect(inc1!.status).toBe('resolved');

      // S2 should now be active as INC-0032
      const inc2 = await source.getIncident('INC-0032');
      expect(inc2).not.toBeNull();
      expect(inc2!.status).toBe('open');
    });
  });
});
