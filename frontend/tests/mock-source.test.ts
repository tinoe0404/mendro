import { describe, it, expect, beforeEach, vi } from 'vitest';
import { MockSource } from '@/data/mock/MockSource';
import { FakeClock } from '@/lib/clock';
import { DataError } from '@/data/source';
import { createDefaultSource } from '@/data/provider';

describe('MockSource implementation', () => {
  const clock = new FakeClock(1700000000);
  const source = new MockSource({ seed: 42, clock });

  it('getOverview returns static overview with valid thresholds and series', async () => {
    const overview = await source.getOverview();
    expect(overview.machine_name).toBe('Front counter PC');
    expect(overview.health).toBe('healthy');
    expect(overview.connectivity).toBe('online');
    expect(overview.series.length).toBe(240); // 2 hours every 30 seconds
    expect(overview.thresholds.lower).toBe(0.3);
    expect(overview.thresholds.upper).toBe(0.7);
  });

  describe('listIncidents with filters and sorting', () => {
    it('returns all 30 incidents sorted newest first', async () => {
      const incidents = await source.listIncidents();
      expect(incidents.length).toBe(30);

      for (let i = 1; i < incidents.length; i++) {
        expect(incidents[i - 1].opened_at).toBeGreaterThan(incidents[i].opened_at);
      }
    });

    it('filters by status', async () => {
      const resolved = await source.listIncidents({ status: 'resolved' });
      expect(resolved.length).toBe(24); // 20 attempt1 + 4 attempt2
      for (const inc of resolved) {
        expect(inc.status).toBe('resolved');
      }

      const deferred = await source.listIncidents({ status: 'deferred' });
      expect(deferred.length).toBe(2);
      for (const inc of deferred) {
        expect(inc.status).toBe('deferred');
      }
    });

    it('filters by fault_type', async () => {
      const tempFiles = await source.listIncidents({ fault_type: 'disk_temp_files' });
      expect(tempFiles.length).toBe(8);
      for (const inc of tempFiles) {
        expect(inc.fault_type).toBe('disk_temp_files');
      }
    });

    it('filters by search query q matching id, plain fault name, and target', async () => {
      // Search by ID
      const byId = await source.listIncidents({ q: 'INC-0005' });
      expect(byId.length).toBe(1);
      expect(byId[0].id).toBe('INC-0005');

      // Search by plain fault name keyword (e.g. "memory")
      const byFaultName = await source.listIncidents({ q: 'memory' });
      expect(byFaultName.length).toBe(6);

      // Search by target keyword
      const byTarget = await source.listIncidents({ q: 'logs' });
      expect(byTarget.length).toBeGreaterThan(0);
    });
  });

  it('getIncident returns incident by id or null if not found', async () => {
    const inc = await source.getIncident('INC-0001');
    expect(inc).not.toBeNull();
    expect(inc?.id).toBe('INC-0001');

    const notFound = await source.getIncident('INC-9999');
    expect(notFound).toBeNull();
  });

  it('listAlerts returns all notifications', async () => {
    const alerts = await source.listAlerts();
    expect(alerts.length).toBe(56);
  });

  it('getSettings and updateSettings patch correctly', async () => {
    const settings = await source.getSettings();
    expect(settings.demo_mode).toBe(false);

    const updated = await source.updateSettings({ demo_mode: true });
    expect(updated.demo_mode).toBe(true);

    const fetchedAgain = await source.getSettings();
    expect(fetchedAgain.demo_mode).toBe(true);
  });

  it('setOffline toggles offline state without throwing', async () => {
    await expect(source.setOffline(true)).resolves.not.toThrow();
    await expect(source.setOffline(false)).resolves.not.toThrow();
  });

  it('injectScenario and resetDemo resolve successfully in Task 5', async () => {
    await expect(source.injectScenario('S1')).resolves.not.toThrow();
    await expect(source.resetDemo()).resolves.not.toThrow();
  });

  describe('Remote data methods', () => {
    beforeEach(() => {
      vi.stubEnv('NEXT_PUBLIC_MENDRO_VIEW', 'remote');
    });

    it('listMachines returns 3 machines with specified health states', async () => {
      const machines = await source.listMachines();
      expect(machines.length).toBe(3);

      const healths = machines.map((m) => m.health).sort();
      expect(healths).toEqual(['attention', 'healthy', 'unreachable'].sort());

      const unreachable = machines.find((m) => m.health === 'unreachable');
      expect(unreachable).toBeDefined();
      expect(clock.now() - unreachable!.last_seen).toBeGreaterThanOrEqual(3 * 3600);
    });

    it('getMachine returns machine and recent incident summaries', async () => {
      const detail = await source.getMachine('m-01');
      expect(detail).not.toBeNull();
      expect(detail?.machine.id).toBe('m-01');
      expect(detail?.recent.length).toBeGreaterThan(0);

      const notFound = await source.getMachine('m-unknown');
      expect(notFound).toBeNull();
    });

    it('getIncidentCounts returns 12 weeks of counts by fault type', async () => {
      const counts = await source.getIncidentCounts();
      // 3 machines * 12 weeks * 6 fault types = 216 entries for Ndlovu Pharmacy
      expect(counts.length).toBe(216);
    });
  });

  describe('Provider default factory with mock source', () => {
    it('returns MockSource instance when NEXT_PUBLIC_DATA_SOURCE is mock', () => {
      const defaultSource = createDefaultSource('mock', 'local');
      expect(defaultSource).toBeInstanceOf(MockSource);
    });
  });
});
