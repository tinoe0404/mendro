import { DataSource, DataError, IncidentFilter } from '../source';
import type {
  Overview,
  Incident,
  Notification,
  Settings,
  ScenarioId,
  MachineStatus,
  RemoteIncidentSummary,
  IncidentCount,
} from '@/lib/types';

export class LocalAgentSource implements DataSource {
  async getOverview(): Promise<Overview> {
    throw new DataError('not_implemented', 'LocalAgentSource.getOverview is not implemented yet.');
  }

  async listIncidents(_filter?: IncidentFilter): Promise<Incident[]> {
    throw new DataError('not_implemented', 'LocalAgentSource.listIncidents is not implemented yet.');
  }

  async getIncident(_id: string): Promise<Incident | null> {
    throw new DataError('not_implemented', 'LocalAgentSource.getIncident is not implemented yet.');
  }

  async listAlerts(): Promise<Notification[]> {
    throw new DataError('not_implemented', 'LocalAgentSource.listAlerts is not implemented yet.');
  }

  async getSettings(): Promise<Settings> {
    throw new DataError('not_implemented', 'LocalAgentSource.getSettings is not implemented yet.');
  }

  async updateSettings(_patch: Partial<Settings>): Promise<Settings> {
    throw new DataError('not_implemented', 'LocalAgentSource.updateSettings is not implemented yet.');
  }

  async injectScenario(_id: ScenarioId): Promise<void> {
    throw new DataError('not_implemented', 'LocalAgentSource.injectScenario is not implemented yet.');
  }

  async setOffline(_offline: boolean): Promise<void> {
    throw new DataError('not_implemented', 'LocalAgentSource.setOffline is not implemented yet.');
  }

  async resetDemo(): Promise<void> {
    throw new DataError('not_implemented', 'LocalAgentSource.resetDemo is not implemented yet.');
  }

  async listMachines(): Promise<MachineStatus[]> {
    throw new DataError('not_implemented', 'LocalAgentSource.listMachines is not implemented yet.');
  }

  async getMachine(
    _id: string
  ): Promise<{ machine: MachineStatus; recent: RemoteIncidentSummary[] } | null> {
    throw new DataError('not_implemented', 'LocalAgentSource.getMachine is not implemented yet.');
  }

  async getIncidentCounts(): Promise<IncidentCount[]> {
    throw new DataError('not_implemented', 'LocalAgentSource.getIncidentCounts is not implemented yet.');
  }
}

