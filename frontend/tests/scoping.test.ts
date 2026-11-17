import { describe, it, expect, beforeEach } from 'vitest';
import { MockSource } from '@/data/mock/MockSource';
import { FakeClock } from '@/lib/clock';
import type { Account } from '@/lib/types';

describe('Scoping in MockSource via session provider', () => {
  let clock: FakeClock;

  const ownerNdlovu: Account = {
    id: 'o-1',
    name: 'Ndlovu Pharmacy',
    role: 'owner',
    customer_id: 'c-ndlovu',
  };

  const ownerChikwanha: Account = {
    id: 'o-2',
    name: 'Chikwanha Hardware',
    role: 'owner',
    customer_id: 'c-chikwanha',
  };

  const adminAccount: Account = {
    id: 'a-1',
    name: 'Provider admin',
    role: 'admin',
    customer_id: null,
  };

  beforeEach(() => {
    clock = new FakeClock(1700000000);
  });

  describe('listMachines', () => {
    it('returns empty list when not signed in (null account)', async () => {
      const source = new MockSource({ clock, sessionProvider: () => null });
      const machines = await source.listMachines();
      expect(machines).toEqual([]);
    });

    it('returns only own customer machines for owner', async () => {
      const sourceNdlovu = new MockSource({ clock, sessionProvider: () => ownerNdlovu });
      const machinesNdlovu = await sourceNdlovu.listMachines();
      expect(machinesNdlovu).toHaveLength(3);
      for (const m of machinesNdlovu) {
        expect(m.customer_id).toBe('c-ndlovu');
      }

      const sourceChikwanha = new MockSource({ clock, sessionProvider: () => ownerChikwanha });
      const machinesChikwanha = await sourceChikwanha.listMachines();
      expect(machinesChikwanha).toHaveLength(2);
      for (const m of machinesChikwanha) {
        expect(m.customer_id).toBe('c-chikwanha');
      }
    });

    it('returns all machines across all customers for admin', async () => {
      const sourceAdmin = new MockSource({ clock, sessionProvider: () => adminAccount });
      const machines = await sourceAdmin.listMachines();
      expect(machines).toHaveLength(7);
      const customerIds = new Set(machines.map((m) => m.customer_id));
      expect(customerIds).toEqual(new Set(['c-ndlovu', 'c-chikwanha', 'c-moyo']));
    });
  });

  describe('getMachine', () => {
    it('returns null for an owner asking about another customer machine (no leakage)', async () => {
      const source = new MockSource({ clock, sessionProvider: () => ownerNdlovu });

      // m-04 belongs to Chikwanha Hardware
      const result = await source.getMachine('m-04');
      expect(result).toBeNull();
    });

    it('returns machine with recent incident summaries for own machine', async () => {
      const source = new MockSource({ clock, sessionProvider: () => ownerNdlovu });

      // m-01 belongs to Ndlovu Pharmacy
      const result = await source.getMachine('m-01');
      expect(result).not.toBeNull();
      expect(result?.machine.id).toBe('m-01');
      expect(result?.recent.length).toBeGreaterThan(0);
    });

    it('returns machine with empty recent summaries for admin (never receives summaries)', async () => {
      const source = new MockSource({ clock, sessionProvider: () => adminAccount });

      const result = await source.getMachine('m-01');
      expect(result).not.toBeNull();
      expect(result?.machine.id).toBe('m-01');
      expect(result?.recent).toEqual([]); // privacy requirement
    });

    it('returns null for nonexistent machine', async () => {
      const source = new MockSource({ clock, sessionProvider: () => adminAccount });
      expect(await source.getMachine('m-nonexistent')).toBeNull();
    });
  });

  describe('getIncidentCounts', () => {
    it('returns empty list when not signed in', async () => {
      const source = new MockSource({ clock, sessionProvider: () => null });
      const counts = await source.getIncidentCounts();
      expect(counts).toEqual([]);
    });

    it('returns only owner customer rows for owner', async () => {
      const source = new MockSource({ clock, sessionProvider: () => ownerNdlovu });
      const counts = await source.getIncidentCounts();
      expect(counts.length).toBeGreaterThan(0);
      for (const row of counts) {
        expect(row.customer_id).toBe('c-ndlovu');
      }
    });

    it('returns all rows across all customers for admin', async () => {
      const source = new MockSource({ clock, sessionProvider: () => adminAccount });
      const counts = await source.getIncidentCounts();
      const customerIds = new Set(counts.map((r) => r.customer_id));
      expect(customerIds).toEqual(new Set(['c-ndlovu', 'c-chikwanha', 'c-moyo']));
    });
  });
});
