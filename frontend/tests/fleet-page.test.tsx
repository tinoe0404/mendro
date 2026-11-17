import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import Page from '@/app/page';
import { DataProvider } from '@/data/provider';
import { MockSource } from '@/data/mock/MockSource';
import { FakeClock } from '@/lib/clock';
import type { MachineStatus } from '@/lib/types';
import { SWRConfig } from 'swr';

vi.mock('next/navigation', () => ({
  useRouter: () => ({
    push: vi.fn(),
    replace: vi.fn(),
    prefetch: vi.fn(),
  }),
  usePathname: () => '/',
  useSearchParams: () => new URLSearchParams(),
}));

describe('Remote Fleet page (/)', () => {
  let clock: FakeClock;
  let source: MockSource;

  beforeEach(() => {
    vi.stubEnv('NEXT_PUBLIC_MENDRO_VIEW', 'remote');
    vi.stubEnv('NEXT_PUBLIC_DATA_SOURCE', 'mock');
    clock = new FakeClock(1700000000);
    source = new MockSource({ clock, seed: 42 });
  });

  const renderWithProviders = (src = source, isMock = true) => {
    return render(
      <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
        <DataProvider source={src} isMock={isMock}>
          <Page />
        </DataProvider>
      </SWRConfig>
    );
  };

  it('renders header "Machines" with fleet summary sentence and mock badge', async () => {
    renderWithProviders(source, true);

    expect(await screen.findByRole('heading', { level: 1, name: 'Machines' })).toBeInTheDocument();

    // Summary sentence for 3 mock machines:
    // m-01 (healthy), m-02 (attention), m-03 (unreachable)
    expect(
      screen.getByText('3 machines. 1 healthy, 1 needs attention, 1 not heard from.')
    ).toBeInTheDocument();

    // Mock-only badge / line under the header
    expect(screen.getByText('Showing demonstration fleet.')).toBeInTheDocument();
  });

  it('does NOT render mock-only line in live mode', async () => {
    vi.stubEnv('NEXT_PUBLIC_DATA_SOURCE', 'live');
    renderWithProviders(source, false);

    expect(await screen.findByRole('heading', { level: 1, name: 'Machines' })).toBeInTheDocument();
    expect(screen.queryByText('Showing demonstration fleet.')).not.toBeInTheDocument();
  });

  it('renders 3 mock machines sorted: attention first, then unreachable, then healthy', async () => {
    renderWithProviders();

    // Wait for cards to appear
    await screen.findByText('Back office workstation');

    const cardHeadings = screen.getAllByRole('heading', { level: 2 });
    const machineNames = cardHeadings.map((h) => h.textContent?.trim());

    // Sort order: m-02 (attention) -> m-03 (unreachable) -> m-01 (healthy)
    expect(machineNames).toEqual([
      'Back office workstation',
      'Inventory scanner terminal',
      'Front counter PC',
    ]);

    // Check StatusPills and descriptions
    // m-02: attention -> "Needs attention", reachable -> "1 problem being fixed"
    expect(screen.getByText('Needs attention')).toBeInTheDocument();
    expect(screen.getByText('1 problem being fixed')).toBeInTheDocument();

    // m-03: unreachable -> "Not heard from", silence text
    expect(screen.getByText('Not heard from')).toBeInTheDocument();
    expect(
      screen.getByText(/Not heard from for 4 hours\. The machine may be offline or switched off\./)
    ).toBeInTheDocument();

    // m-01: healthy -> "Healthy", reachable -> "No open problems"
    expect(screen.getByText('Healthy')).toBeInTheDocument();
    expect(screen.getByText('No open problems')).toBeInTheDocument();

    // Link buttons to /machine/?id=...
    const links = screen.getAllByRole('link', { name: /view machine/i });
    expect(links).toHaveLength(3);
    expect(links[0].getAttribute('href')).toMatch(/^\/machine\/?\?id=m-02$/);
    expect(links[1].getAttribute('href')).toMatch(/^\/machine\/?\?id=m-03$/);
    expect(links[2].getAttribute('href')).toMatch(/^\/machine\/?\?id=m-01$/);
  });

  it('applies stale rule: a healthy machine silent > 15m becomes unreachable', async () => {
    const customMachines: MachineStatus[] = [
      {
        id: 'm-stale',
        name: 'Stale Counter PC',
        health: 'healthy',
        last_seen: clock.now() - 16 * 60, // 16 minutes ago (> 15m limit)
        open_incidents: 0,
        customer_id: 'c-ndlovu',
        customer_name: 'Ndlovu Pharmacy',
      },
    ];
    vi.spyOn(source, 'listMachines').mockResolvedValue(customMachines);

    renderWithProviders();

    await screen.findByText('Stale Counter PC');

    // Should display unreachable pill and silence text, NOT Healthy
    expect(screen.getByText('Not heard from')).toBeInTheDocument();
    expect(screen.queryByText('Healthy')).not.toBeInTheDocument();
    expect(
      screen.getByText(/Not heard from for 16 minutes\. The machine may be offline or switched off\./)
    ).toBeInTheDocument();
  });

  it('renders privacy footer on the page', async () => {
    renderWithProviders();

    await screen.findByRole('heading', { level: 1, name: 'Machines' });
    expect(
      screen.getByText(
        'This view shows summaries only. Detailed readings and safety checks stay on each machine.'
      )
    ).toBeInTheDocument();
  });
});
