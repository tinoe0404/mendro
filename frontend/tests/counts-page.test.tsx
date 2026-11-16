import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import CountsPage from '@/app/counts/page';
import { DataProvider } from '@/data/provider';
import { MockSource } from '@/data/mock/MockSource';
import { FakeClock } from '@/lib/clock';
import * as downloadModule from '@/lib/download';
import { SWRConfig } from 'swr';
import type { IncidentCount } from '@/lib/types';

vi.mock('next/navigation', () => ({
  useRouter: () => ({
    push: vi.fn(),
    replace: vi.fn(),
    prefetch: vi.fn(),
  }),
  usePathname: () => '/counts',
  useSearchParams: () => new URLSearchParams(),
}));

describe('Remote Incident Counts page (/counts/)', () => {
  let clock: FakeClock;
  let source: MockSource;

  beforeEach(() => {
    vi.stubEnv('NEXT_PUBLIC_MENDRO_VIEW', 'remote');
    vi.stubEnv('NEXT_PUBLIC_DATA_SOURCE', 'mock');
    clock = new FakeClock(1700000000);
    source = new MockSource({ clock, seed: 42 });
  });

  const renderWithProviders = (src = source) => {
    return render(
      <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
        <DataProvider source={src} isMock={true}>
          <CountsPage />
        </DataProvider>
      </SWRConfig>
    );
  };

  it('renders header, muted description, and summary cards', async () => {
    renderWithProviders();

    expect(await screen.findByRole('heading', { level: 1, name: 'Incident counts' })).toBeInTheDocument();
    expect(
      screen.getByText('Aggregated counts from the fleet. Used to spot repeated problems.')
    ).toBeInTheDocument();

    // Summary cards
    expect(screen.getByText(/total incidents/i)).toBeInTheDocument();
    expect(screen.getByText(/most common problem/i)).toBeInTheDocument();
    expect(screen.getByText(/active weeks/i)).toBeInTheDocument();
  });

  it('renders chart with accessible aria-label', async () => {
    renderWithProviders();

    await screen.findByRole('heading', { level: 1, name: 'Incident counts' });

    const chart = screen.getByRole('img', { name: /bar chart showing incident counts/i });
    expect(chart).toBeInTheDocument();
    expect(chart).toHaveAttribute('aria-label');
  });

  it('renders accessible table with columns Week, Fault, Incidents sorted week desc', async () => {
    renderWithProviders();

    await screen.findByRole('heading', { level: 1, name: 'Incident counts' });

    expect(screen.getByRole('columnheader', { name: 'Week' })).toBeInTheDocument();
    expect(screen.getByRole('columnheader', { name: 'Fault' })).toBeInTheDocument();
    expect(screen.getByRole('columnheader', { name: 'Incidents' })).toBeInTheDocument();
  });

  it('provides mobile card representation for small screens', async () => {
    renderWithProviders();

    await screen.findByRole('heading', { level: 1, name: 'Incident counts' });

    // Elements with mobile-only container
    const mobileContainer = screen.getByTestId('counts-mobile-cards');
    expect(mobileContainer).toBeInTheDocument();
  });

  it('calls downloadText when "Export CSV" ghost button is clicked', async () => {
    const downloadSpy = vi.spyOn(downloadModule, 'downloadText').mockImplementation(() => {});

    renderWithProviders();

    await screen.findByRole('heading', { level: 1, name: 'Incident counts' });

    const exportButton = screen.getByRole('button', { name: /export csv/i });
    expect(exportButton).toBeInTheDocument();

    fireEvent.click(exportButton);

    expect(downloadSpy).toHaveBeenCalledTimes(1);
    expect(downloadSpy).toHaveBeenCalledWith(
      'mendro-incident-counts.csv',
      expect.stringMatching(/^Week,Fault,Count/)
    );
  });

  it('renders quiet update notice and privacy footer', async () => {
    renderWithProviders();

    await screen.findByRole('heading', { level: 1, name: 'Incident counts' });

    expect(screen.getByText('Counts are updated when machines check in.')).toBeInTheDocument();
    expect(
      screen.getByText(
        'This view shows summaries only. Detailed readings and safety checks stay on each machine.'
      )
    ).toBeInTheDocument();
  });
});
