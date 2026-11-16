import type {
  Overview,
  Incident,
  IncidentStatus,
  FaultType,
  Notification,
  Settings,
  ScenarioId,
  MachineStatus,
  RemoteIncidentSummary,
  IncidentCount,
} from '@/lib/types';

export type DataErrorKind = 'not_implemented' | 'network' | 'not_found' | 'invalid';

export class DataError extends Error {
  readonly kind: DataErrorKind;

  constructor(kind: DataErrorKind, message: string) {
    super(message);
    this.name = 'DataError';
    this.kind = kind;
  }
}

export interface IncidentFilter {
  status?: IncidentStatus;
  fault_type?: FaultType;
  q?: string;
}

export interface DataSource {
  getOverview(): Promise<Overview>;
  listIncidents(filter?: IncidentFilter): Promise<Incident[]>;
  getIncident(id: string): Promise<Incident | null>;
  listAlerts(): Promise<Notification[]>;
  getSettings(): Promise<Settings>;
  updateSettings(patch: Partial<Settings>): Promise<Settings>;

  // demo only
  injectScenario(id: ScenarioId): Promise<void>;
  setOffline(offline: boolean): Promise<void>;
  resetDemo(): Promise<void>;

  // remote only
  listMachines(): Promise<MachineStatus[]>;
  getMachine(
    id: string
  ): Promise<{ machine: MachineStatus; recent: RemoteIncidentSummary[] } | null>;
  getIncidentCounts(): Promise<IncidentCount[]>;
}

