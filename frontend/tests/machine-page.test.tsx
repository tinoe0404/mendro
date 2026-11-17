import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import MachinePage from '@/app/machine/page';
import { DataProvider } from '@/data/provider';
import { MockSource } from '@/data/mock/MockSource';
import { FakeClock } from '@/lib/clock';
import { SWRConfig } from 'swr';

let currentSearchParamId: string | null = 'm-01';

vi.mock('next/navigation', () => ({
  useRouter: () => ({
    push: vi.fn(),
    replace: vi.fn(),
    prefetch: vi.fn(),
  }),
  usePathname: () => '/machine',
  useSearchParams: () => ({
    get: (key: string) => (key === 'id' ? currentSearchParamId : null),
  }),
}));

describe('Remote Machine Detail page (/machine/?id=)', () => {
  let clock: FakeClock;
  let source: MockSource;

  beforeEach(() => {
    vi.stubEnv('NEXT_PUBLIC_MENDRO_VIEW', 'remote');
    vi.stubEnv('NEXT_PUBLIC_DATA_SOURCE', 'mock');
    clock = new FakeClock(1700000000);
    source = new MockSource({ clock, seed: 42 });
    currentSearchParamId = 'm-01';
  });

  const renderWithProviders = (src = source) => {
    return render(
      <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
        <DataProvider source={src} isMock={true}>
          <MachinePage />
        </DataProvider>
      </SWRConfig>
    );
  };

  it('shows calm "Machine not found" card with link to / when id is missing', async () => {
    currentSearchParamId = null;
    renderWithProviders();

    expect(await screen.findByRole('heading', { level: 2, name: /machine not found/i })).toBeInTheDocument();
    const link = screen.getByRole('link', { name: /back to machines|fleet/i });
    expect(link).toHaveAttribute('href', '/');
  });

  it('shows calm "Machine not found" card when id does not exist', async () => {
    currentSearchParamId = 'non-existent-machine';
    renderWithProviders();

    expect(await screen.findByRole('heading', { level: 2, name: /machine not found/i })).toBeInTheDocument();
    const link = screen.getByRole('link', { name: /back to machines|fleet/i });
    expect(link).toHaveAttribute('href', '/');
  });

  it('renders healthy machine status and recent incidents table', async () => {
    currentSearchParamId = 'm-01';
    renderWithProviders();

    expect(await screen.findByRole('heading', { level: 1, name: 'Front counter PC' })).toBeInTheDocument();

    // Status card checks
    expect(screen.getByText('Healthy')).toBeInTheDocument();
    expect(screen.getByText('No open problems')).toBeInTheDocument();

    // Table column headers
    expect(screen.getByRole('columnheader', { name: 'Time' })).toBeInTheDocument();
    expect(screen.getByRole('columnheader', { name: 'Problem' })).toBeInTheDocument();
    expect(screen.getByRole('columnheader', { name: 'Fix taken' })).toBeInTheDocument();
    expect(screen.getByRole('columnheader', { name: 'Outcome' })).toBeInTheDocument();
    expect(screen.getByRole('columnheader', { name: 'Safety checks' })).toBeInTheDocument();
  });

  it('renders attention machine status', async () => {
    currentSearchParamId = 'm-02';
    renderWithProviders();

    expect(await screen.findByRole('heading', { level: 1, name: 'Back office workstation' })).toBeInTheDocument();
    expect(screen.getByText('Needs attention')).toBeInTheDocument();
    expect(screen.getByText('1 problem being fixed')).toBeInTheDocument();
  });

  it('renders unreachable machine with top warning card containing silence text and last-known line', async () => {
    currentSearchParamId = 'm-03';
    renderWithProviders();

    expect(await screen.findByRole('heading', { level: 1, name: 'Inventory scanner terminal' })).toBeInTheDocument();

    // Top warning card for unreachable machine
    expect(
      screen.getByText(/Not heard from for 4 hours\. The machine may be offline or switched off\./)
    ).toBeInTheDocument();
    expect(screen.getByText('Last known: no open problems.')).toBeInTheDocument();

    expect(screen.getByText('Not heard from')).toBeInTheDocument();
  });

  it('shows empty state when machine has no recent incidents', async () => {
    currentSearchParamId = 'm-empty';
    vi.spyOn(source, 'getMachine').mockResolvedValue({
      machine: {
        id: 'm-empty',
        name: 'Empty PC',
        health: 'healthy',
        last_seen: clock.now() - 60,
        open_incidents: 0,
        customer_id: 'c-ndlovu',
        customer_name: 'Ndlovu Pharmacy',
      },
      recent: [],
    });

    renderWithProviders();

    expect(await screen.findByText('No recent incidents recorded for this machine.')).toBeInTheDocument();
  });

  it('paginates recent incidents when there are more than 10', async () => {
    currentSearchParamId = 'm-01';
    const twelveIncidents = Array.from({ length: 12 }, (_, i) => ({
      id: `INC-00${i + 1}`,
      machine_id: 'm-01',
      fault_type: 'disk_temp_files' as const,
      operation: 'clear_temp' as const,
      verdict: 'APPROVE' as const,
      outcome: 'fixed' as const,
      opened_at: clock.now() - (i + 1) * 3600,
      closed_at: clock.now() - (i + 1) * 3600 + 60,
    }));

    vi.spyOn(source, 'getMachine').mockResolvedValue({
      machine: {
        id: 'm-01',
        name: 'Front counter PC',
        health: 'healthy',
        last_seen: clock.now() - 10,
        open_incidents: 0,
        customer_id: 'c-ndlovu',
        customer_name: 'Ndlovu Pharmacy',
      },
      recent: twelveIncidents,
    });

    renderWithProviders();

    await screen.findByRole('heading', { level: 1, name: 'Front counter PC' });

    // Table rows: 10 rows on page 1
    const rows = screen.getAllByRole('row');
    // Header row + 10 data rows = 11 rows
    expect(rows).toHaveLength(11);

    const prevButton = screen.getByRole('button', { name: /previous/i });
    const nextButton = screen.getByRole('button', { name: /next/i });

    expect(prevButton).toBeDisabled();
    expect(nextButton).not.toBeDisabled();

    // Click next -> page 2 (remaining 2 incidents)
    fireEvent.click(nextButton);

    const rowsPage2 = screen.getAllByRole('row');
    // Header row + 2 data rows = 3 rows
    expect(rowsPage2).toHaveLength(3);
    expect(prevButton).not.toBeDisabled();
    expect(nextButton).toBeDisabled();

    // Click previous -> back to page 1
    fireEvent.click(prevButton);
    expect(screen.getAllByRole('row')).toHaveLength(11);
  });

  it('renders privacy footer at the bottom', async () => {
    currentSearchParamId = 'm-01';
    renderWithProviders();

    await screen.findByRole('heading', { level: 1, name: 'Front counter PC' });
    expect(
      screen.getByText(
        'This view shows summaries only. Detailed readings and safety checks stay on each machine.'
      )
    ).toBeInTheDocument();
  });
});
