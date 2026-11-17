import { describe, it, expect } from 'vitest';
import {
  STALE_AFTER_MINUTES,
  machineState,
  sortMachines,
  fleetSummary,
} from '@/lib/fleet';
import type { MachineStatus } from '@/lib/types';

describe('fleet logic', () => {
  const now = 1700000000;

  describe('STALE_AFTER_MINUTES', () => {
    it('is configured to 15 minutes', () => {
      expect(STALE_AFTER_MINUTES).toBe(15);
    });
  });

  describe('machineState', () => {
    it('handles the exact 15-minute boundary', () => {
      // Exactly 15 minutes (900 seconds) - does not exceed stale limit
      const machineAtBoundary: MachineStatus = {
        id: 'm-1',
        name: 'POS Terminal',
        health: 'healthy',
        last_seen: now - 15 * 60,
        open_incidents: 0,
        customer_id: 'c-test',
        customer_name: 'Test Customer',
      };
      const stateAtBoundary = machineState(machineAtBoundary, now);
      expect(stateAtBoundary.silentFor).toBe(900);
      expect(stateAtBoundary.stale).toBe(false);
      expect(stateAtBoundary.state).toBe('healthy');

      // 15 minutes and 1 second (901 seconds) - exceeds stale limit
      const machineOverBoundary: MachineStatus = {
        id: 'm-2',
        name: 'POS Terminal',
        health: 'healthy',
        last_seen: now - (15 * 60 + 1),
        open_incidents: 0,
        customer_id: 'c-test',
        customer_name: 'Test Customer',
      };
      const stateOverBoundary = machineState(machineOverBoundary, now);
      expect(stateOverBoundary.silentFor).toBe(901);
      expect(stateOverBoundary.stale).toBe(true);
      expect(stateOverBoundary.state).toBe('unreachable');
    });

    it('handles a healthy machine that has gone stale becoming unreachable', () => {
      const staleMachine: MachineStatus = {
        id: 'm-stale',
        name: 'Office Mac',
        health: 'healthy',
        last_seen: now - 20 * 60,
        open_incidents: 0,
        customer_id: 'c-test',
        customer_name: 'Test Customer',
      };
      const res = machineState(staleMachine, now);
      expect(res.stale).toBe(true);
      expect(res.state).toBe('unreachable');
    });

    it('handles the 3-hour case', () => {
      const threeHourMachine: MachineStatus = {
        id: 'm-3h',
        name: 'Scanner PC',
        health: 'healthy',
        last_seen: now - 3 * 3600,
        open_incidents: 0,
        customer_id: 'c-test',
        customer_name: 'Test Customer',
      };
      const res = machineState(threeHourMachine, now);
      expect(res.silentFor).toBe(3 * 3600);
      expect(res.stale).toBe(true);
      expect(res.state).toBe('unreachable');
    });

    it('preserves unreachable health even when silence is under 15 minutes', () => {
      const machine: MachineStatus = {
        id: 'm-unreach',
        name: 'Scanner PC',
        health: 'unreachable',
        last_seen: now - 300,
        open_incidents: 0,
        customer_id: 'c-test',
        customer_name: 'Test Customer',
      };
      const res = machineState(machine, now);
      expect(res.stale).toBe(false);
      expect(res.state).toBe('unreachable');
      expect(res.silentFor).toBe(300);
    });

    it('preserves attention and incident states when not stale', () => {
      const attentionMachine: MachineStatus = {
        id: 'm-att',
        name: 'Server 1',
        health: 'attention',
        last_seen: now - 60,
        open_incidents: 1,
        customer_id: 'c-test',
        customer_name: 'Test Customer',
      };
      expect(machineState(attentionMachine, now)).toEqual({
        state: 'attention',
        stale: false,
        silentFor: 60,
      });

      const incidentMachine: MachineStatus = {
        id: 'm-inc',
        name: 'Server 2',
        health: 'incident',
        last_seen: now - 120,
        open_incidents: 1,
        customer_id: 'c-test',
        customer_name: 'Test Customer',
      };
      expect(machineState(incidentMachine, now)).toEqual({
        state: 'incident',
        stale: false,
        silentFor: 120,
      });
    });
  });

  describe('sortMachines', () => {
    it('orders by attention -> incident -> unreachable -> healthy, then alphabetically by name', () => {
      const machines: MachineStatus[] = [
        { id: '1', name: 'Zebra Healthy', health: 'healthy', last_seen: now - 10, open_incidents: 0, customer_id: 'c-test', customer_name: 'Test Customer' },
        { id: '2', name: 'Alpha Healthy', health: 'healthy', last_seen: now - 10, open_incidents: 0, customer_id: 'c-test', customer_name: 'Test Customer' },
        { id: '3', name: 'Beta Unreachable', health: 'unreachable', last_seen: now - 10, open_incidents: 0, customer_id: 'c-test', customer_name: 'Test Customer' },
        { id: '4', name: 'Alpha Incident', health: 'incident', last_seen: now - 10, open_incidents: 1, customer_id: 'c-test', customer_name: 'Test Customer' },
        { id: '5', name: 'Zebra Attention', health: 'attention', last_seen: now - 10, open_incidents: 1, customer_id: 'c-test', customer_name: 'Test Customer' },
        { id: '6', name: 'Alpha Attention', health: 'attention', last_seen: now - 10, open_incidents: 1, customer_id: 'c-test', customer_name: 'Test Customer' },
        { id: '7', name: 'Stale Machine', health: 'healthy', last_seen: now - 2000, open_incidents: 0, customer_id: 'c-test', customer_name: 'Test Customer' }, // Stale -> unreachable
      ];

      const sorted = sortMachines(machines, now);
      const names = sorted.map((m) => m.name);

      expect(names).toEqual([
        'Alpha Attention',
        'Zebra Attention',
        'Alpha Incident',
        'Beta Unreachable',
        'Stale Machine',
        'Alpha Healthy',
        'Zebra Healthy',
      ]);
    });
  });

  describe('fleetSummary', () => {
    it('handles 0 machines', () => {
      const summary = fleetSummary([], now);
      expect(summary.counts).toEqual({
        healthy: 0,
        incident: 0,
        attention: 0,
        unreachable: 0,
        total: 0,
      });
      expect(summary.sentence).toBe('0 machines.');
    });

    it('handles 1 machine', () => {
      const machines: MachineStatus[] = [
        { id: '1', name: 'Front PC', health: 'healthy', last_seen: now - 10, open_incidents: 0, customer_id: 'c-test', customer_name: 'Test Customer' },
      ];
      const summary = fleetSummary(machines, now);
      expect(summary.counts.healthy).toBe(1);
      expect(summary.sentence).toBe('1 machine. 1 healthy.');
    });

    it('handles 3 machines matching the spec example and omits zero groups', () => {
      const machines: MachineStatus[] = [
        { id: '1', name: 'Front PC', health: 'healthy', last_seen: now - 10, open_incidents: 0, customer_id: 'c-test', customer_name: 'Test Customer' },
        { id: '2', name: 'Back PC', health: 'incident', last_seen: now - 10, open_incidents: 1, customer_id: 'c-test', customer_name: 'Test Customer' },
        { id: '3', name: 'Scanner', health: 'unreachable', last_seen: now - 10, open_incidents: 0, customer_id: 'c-test', customer_name: 'Test Customer' },
      ];
      const summary = fleetSummary(machines, now);
      expect(summary.sentence).toBe('3 machines. 1 healthy, 1 fixing a problem, 1 not heard from.');
    });

    it('handles attention state in sentence', () => {
      const machines: MachineStatus[] = [
        { id: '1', name: 'Back PC', health: 'attention', last_seen: now - 10, open_incidents: 1, customer_id: 'c-test', customer_name: 'Test Customer' },
      ];
      const summary = fleetSummary(machines, now);
      expect(summary.sentence).toBe('1 machine. 1 needs attention.');
    });

    it('handles multiple machines in groups and plural wording', () => {
      const machines: MachineStatus[] = [
        { id: '1', name: 'Front PC', health: 'healthy', last_seen: now - 10, open_incidents: 0, customer_id: 'c-test', customer_name: 'Test Customer' },
        { id: '2', name: 'Side PC', health: 'healthy', last_seen: now - 10, open_incidents: 0, customer_id: 'c-test', customer_name: 'Test Customer' },
        { id: '3', name: 'Back PC 1', health: 'incident', last_seen: now - 10, open_incidents: 1, customer_id: 'c-test', customer_name: 'Test Customer' },
        { id: '4', name: 'Back PC 2', health: 'incident', last_seen: now - 10, open_incidents: 1, customer_id: 'c-test', customer_name: 'Test Customer' },
        { id: '5', name: 'Kiosk 1', health: 'attention', last_seen: now - 10, open_incidents: 1, customer_id: 'c-test', customer_name: 'Test Customer' },
        { id: '6', name: 'Kiosk 2', health: 'attention', last_seen: now - 10, open_incidents: 1, customer_id: 'c-test', customer_name: 'Test Customer' },
        { id: '7', name: 'Scanner 1', health: 'unreachable', last_seen: now - 10, open_incidents: 0, customer_id: 'c-test', customer_name: 'Test Customer' },
        { id: '8', name: 'Scanner 2', health: 'unreachable', last_seen: now - 10, open_incidents: 0, customer_id: 'c-test', customer_name: 'Test Customer' },
      ];
      const summary = fleetSummary(machines, now);
      expect(summary.sentence).toBe(
        '8 machines. 2 healthy, 2 fixing problems, 2 need attention, 2 not heard from.'
      );
    });
  });
});
