import { describe, it, expect, vi } from 'vitest';
import {
  totalsByWeek,
  totalsByFault,
  windowTotal,
  mostCommon,
  toCsv,
} from '@/lib/counts';
import { downloadText } from '@/lib/download';
import type { IncidentCount } from '@/lib/types';

describe('counts logic', () => {
  const sampleData: IncidentCount[] = [
    { week_start: '2023-11-06', fault_type: 'disk_temp_files', count: 3, customer_id: 'c-1', machine_id: 'm-1' },
    { week_start: '2023-11-06', fault_type: 'memory_leak', count: 2, customer_id: 'c-1', machine_id: 'm-1' },
    { week_start: '2023-10-30', fault_type: 'disk_temp_files', count: 1, customer_id: 'c-1', machine_id: 'm-1' },
    { week_start: '2023-10-30', fault_type: 'service_down', count: 4, customer_id: 'c-1', machine_id: 'm-1' },
    { week_start: '2023-11-13', fault_type: 'config_error', count: 5, customer_id: 'c-1', machine_id: 'm-1' },
  ];

  describe('totalsByWeek', () => {
    it('returns empty array on empty data', () => {
      expect(totalsByWeek([])).toEqual([]);
    });

    it('sums counts across faults per week, sorted oldest to newest', () => {
      const result = totalsByWeek(sampleData);
      expect(result).toEqual([
        { week: '2023-10-30', count: 5 }, // 1 + 4
        { week: '2023-11-06', count: 5 }, // 3 + 2
        { week: '2023-11-13', count: 5 }, // 5
      ]);
    });
  });

  describe('totalsByFault', () => {
    it('returns empty array on empty data', () => {
      expect(totalsByFault([])).toEqual([]);
    });

    it('sums counts across all weeks per fault, sorted highest to lowest, stable', () => {
      const result = totalsByFault(sampleData);
      expect(result).toEqual([
        { fault: 'config_error', count: 5 },
        { fault: 'disk_temp_files', count: 4 }, // 3 + 1
        { fault: 'service_down', count: 4 },
        { fault: 'memory_leak', count: 2 },
      ]);
    });
  });

  describe('windowTotal', () => {
    it('returns 0 for empty data or zero weeks', () => {
      expect(windowTotal([], 12)).toBe(0);
      expect(windowTotal(sampleData, 0)).toBe(0);
      expect(windowTotal(sampleData, -1)).toBe(0);
    });

    it('sums counts in the last N weeks', () => {
      // Last 1 week: 2023-11-13 only -> 5
      expect(windowTotal(sampleData, 1)).toBe(5);
      // Last 2 weeks: 2023-11-06 and 2023-11-13 -> 5 + 5 = 10
      expect(windowTotal(sampleData, 2)).toBe(10);
      // Last 3 weeks: all -> 15
      expect(windowTotal(sampleData, 3)).toBe(15);
      // More than available weeks -> all (15)
      expect(windowTotal(sampleData, 12)).toBe(15);
    });
  });

  describe('mostCommon', () => {
    it('returns null on empty data or zero weeks', () => {
      expect(mostCommon([], 12)).toBeNull();
      expect(mostCommon(sampleData, 0)).toBeNull();
    });

    it('returns null when all counts in the window are zero', () => {
      const zeroData: IncidentCount[] = [
        { week_start: '2023-11-06', fault_type: 'disk_temp_files', count: 0, customer_id: 'c-1', machine_id: 'm-1' },
        { week_start: '2023-11-06', fault_type: 'memory_leak', count: 0, customer_id: 'c-1', machine_id: 'm-1' },
      ];
      expect(mostCommon(zeroData, 2)).toBeNull();
    });

    it('returns the fault with the highest total in the window', () => {
      // Last 1 week (2023-11-13): config_error (5)
      expect(mostCommon(sampleData, 1)).toEqual({
        fault: 'config_error',
        count: 5,
      });

      // Window covering oldest 2 weeks (2023-10-30 to 2023-11-06)
      const subset = sampleData.slice(0, 4);
      // disk_temp_files: 3 + 1 = 4, service_down: 4, memory_leak: 2
      const top = mostCommon(subset, 2);
      expect(top).not.toBeNull();
      expect(top?.count).toBe(4);
    });
  });

  describe('toCsv', () => {
    it('returns header only on empty data', () => {
      expect(toCsv([])).toBe('Week,Fault,Count\n');
    });

    it('formats CSV with header, sorted week asc then fault asc', () => {
      const csv = toCsv(sampleData);
      const lines = csv.trim().split('\n');
      expect(lines[0]).toBe('Week,Fault,Count');
      expect(lines).toEqual([
        'Week,Fault,Count',
        '2023-10-30,disk_temp_files,1',
        '2023-10-30,service_down,4',
        '2023-11-06,disk_temp_files,3',
        '2023-11-06,memory_leak,2',
        '2023-11-13,config_error,5',
      ]);
    });

    it('escapes fault names containing commas or quotes', () => {
      const dataWithSpecial: IncidentCount[] = [
        { week_start: '2023-11-01', fault_type: 'custom,fault' as any, count: 2, customer_id: 'c-1', machine_id: 'm-1' },
        { week_start: '2023-11-01', fault_type: 'quoted"fault' as any, count: 3, customer_id: 'c-1', machine_id: 'm-1' },
      ];
      const csv = toCsv(dataWithSpecial);
      expect(csv).toContain('"custom,fault"');
      expect(csv).toContain('"quoted""fault"');
    });
  });

  describe('downloadText', () => {
    it('creates a Blob, object URL, clicks anchor, and cleans up', () => {
      const appendChildSpy = vi.spyOn(document.body, 'appendChild');
      const removeChildSpy = vi.spyOn(document.body, 'removeChild');
      const clickMock = vi.fn();

      const origCreateElement = document.createElement.bind(document);
      vi.spyOn(document, 'createElement').mockImplementation((tagName: string) => {
        const el = origCreateElement(tagName);
        if (tagName === 'a') {
          el.click = clickMock;
        }
        return el;
      });

      const createObjectURLMock = vi.fn().mockReturnValue('blob:http://localhost/test-id');
      const revokeObjectURLMock = vi.fn();
      global.URL.createObjectURL = createObjectURLMock;
      global.URL.revokeObjectURL = revokeObjectURLMock;

      downloadText('test.csv', 'Col1,Col2\nVal1,Val2\n');

      expect(createObjectURLMock).toHaveBeenCalledTimes(1);
      expect(appendChildSpy).toHaveBeenCalledTimes(1);
      expect(clickMock).toHaveBeenCalledTimes(1);
      expect(removeChildSpy).toHaveBeenCalledTimes(1);
      expect(revokeObjectURLMock).toHaveBeenCalledWith('blob:http://localhost/test-id');
    });
  });
});
