import { FAULT_TYPE_NAMES } from '@/lib/names';
import {
  type DataSource,
  type IncidentFilter,
  DataError,
} from '@/data/source';
import { maskRecipient } from '@/lib/settingsValidation';
import type {
  Account,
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
import type { Driver } from './driver';
import { IntervalDriver } from './driver';
import { ScenarioPlayer } from './player';
import { buildScenarioDefinition } from './scenarios';

export interface MockSourceOptions {
  seed?: number;
  clock?: Clock;
  driver?: Driver;
  speedMultiplier?: number;
  stopAtFirstFail?: boolean;
  sessionProvider?: () => Account | null;
}

export class MockSource implements DataSource {
  private readonly clock: Clock;
  private readonly seed: number;
  private readonly driver: Driver;
  private readonly player: ScenarioPlayer;
  private readonly historyIncidents: Incident[];
  private readonly sessionProvider?: () => Account | null;
  private liveIncidents: Incident[] = [];
  private liveIncidentCounter: number = 31;
  private overview: Overview;
  private settings: Settings;
  private isOffline: boolean = false;
  private realRecipients = {
    whatsapp: MOCK_SETTINGS.channels.whatsapp.recipient,
    email: MOCK_SETTINGS.channels.email.recipient,
  };

  constructor(options: MockSourceOptions = {}) {
    this.seed = options.seed ?? 42;
    this.clock = options.clock ?? new SystemClock();
    this.driver = options.driver ?? new IntervalDriver(500, this.clock);
    this.sessionProvider = options.sessionProvider;
    this.settings = JSON.parse(JSON.stringify(MOCK_SETTINGS));
    this.overview = generateMockOverview(this.clock.now(), this.seed);

    this.player = new ScenarioPlayer(this.driver, this.clock, {
      speedMultiplier: options.speedMultiplier ?? 1,
      stopAtFirstFail: options.stopAtFirstFail ?? false,
    });

    this.historyIncidents = generateMockHistory({
      seed: this.seed,
      clock: this.clock,
      stopAtFirstFail: options.stopAtFirstFail ?? false,
    });
  }

  async getOverview(): Promise<Overview> {
    this.overview.connectivity = this.isOffline ? 'offline' : 'online';

    // Count queued alerts
    const allNotifs = [...this.liveIncidents, ...this.historyIncidents].flatMap(
      (inc) => inc.notifications
    );
    this.overview.queued_alerts = allNotifs.filter(
      (n) => n.status === 'queued'
    ).length;

    // Check if there is an active open incident
    const active = this.liveIncidents.find(
      (inc) =>
        inc.status !== 'resolved' &&
        inc.status !== 'rolled_back' &&
        inc.status !== 'deferred' &&
        inc.status !== 'cleared'
    );
    this.overview.open_incident_id = active ? active.id : null;

    return JSON.parse(JSON.stringify(this.overview));
  }

  async listIncidents(filter?: IncidentFilter): Promise<Incident[]> {
    let result = [...this.liveIncidents, ...this.historyIncidents];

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

          const plainName =
            FAULT_TYPE_NAMES[inc.fault_type]?.name?.toLowerCase() || '';
          if (plainName.includes(query)) return true;

          const hasTarget = inc.plans.some((p) =>
            p.target.toLowerCase().includes(query)
          );
          if (hasTarget) return true;

          if (
            inc.explanation &&
            inc.explanation.toLowerCase().includes(query)
          ) {
            return true;
          }

          return false;
        });
      }
    }

    // Newest first (descending opened_at)
    result.sort((a, b) => b.opened_at - a.opened_at);
    return JSON.parse(JSON.stringify(result));
  }

  async getIncident(id: string): Promise<Incident | null> {
    const found =
      this.liveIncidents.find((inc) => inc.id === id) ||
      this.historyIncidents.find((inc) => inc.id === id);
    return found ? JSON.parse(JSON.stringify(found)) : null;
  }

  async listAlerts(): Promise<Notification[]> {
    const allIncidents = [...this.liveIncidents, ...this.historyIncidents];
    const alerts = allIncidents.flatMap((inc) => inc.notifications);
    alerts.sort((a, b) => (b.created_at || 0) - (a.created_at || 0));
    return JSON.parse(JSON.stringify(alerts));
  }

  async getSettings(): Promise<Settings> {
    const copy: Settings = JSON.parse(JSON.stringify(this.settings));
    copy.channels.whatsapp.recipient = maskRecipient(
      this.realRecipients.whatsapp,
      'whatsapp'
    );
    copy.channels.email.recipient = maskRecipient(
      this.realRecipients.email,
      'email'
    );
    return copy;
  }

  async updateSettings(patch: Partial<Settings>): Promise<Settings> {
    // 1. Deep-merge thresholds with validation
    if (patch.thresholds) {
      const { disk_pct, ram_pct, cpu_pct, disk_growth_pct_per_min } = patch.thresholds;
      const percentFields = [
        { name: 'disk_pct', val: disk_pct },
        { name: 'ram_pct', val: ram_pct },
        { name: 'cpu_pct', val: cpu_pct },
      ];

      for (const field of percentFields) {
        if (field.val !== undefined) {
          if (
            typeof field.val !== 'number' ||
            !Number.isInteger(field.val) ||
            field.val < 50 ||
            field.val > 99
          ) {
            throw new DataError('invalid', `Invalid threshold for ${field.name}`);
          }
        }
      }

      if (disk_growth_pct_per_min !== undefined) {
        if (
          typeof disk_growth_pct_per_min !== 'number' ||
          disk_growth_pct_per_min < 0.5 ||
          disk_growth_pct_per_min > 20 ||
          Number(disk_growth_pct_per_min.toFixed(1)) !== disk_growth_pct_per_min
        ) {
          throw new DataError('invalid', 'Invalid threshold for disk_growth_pct_per_min');
        }
      }

      this.settings.thresholds = {
        ...this.settings.thresholds,
        ...patch.thresholds,
      };
    }

    // 2. Deep-merge channels preserving real recipient when patch echoes masked form
    if (patch.channels) {
      if (patch.channels.whatsapp) {
        if (patch.channels.whatsapp.enabled !== undefined) {
          this.settings.channels.whatsapp.enabled = patch.channels.whatsapp.enabled;
        }
        if (patch.channels.whatsapp.recipient !== undefined) {
          const currentMasked = maskRecipient(this.realRecipients.whatsapp, 'whatsapp');
          if (patch.channels.whatsapp.recipient !== currentMasked) {
            this.realRecipients.whatsapp = patch.channels.whatsapp.recipient;
          }
        }
      }

      if (patch.channels.email) {
        if (patch.channels.email.enabled !== undefined) {
          this.settings.channels.email.enabled = patch.channels.email.enabled;
        }
        if (patch.channels.email.recipient !== undefined) {
          const currentMasked = maskRecipient(this.realRecipients.email, 'email');
          if (patch.channels.email.recipient !== currentMasked) {
            this.realRecipients.email = patch.channels.email.recipient;
          }
        }
      }
    }

    // 3. Demo mode toggle
    if (patch.demo_mode !== undefined) {
      this.settings.demo_mode = patch.demo_mode;
    }

    // Policy is completely ignored (read-only guarantee)
    return this.getSettings();
  }

  getRealRecipient(channel: 'email' | 'whatsapp'): string {
    return this.realRecipients[channel];
  }

  async injectScenario(id: ScenarioId): Promise<void> {
    if (this.player.isRunning()) {
      this.player.fastForward();
    }

    const idStr = `INC-${String(this.liveIncidentCounter++).padStart(4, '0')}`;
    const scenarioDef = buildScenarioDefinition(id, this.clock.now());

    const liveIncident: Incident = {
      id: idStr,
      fault_type: scenarioDef.fault_type,
      status: 'open',
      opened_at: this.clock.now(),
      closed_at: null,
      plans: [],
      decisions: [],
      execution: null,
      explanation: null,
      notifications: [],
      audit: [],
    };

    this.liveIncidents.unshift(liveIncident);
    this.overview.open_incident_id = liveIncident.id;
    this.overview.health = 'incident';

    this.player.play(scenarioDef, liveIncident, this.overview, this.isOffline);
  }

  async setOffline(offline: boolean): Promise<void> {
    const wasOffline = this.isOffline;
    this.isOffline = offline;
    this.overview.connectivity = offline ? 'offline' : 'online';
    this.player.updateOffline(offline);

    if (wasOffline && !offline) {
      // Reconnected: flush queued notifications in creation order 1.5s apart
      const allIncidents = [...this.liveIncidents, ...this.historyIncidents];
      const queuedNotifs: Notification[] = [];
      for (const inc of allIncidents) {
        for (const notif of inc.notifications) {
          if (notif.status === 'queued') {
            queuedNotifs.push(notif);
          }
        }
      }

      queuedNotifs.sort((a, b) => (a.created_at || 0) - (b.created_at || 0));

      queuedNotifs.forEach((notif, idx) => {
        this.driver.schedule(1500 * (idx + 1), () => {
          notif.status = 'sent';
          notif.sent_at = this.clock.now();
          notif.next_retry_at = null;
          this.overview.queued_alerts = Math.max(0, this.overview.queued_alerts - 1);
        });
      });
    }
  }

  async resetDemo(): Promise<void> {
    this.player.stop();
    this.driver.clear();
    this.liveIncidents = [];
    this.isOffline = false;
    this.overview = generateMockOverview(this.clock.now(), this.seed);
  }

  private getAccount(): Account | null {
    if (this.sessionProvider) {
      return this.sessionProvider();
    }

    try {
      if (typeof window !== 'undefined' && window.sessionStorage) {
        const stored = window.sessionStorage.getItem('mendro.account');
        if (stored) {
          return JSON.parse(stored) as Account;
        }
      }
    } catch {
      // ignore
    }

    const requireLogin = process.env.NEXT_PUBLIC_REQUIRE_LOGIN === 'true';
    if (!requireLogin) {
      const view = process.env.NEXT_PUBLIC_MENDRO_VIEW || 'local';
      const mockRole = process.env.NEXT_PUBLIC_MOCK_ROLE || 'owner';
      if (view === 'remote') {
        if (mockRole === 'admin') {
          return { id: 'a-1', name: 'Provider admin', role: 'admin', customer_id: null };
        }
        return { id: 'o-1', name: 'Ndlovu Pharmacy', role: 'owner', customer_id: 'c-ndlovu' };
      }
      return { id: 'local', name: 'This computer', role: 'owner', customer_id: null };
    }

    return null;
  }

  async listMachines(): Promise<MachineStatus[]> {
    const account = this.getAccount();
    if (!account) return [];

    const allMachines = getMockMachines(this.clock.now());
    if (account.role === 'admin') {
      return allMachines;
    }

    // Owner: return only owner's customer machines
    return allMachines.filter((m) => m.customer_id === account.customer_id);
  }

  async getMachine(
    id: string
  ): Promise<{ machine: MachineStatus; recent: RemoteIncidentSummary[] } | null> {
    const account = this.getAccount();
    if (!account) return null;

    const allIncidents = [...this.liveIncidents, ...this.historyIncidents];
    const detail = getMachineDetail(id, allIncidents, this.clock.now());
    if (!detail) return null;

    if (account.role === 'admin') {
      // Admins never receive incident summaries
      return { machine: detail.machine, recent: [] };
    }

    // Owner: return null if asking about another customer's machine (identical to not found)
    if (detail.machine.customer_id !== account.customer_id) {
      return null;
    }

    return detail;
  }

  async getIncidentCounts(): Promise<IncidentCount[]> {
    const account = this.getAccount();
    if (!account) return [];

    const allIncidents = [...this.liveIncidents, ...this.historyIncidents];
    const allCounts = generateIncidentCounts(allIncidents, this.clock.now(), this.seed);

    if (account.role === 'admin') {
      return allCounts;
    }

    // Owner: return only owner's customer rows
    return allCounts.filter((c) => c.customer_id === account.customer_id);
  }
}
