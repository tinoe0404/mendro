import React from 'react';
import { describe, it, expect } from 'vitest';
import { renderHook, waitFor } from '@testing-library/react';
import { SWRConfig } from 'swr';
import { DataProvider } from '@/data/provider';
import type { DataSource } from '@/data/source';
import type {
  Overview,
  Incident,
  Notification,
  Settings,
  MachineStatus,
  IncidentCount,
  RemoteIncidentSummary,
} from '@/lib/types';
import {
  useOverview,
  useIncidents,
  useIncident,
  useAlerts,
  useSettings,
  useMachines,
  useMachine,
  useIncidentCounts,
} from '@/hooks';

const MOCK_OVERVIEW: Overview = {
  machine_name: 'test-pc',
  health: 'healthy',
  connectivity: 'online',
  queued_alerts: 0,
  latest: {
    timestamp: 1700000000,
    cpu_pct: 10,
    ram_pct: 40,
    disk_pct: 60,
    disk_growth_pct_per_min: 0.1,
    net_kbps: 120,
    during_incident: false,
    llm_running: false,
    anomaly_score: 0.05,
  },
  series: [],
  thresholds: { lower: 0.3, upper: 0.7 },
  open_incident_id: null,
  policy_version: '1.0.0',
};

const MOCK_INCIDENT: Incident = {
  id: 'INC-001',
  fault_type: 'disk_temp_files',
  status: 'resolved',
  opened_at: 1700000000,
  closed_at: 1700000300,
  plans: [],
  decisions: [],
  execution: null,
  explanation: 'Cleaned temp files',
  notifications: [],
  audit: [],
};

const MOCK_ALERT: Notification = {
  id: 'ALT-001',
  channel: 'email',
  status: 'sent',
  attempts: 1,
  next_retry_at: null,
  message: 'Temp files cleaned',
  created_at: 1700000000,
  sent_at: 1700000010,
};

const MOCK_SETTINGS: Settings = {
  thresholds: {
    disk_pct: 85,
    ram_pct: 90,
    cpu_pct: 95,
    disk_growth_pct_per_min: 5,
  },
  channels: {
    whatsapp: { enabled: true, recipient: '+1234567890' },
    email: { enabled: true, recipient: 'owner@shop.com' },
  },
  demo_mode: true,
  policy: {
    version: '1.0.0',
    actions: [],
    protected_targets: ['/var/lib/postgresql'],
  },
};

const MOCK_MACHINE: MachineStatus = {
  id: 'm-01',
  name: 'Front Register',
  health: 'healthy',
  last_seen: 1700000000,
  open_incidents: 0,
  customer_id: 'c-ndlovu',
  customer_name: 'Ndlovu Pharmacy',
};

const MOCK_COUNT: IncidentCount = {
  week_start: '2026-11-01',
  fault_type: 'disk_temp_files',
  count: 3,
  customer_id: 'c-ndlovu',
  machine_id: 'm-01',
};

class StubSource implements DataSource {
  async getOverview(): Promise<Overview> {
    return MOCK_OVERVIEW;
  }
  async listIncidents(): Promise<Incident[]> {
    return [MOCK_INCIDENT];
  }
  async getIncident(id: string): Promise<Incident | null> {
    return id === 'INC-001' ? MOCK_INCIDENT : null;
  }
  async listAlerts(): Promise<Notification[]> {
    return [MOCK_ALERT];
  }
  async getSettings(): Promise<Settings> {
    return MOCK_SETTINGS;
  }
  async updateSettings(patch: Partial<Settings>): Promise<Settings> {
    return { ...MOCK_SETTINGS, ...patch };
  }
  async injectScenario(): Promise<void> {}
  async setOffline(): Promise<void> {}
  async resetDemo(): Promise<void> {}
  async listMachines(): Promise<MachineStatus[]> {
    return [MOCK_MACHINE];
  }
  async getMachine(
    id: string
  ): Promise<{ machine: MachineStatus; recent: RemoteIncidentSummary[] } | null> {
    return id === 'm-01' ? { machine: MOCK_MACHINE, recent: [] } : null;
  }
  async getIncidentCounts(): Promise<IncidentCount[]> {
    return [MOCK_COUNT];
  }
}

function createWrapper(source: DataSource) {
  return function Wrapper({ children }: { children: React.ReactNode }) {
    return (
      <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
        <DataProvider source={source}>{children}</DataProvider>
      </SWRConfig>
    );
  };
}

describe('SWR Data Hooks with StubSource', () => {
  const stub = new StubSource();
  const wrapper = createWrapper(stub);

  it('useOverview fetches overview data', async () => {
    const { result } = renderHook(() => useOverview(), { wrapper });
    expect(result.current.isLoading).toBe(true);
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(result.current.data?.machine_name).toBe('test-pc');
  });

  it('useIncidents fetches incident list', async () => {
    const { result } = renderHook(() => useIncidents(), { wrapper });
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(result.current.data?.length).toBe(1);
    expect(result.current.data?.[0].id).toBe('INC-001');
  });

  it('useIncident fetches single incident by id', async () => {
    const { result } = renderHook(() => useIncident('INC-001'), { wrapper });
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(result.current.data?.fault_type).toBe('disk_temp_files');
  });

  it('useAlerts fetches notifications', async () => {
    const { result } = renderHook(() => useAlerts(), { wrapper });
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(result.current.data?.[0].id).toBe('ALT-001');
  });

  it('useSettings fetches settings', async () => {
    const { result } = renderHook(() => useSettings(), { wrapper });
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(result.current.data?.demo_mode).toBe(true);
  });

  it('useMachines fetches machine statuses', async () => {
    const { result } = renderHook(() => useMachines(), { wrapper });
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(result.current.data?.[0].name).toBe('Front Register');
  });

  it('useMachine fetches machine detail by id', async () => {
    const { result } = renderHook(() => useMachine('m-01'), { wrapper });
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(result.current.data?.machine.id).toBe('m-01');
  });

  it('useIncidentCounts fetches counts array', async () => {
    const { result } = renderHook(() => useIncidentCounts(), { wrapper });
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(result.current.data?.[0].count).toBe(3);
  });
});

