import { describe, it, expect } from 'vitest';
import {
  groupByCustomer,
  customerState,
  customerSummary,
  windowTotalFor,
  mostCommonFor,
} from '@/lib/admin';
import type { MachineStatus, IncidentCount } from '@/lib/types';

describe('Admin pure functions (src/lib/admin.ts)', () => {
  const now = 1700000000;

  const mockMachines: MachineStatus[] = [
    {
      id: 'm-01',
      name: 'Front counter PC',
      health: 'healthy',
      last_seen: now - 15,
      open_incidents: 0,
      customer_id: 'c-ndlovu',
      customer_name: 'Ndlovu Pharmacy',
    },
    {
      id: 'm-02',
      name: 'Back office workstation',
      health: 'attention',
      last_seen: now - 45,
      open_incidents: 1,
      customer_id: 'c-ndlovu',
      customer_name: 'Ndlovu Pharmacy',
    },
    {
      id: 'm-03',
      name: 'Inventory scanner terminal',
      health: 'unreachable',
      last_seen: now - 4 * 3600,
      open_incidents: 0,
      customer_id: 'c-ndlovu',
      customer_name: 'Ndlovu Pharmacy',
    },
    {
      id: 'm-04',
      name: 'Till 1',
      health: 'healthy',
      last_seen: now - 30,
      open_incidents: 0,
      customer_id: 'c-chikwanha',
      customer_name: 'Chikwanha Hardware',
    },
    {
      id: 'm-05',
      name: 'Back office',
      health: 'unreachable',
      last_seen: now - 5 * 3600,
      open_incidents: 0,
      customer_id: 'c-chikwanha',
      customer_name: 'Chikwanha Hardware',
    },
    {
      id: 'm-06',
      name: 'Reception PC',
      health: 'healthy',
      last_seen: now - 60,
      open_incidents: 0,
      customer_id: 'c-moyo',
      customer_name: 'Moyo Clinic',
    },
    {
      id: 'm-07',
      name: 'Records PC',
      health: 'incident',
      last_seen: now - 20,
      open_incidents: 1,
      customer_id: 'c-moyo',
      customer_name: 'Moyo Clinic',
    },
  ];

  const mockCounts: IncidentCount[] = [
    {
      week_start: '2023-11-13',
      fault_type: 'disk_temp_files',
      count: 3,
      customer_id: 'c-ndlovu',
      machine_id: 'm-01',
    },
    {
      week_start: '2023-11-13',
      fault_type: 'memory_leak',
      count: 2,
      customer_id: 'c-ndlovu',
      machine_id: 'm-02',
    },
    {
      week_start: '2023-11-06',
      fault_type: 'disk_temp_files',
      count: 5,
      customer_id: 'c-ndlovu',
      machine_id: 'm-01',
    },
    {
      week_start: '2023-11-13',
      fault_type: 'service_down',
      count: 4,
      customer_id: 'c-chikwanha',
      machine_id: 'm-04',
    },
  ];

  describe('groupByCustomer', () => {
    it('groups machines by customer_id and customer_name', () => {
      const groups = groupByCustomer(mockMachines);
      expect(groups).toHaveLength(3);

      const ndlovu = groups.find((g) => g.customer_id === 'c-ndlovu');
      expect(ndlovu).toBeDefined();
      expect(ndlovu?.customer_name).toBe('Ndlovu Pharmacy');
      expect(ndlovu?.machines).toHaveLength(3);

      const chikwanha = groups.find((g) => g.customer_id === 'c-chikwanha');
      expect(chikwanha).toBeDefined();
      expect(chikwanha?.machines).toHaveLength(2);

      const moyo = groups.find((g) => g.customer_id === 'c-moyo');
      expect(moyo).toBeDefined();
      expect(moyo?.machines).toHaveLength(2);
    });

    it('returns empty array when input is empty', () => {
      expect(groupByCustomer([])).toEqual([]);
    });
  });

  describe('customerState', () => {
    it('ranks attention above incident, unreachable, and healthy', () => {
      // Ndlovu has attention (m-02), unreachable (m-03), healthy (m-01)
      const ndlovuMachines = mockMachines.filter((m) => m.customer_id === 'c-ndlovu');
      expect(customerState(ndlovuMachines, now)).toBe('attention');
    });

    it('ranks incident above unreachable and healthy', () => {
      // Moyo has incident (m-07), healthy (m-06)
      const moyoMachines = mockMachines.filter((m) => m.customer_id === 'c-moyo');
      expect(customerState(moyoMachines, now)).toBe('incident');
    });

    it('ranks unreachable above healthy', () => {
      // Chikwanha has healthy (m-04), unreachable (m-05)
      const chikwanhaMachines = mockMachines.filter((m) => m.customer_id === 'c-chikwanha');
      expect(customerState(chikwanhaMachines, now)).toBe('unreachable');
    });

    it('returns healthy when all machines are healthy', () => {
      const healthyOnly: MachineStatus[] = [mockMachines[0], mockMachines[3], mockMachines[5]];
      expect(customerState(healthyOnly, now)).toBe('healthy');
    });

    it('considers silent machines stale and marks them unreachable', () => {
      const silentMachine: MachineStatus = {
        id: 'm-silent',
        name: 'Silent Till',
        health: 'healthy',
        last_seen: now - 20 * 60, // 20 mins ago (> 15m)
        open_incidents: 0,
        customer_id: 'c-test',
        customer_name: 'Test Customer',
      };
      expect(customerState([silentMachine], now)).toBe('unreachable');
    });
  });

  describe('customerSummary', () => {
    it('produces a plain summary sentence for a customer machines', () => {
      const ndlovuMachines = mockMachines.filter((m) => m.customer_id === 'c-ndlovu');
      const summary = customerSummary(ndlovuMachines, now);
      expect(summary).toContain('3 machines.');
      expect(summary).toContain('1 healthy');
      expect(summary).toContain('1 needs attention');
      expect(summary).toContain('1 not heard from');
    });
  });

  describe('windowTotalFor', () => {
    it('computes total incidents for a specific customer in window', () => {
      // c-ndlovu: 3 + 2 (week 2023-11-13) + 5 (week 2023-11-06) = 10 total, 5 in week 1
      const totalNdlovu1 = windowTotalFor(mockCounts, 'c-ndlovu', 1);
      expect(totalNdlovu1).toBe(5);

      const totalNdlovu4 = windowTotalFor(mockCounts, 'c-ndlovu', 4);
      expect(totalNdlovu4).toBe(10);

      // c-chikwanha: 4 in week 1
      const totalChikwanha = windowTotalFor(mockCounts, 'c-chikwanha', 1);
      expect(totalChikwanha).toBe(4);

      // c-moyo: 0
      const totalMoyo = windowTotalFor(mockCounts, 'c-moyo', 4);
      expect(totalMoyo).toBe(0);
    });
  });

  describe('mostCommonFor', () => {
    it('identifies the most common problem for a specific customer', () => {
      const mostNdlovu = mostCommonFor(mockCounts, 'c-ndlovu');
      expect(mostNdlovu).toEqual({
        fault: 'disk_temp_files',
        count: 8, // 3 + 5
      });

      const mostChikwanha = mostCommonFor(mockCounts, 'c-chikwanha');
      expect(mostChikwanha).toEqual({
        fault: 'service_down',
        count: 4,
      });

      const mostMoyo = mostCommonFor(mockCounts, 'c-moyo');
      expect(mostMoyo).toBeNull();
    });
  });
});
