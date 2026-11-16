import { FAULT_TYPE_NAMES } from '@/lib/names';
import type {
  DataSource,
  IncidentFilter,
} from '@/data/source';
import { DataError } from '@/data/source';
import type {
  FaultType,
  Incident,
  IncidentCount,
  MachineStatus,
  Notification,
  Overview,
  RemoteIncidentSummary,
  ScenarioId,
  Settings,
} from '@/lib/types';
import type { Clock } from '@/lib/clock';
import { SystemClock } from '@/lib/clock';
import { generateMockHistory } from './history';
import { generateMockOverview } from './overview';
import { MOCK_SETTINGS } from './settings';
import {
  generateIncidentCounts,
  getMachineDetail,
  getMockMachines,
} from './remote';

export interface MockSourceOptions {
  seed?: number;
  clock?: Clock;
  stopAtFirstFail?: boolean;
}

export class MockSource implements DataSource {
  private readonly clock: Clock;
  private readonly seed: number;
  private readonly incidents: Incident[];
  private settings: Settings;
  private isOffline: boolean = false;

  constructor(options: MockSourceOptions = {}) {
    this.seed = options.seed ?? 42;
    this.clock = options.clock ?? new SystemClock();
    this.settings = JSON.parse(JSON.stringify(MOCK_SETTINGS));
    this.incidents = generateMockHistory({
      seed: this.seed,
      clock: this.clock,
      stopAtFirstFail: options.stopAtFirstFail ?? false,
    });
  }

  async getOverview(): Promise<Overview> {
    const overview = generateMockOverview(this.clock.now(), this.seed);
    if (this.isOffline) {
      overview.connectivity = 'offline';
      overview.health = 'attention';
    }
    return overview;
  }

  async listIncidents(filter?: IncidentFilter): Promise<Incident[]> {
    let result = [...this.incidents];

    if (filter) {
      if (filter.status) {
        result = result.filter((inc) => inc.status === filter.status);
      }
      if (filter.fault_type) {
        result = result.filter((inc) => inc.fault_type === filter.fault_type);
      }
      if (filter.q) {
        const query = filter.q.trim().toLowerCase();
        result = result.filter((inc) => {
          if (inc.id.toLowerCase().includes(query)) return true;
          if (inc.fault_type.toLowerCase().includes(query)) return true;

          const plainName = FAULT_TYPE_NAMES[inc.fault_type]?.name?.toLowerCase() || '';
          if (plainName.includes(query)) return true;

          const hasTarget = inc.plans.some((p) =>
            p.target.toLowerCase().includes(query)
          );
          if (hasTarget) return true;

          if (inc.explanation && inc.explanation.toLowerCase().includes(query)) {
            return true;
          }

          return false;
        });
      }
    }

    // Newest first (descending opened_at)
    result.sort((a, b) => b.opened_at - a.opened_at);
    return result;
  }

  async getIncident(id: string): Promise<Incident | null> {
    const found = this.incidents.find((inc) => inc.id === id);
    return found ? JSON.parse(JSON.stringify(found)) : null;
  }

  async listAlerts(): Promise<Notification[]> {
    const alerts = this.incidents.flatMap((inc) => inc.notifications);
    alerts.sort((a, b) => (b.created_at || 0) - (a.created_at || 0));
    return alerts;
  }

  async getSettings(): Promise<Settings> {
    return JSON.parse(JSON.stringify(this.settings));
  }

  async updateSettings(patch: Partial<Settings>): Promise<Settings> {
    this.settings = {
      ...this.settings,
      ...patch,
      thresholds: {
        ...this.settings.thresholds,
        ...(patch.thresholds || {}),
      },
      channels: {
        ...this.settings.channels,
        ...(patch.channels || {}),
      },
      policy: {
        ...this.settings.policy,
        ...(patch.policy || {}),
      },
    };
    return JSON.parse(JSON.stringify(this.settings));
  }

  async injectScenario(_id: ScenarioId): Promise<void> {
    throw new DataError(
      'not_implemented',
      'MockSource scenario injection will be implemented in Task 5'
    );
  }

  async setOffline(offline: boolean): Promise<void> {
    this.isOffline = offline;
  }

  async listMachines(): Promise<MachineStatus[]> {
    return getMockMachines(this.clock.now());
  }

  async getMachine(
    id: string
  ): Promise<{ machine: MachineStatus; recent: RemoteIncidentSummary[] } | null> {
    return getMachineDetail(id, this.incidents, this.clock.now());
  }

  async getIncidentCounts(): Promise<IncidentCount[]> {
    return generateIncidentCounts(this.incidents, this.clock.now());
  }
}
