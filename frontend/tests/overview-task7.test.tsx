import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { IncidentStepper } from '@/components/overview/IncidentStepper';
import { ScoreChart } from '@/components/overview/ScoreChart';
import { RecentIncidents } from '@/components/overview/RecentIncidents';
import { SWRConfig } from 'swr';
import { DataProvider } from '@/data/provider';
import type { Incident, ScoredSample, Overview } from '@/lib/types';
import type { DataSource } from '@/data/source';

function createMockIncident(overrides: Partial<Incident> = {}): Incident {
  return {
    id: 'INC-1001',
    fault_type: 'disk_temp_files',
    status: 'planning',
    opened_at: 1700000000,
    closed_at: null,
    plans: [
      {
        operation: 'clear_temp',
        target: '/tmp',
        parameters: {},
        fault_type: 'disk_temp_files',
        source: 'rule',
        attempt: 1,
      },
    ],
    decisions: [],
    execution: null,
    explanation: 'Temporary files cleaned up.',
    notifications: [],
    audit: [],
    ...overrides,
  };
}

function createSampleSeries(count: number = 25): ScoredSample[] {
  const series: ScoredSample[] = [];
  const baseTime = 1700000000;
  for (let i = 0; i < count; i++) {
    series.push({
      timestamp: baseTime + i * 30,
      cpu_pct: 20 + (i % 10),
      ram_pct: 40 + (i % 5),
      disk_pct: 60 + (i % 8),
      disk_growth_pct_per_min: 0.1,
      net_kbps: 100,
      during_incident: false,
      llm_running: false,
      anomaly_score: Number((0.1 + (i % 10) * 0.08).toFixed(2)),
    });
  }
  return series;
}

describe('IncidentStepper Component', () => {
  it('renders an ordered list with 5 step labels and aria-current on the current step', () => {
    const inc = createMockIncident({ status: 'planning' });
    render(<IncidentStepper incident={inc} />);

    const list = screen.getByRole('list');
    expect(list.tagName.toLowerCase()).toBe('ol');

    expect(screen.getByText('Detected')).toBeInTheDocument();
    expect(screen.getByText('Planned')).toBeInTheDocument();
    expect(screen.getByText('Checked')).toBeInTheDocument();
    expect(screen.getByText('Fixed')).toBeInTheDocument();
    expect(screen.getByText('Explained')).toBeInTheDocument();

    const currentItem = screen.getByRole('listitem', { current: 'step' });
    expect(currentItem).toHaveTextContent('Planned');
  });

  it('renders "Second attempt" badge on Planned when blocked then retried', () => {
    const inc = createMockIncident({
      status: 'planning',
      plans: [
        { operation: 'clear_temp', target: '/tmp', parameters: {}, fault_type: 'disk_temp_files', source: 'rule', attempt: 1 },
        { operation: 'rotate_logs', target: '/logs', parameters: {}, fault_type: 'disk_logs', source: 'rule', attempt: 2 },
      ],
    });
    render(<IncidentStepper incident={inc} />);

    expect(screen.getByText('Second attempt')).toBeInTheDocument();
    const currentItem = screen.getByRole('listitem', { current: 'step' });
    expect(currentItem).toHaveTextContent('Planned');
  });

  it('renders "Held" and "Nothing was run." caption when deferred', () => {
    const inc = createMockIncident({ status: 'deferred', closed_at: 1700000500 });
    render(<IncidentStepper incident={inc} />);

    expect(screen.getByText('Held')).toBeInTheDocument();
    expect(screen.getByText('Nothing was run.')).toBeInTheDocument();
  });

  it('renders "Undone" on Fixed when rolled back', () => {
    const inc = createMockIncident({ status: 'rolled_back', closed_at: 1700000500 });
    render(<IncidentStepper incident={inc} />);

    expect(screen.getByText('Undone')).toBeInTheDocument();
    // Explained is also marked done
    expect(screen.getByText('Explained')).toBeInTheDocument();
  });

  it('does not render anything when incident is cleared or null', () => {
    const { container: c1 } = render(<IncidentStepper incident={createMockIncident({ status: 'cleared' })} />);
    expect(c1).toBeEmptyDOMElement();

    const { container: c2 } = render(<IncidentStepper incident={null} />);
    expect(c2).toBeEmptyDOMElement();
  });
});

describe('ScoreChart Component', () => {
  const series = createSampleSeries(25);
  const thresholds = { lower: 0.3, upper: 0.7 };

  it('renders heading, description, and accessible chart aria-label with latest score & state', () => {
    render(
      <ScoreChart
        series={series}
        thresholds={thresholds}
        incidents={[]}
      />
    );

    expect(screen.getByText('Anomaly score')).toBeInTheDocument();
    expect(screen.getByText('A higher score means the readings look less normal.')).toBeInTheDocument();

    const chartRegion = screen.getByLabelText(/Anomaly score chart/i);
    expect(chartRegion).toBeInTheDocument();
    // The latest score is from the last sample
    const lastScore = series[series.length - 1].anomaly_score;
    expect(chartRegion.getAttribute('aria-label')).toContain(lastScore.toFixed(2));
  });

  it('renders threshold labels directly on the chart and no legend', () => {
    render(
      <ScoreChart
        series={series}
        thresholds={thresholds}
        incidents={[]}
      />
    );

    expect(screen.getByText('Mendro starts watching')).toBeInTheDocument();
    expect(screen.getByText('Mendro acts')).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: /legend/i })).not.toBeInTheDocument();
  });

  it('toggles between chart view and Table of the last 20 readings with keyboard accessibility', () => {
    render(
      <ScoreChart
        series={series}
        thresholds={thresholds}
        incidents={[]}
      />
    );

    const toggleBtn = screen.getByRole('button', { name: /View as table/i });
    expect(toggleBtn).toBeInTheDocument();

    // Toggle to Table
    fireEvent.click(toggleBtn);
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.getByText('Time')).toBeInTheDocument();
    expect(screen.getByText('Score')).toBeInTheDocument();
    expect(screen.getByText('State')).toBeInTheDocument();

    // Table contains at most 20 rows
    const rows = screen.getAllByRole('row');
    // 1 header row + 20 data rows = 21 rows
    expect(rows.length).toBe(21);

    // Button text changes to "View as chart"
    const chartBtn = screen.getByRole('button', { name: /View as chart/i });
    expect(chartBtn).toBeInTheDocument();

    // Toggle back to chart
    fireEvent.click(chartBtn);
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
    expect(screen.getByLabelText(/Anomaly score chart/i)).toBeInTheDocument();
  });
});

describe('RecentIncidents Component', () => {
  function renderWithSource(mockSource: Partial<DataSource>) {
    const fullSource = {
      getOverview: vi.fn(),
      listIncidents: vi.fn().mockResolvedValue([]),
      getIncident: vi.fn(),
      listAlerts: vi.fn().mockResolvedValue([]),
      getSettings: vi.fn(),
      updateSettings: vi.fn(),
      injectScenario: vi.fn(),
      setOffline: vi.fn(),
      resetDemo: vi.fn(),
      listMachines: vi.fn(),
      getMachine: vi.fn(),
      getIncidentCounts: vi.fn(),
      ...mockSource,
    } as unknown as DataSource;

    return render(
      <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
        <DataProvider source={fullSource}>
          <RecentIncidents />
        </DataProvider>
      </SWRConfig>
    );
  }

  it('renders empty state when there are no incidents', async () => {
    renderWithSource({
      listIncidents: vi.fn().mockResolvedValue([]),
    });

    expect(await screen.findByText('No incidents yet')).toBeInTheDocument();
    expect(screen.getByText('When Mendro fixes something, it will appear here.')).toBeInTheDocument();
  });

  it('renders the 5 newest incidents with relative time, fault name, action, status pill, and links', async () => {
    const now = Math.floor(Date.now() / 1000);
    const mockList: Incident[] = [
      createMockIncident({
        id: 'INC-0005',
        fault_type: 'disk_temp_files',
        status: 'resolved',
        opened_at: now - 120,
        plans: [{ operation: 'clear_temp', target: '/tmp', parameters: {}, fault_type: 'disk_temp_files', source: 'rule', attempt: 1 }],
      }),
      createMockIncident({
        id: 'INC-0004',
        fault_type: 'disk_logs',
        status: 'resolved',
        opened_at: now - 600,
        plans: [
          { operation: 'clear_temp', target: '/tmp', parameters: {}, fault_type: 'disk_logs', source: 'rule', attempt: 1 },
          { operation: 'rotate_logs', target: '/logs', parameters: {}, fault_type: 'disk_logs', source: 'rule', attempt: 2 },
        ],
      }),
      createMockIncident({
        id: 'INC-0003',
        fault_type: 'service_down',
        status: 'deferred',
        opened_at: now - 3600,
        plans: [],
      }),
      createMockIncident({
        id: 'INC-0002',
        fault_type: 'memory_leak',
        status: 'rolled_back',
        opened_at: now - 7200,
        plans: [{ operation: 'restart_service', target: 'app', parameters: {}, fault_type: 'memory_leak', source: 'rule', attempt: 1 }],
      }),
      createMockIncident({
        id: 'INC-0001',
        fault_type: 'unknown',
        status: 'cleared',
        opened_at: now - 10000,
        plans: [],
      }),
      createMockIncident({
        id: 'INC-0000',
        fault_type: 'config_error',
        status: 'resolved',
        opened_at: now - 20000,
        plans: [],
      }),
    ];

    renderWithSource({
      listIncidents: vi.fn().mockResolvedValue(mockList),
    });

    // Should find the 5 newest (INC-0005 down to INC-0001), not INC-0000
    expect(await screen.findByText('Temporary files filling disk')).toBeInTheDocument();
    expect(screen.getByText('Log files filling disk')).toBeInTheDocument();
    expect(screen.getByText('Service stopped')).toBeInTheDocument();
    expect(screen.getByText('Memory leak')).toBeInTheDocument();

    // Check action taken
    expect(screen.getByText('Clean temporary files')).toBeInTheDocument();
    expect(screen.getByText('Archive log files')).toBeInTheDocument();
    expect(screen.getAllByText('None').length).toBeGreaterThanOrEqual(1); // cleared and no-plan have "None"

    // Check Second attempt note on INC-0004
    expect(screen.getByText('Second attempt')).toBeInTheDocument();

    // Check links to /incident/?id=ID
    const link5 = screen.getByRole('link', { name: new RegExp('INC-0005|Temporary files', 'i') });
    expect(link5.getAttribute('href')).toMatch(/^\/incident\/?\?id=INC-0005$/);

    // Check "View all incidents" link to /incidents/
    const viewAllLink = screen.getByRole('link', { name: /View all incidents/i });
    expect(viewAllLink.getAttribute('href')).toMatch(/^\/incidents\/?$/);
  });
});
