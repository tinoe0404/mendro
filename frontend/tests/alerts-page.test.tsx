import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, act, within } from '@testing-library/react';
import { SWRConfig, useSWRConfig } from 'swr';
import AlertsPage from '@/app/alerts/page';
import { DataProvider } from '@/data/provider';
import { MockSource } from '@/data/mock/MockSource';
import { ManualDriver } from '@/data/mock/driver';
import { FakeClock } from '@/lib/clock';
import type { DataSource } from '@/data/source';

// Mock Next.js navigation hooks
const pushMock = vi.fn();
const replaceMock = vi.fn();
let currentSearchString = '';

vi.mock('next/navigation', () => ({
  useRouter: () => ({
    push: pushMock,
    replace: replaceMock,
  }),
  useSearchParams: () => new URLSearchParams(currentSearchString),
  usePathname: () => '/alerts',
}));

let testMutate: (key?: any) => Promise<any>;

function MutateCapture() {
  const { mutate } = useSWRConfig();
  testMutate = mutate;
  return null;
}

function renderWithSource(source: DataSource) {
  return render(
    <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
      <MutateCapture />
      <DataProvider source={source}>
        <AlertsPage />
      </DataProvider>
    </SWRConfig>
  );
}

describe('Alerts Page (/alerts/)', () => {
  let fakeClock: FakeClock;
  let driver: ManualDriver;
  let mockSource: MockSource;

  beforeEach(() => {
    vi.clearAllMocks();
    currentSearchString = '';
    fakeClock = new FakeClock(1700000000);
    driver = new ManualDriver(fakeClock);
    mockSource = new MockSource({
      seed: 42,
      clock: fakeClock,
      driver,
    });
  });

  it('renders page header with title and plain muted description', async () => {
    renderWithSource(mockSource);

    expect(await screen.findByRole('heading', { level: 1, name: 'Alerts' })).toBeInTheDocument();
    expect(
      screen.getByText('Messages Mendro sends you about incidents.')
    ).toBeInTheDocument();
  });

  it('renders status filter tabs with counts from Task 4 data', async () => {
    renderWithSource(mockSource);

    // Initial 56 notifications: All (56), Waiting (0), Sent (56), Failed (0)
    expect(await screen.findByRole('tab', { name: /all \(56\)/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /waiting \(0\)/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /sent \(56\)/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /failed \(0\)/i })).toBeInTheDocument();
  });

  it('renders table with 20 alerts per page and pagination controls', async () => {
    renderWithSource(mockSource);

    expect(await screen.findByText('Showing 20 of 56 alerts')).toBeInTheDocument();
    expect(screen.getByText('Page 1 of 3')).toBeInTheDocument();

    const prevButton = screen.getByRole('button', { name: /previous/i });
    const nextButton = screen.getByRole('button', { name: /next/i });

    expect(prevButton).toBeDisabled();
    expect(nextButton).not.toBeDisabled();

    // Clicking Next updates URL with page=2
    fireEvent.click(nextButton);
    expect(replaceMock).toHaveBeenCalledWith(expect.stringContaining('page=2'), { scroll: false });
  });

  it('renders channel, status pill, plain status text, and incident link', async () => {
    renderWithSource(mockSource);

    // Email or WhatsApp channels rendered
    expect((await screen.findAllByText(/Email|WhatsApp/i)).length).toBeGreaterThan(0);

    // Sent pill
    expect((await screen.findAllByText('Sent')).length).toBeGreaterThan(0);

    // Incident link
    const incidentLinks = await screen.findAllByRole('link', { name: /INC-\d{4}/i });
    expect(incidentLinks.length).toBeGreaterThan(0);
    expect(incidentLinks[0]).toHaveAttribute('href', expect.stringMatching(/^\/incident\/?\?id=INC-\d{4}$/));
  });

  it('expands message when clicking "Show full message"', async () => {
    renderWithSource(mockSource);

    const expandButtons = await screen.findAllByRole('button', { name: /show full message/i });
    expect(expandButtons.length).toBeGreaterThan(0);

    const firstBtn = expandButtons[0];
    expect(firstBtn).toHaveAttribute('aria-expanded', 'false');

    fireEvent.click(firstBtn);
    expect(firstBtn).toHaveAttribute('aria-expanded', 'true');
    expect(firstBtn).toHaveTextContent(/show less/i);
  });

  it('shows no-match state when a filter produces zero alerts', async () => {
    currentSearchString = 'status=waiting';
    renderWithSource(mockSource);

    expect(await screen.findByText('No alerts match this filter.')).toBeInTheDocument();
    const showAllBtn = screen.getByRole('button', { name: /show all/i });
    expect(showAllBtn).toBeInTheDocument();

    fireEvent.click(showAllBtn);
    expect(replaceMock).toHaveBeenCalledWith('/alerts', { scroll: false });
  });

  it('renders DevControls in development and toggles offline state', async () => {
    renderWithSource(mockSource);

    const devBar = await screen.findByTestId('dev-controls');
    expect(devBar).toBeInTheDocument();
    expect(devBar).toHaveTextContent(/online/i);

    const toggleBtn = within(devBar).getByRole('button', { name: /go offline/i });
    await act(async () => {
      fireEvent.click(toggleBtn);
    });

    // Overview connectivity should now be offline
    const overview = await mockSource.getOverview();
    expect(overview.connectivity).toBe('offline');
  });

  it('does not render DevControls in production builds', async () => {
    const originalEnv = process.env.NODE_ENV;
    try {
      (process.env as any).NODE_ENV = 'production';
      renderWithSource(mockSource);
      expect(screen.queryByTestId('dev-controls')).not.toBeInTheDocument();
    } finally {
      (process.env as any).NODE_ENV = originalEnv;
    }
  });

  it('live simulation on S7: offline queueing, countdown, and re-connection flush 1.5s apart', async () => {
    await mockSource.setOffline(true);
    await mockSource.injectScenario('S7');
    // Advance to 32s (S7 has resolved and emitted 2 notifications while offline)
    act(() => {
      driver.advance(32000);
    });

    renderWithSource(mockSource);

    // OfflineBanner is visible and shows 2 alerts waiting
    const banner = await screen.findByRole('status');
    expect(banner).toHaveTextContent(/no internet connection/i);
    expect(banner).toHaveTextContent(/2 alerts will be sent/i);

    // Alerts are queued
    expect((await screen.findAllByText('Waiting')).length).toBeGreaterThanOrEqual(2);
    expect(
      screen.getAllByText('Waiting for the internet connection.').length
    ).toBeGreaterThanOrEqual(2);

    // Re-connect
    act(() => {
      mockSource.setOffline(false);
    });
    await act(async () => {
      await testMutate(() => true);
    });

    // Advance 1500ms -> First notification sent
    act(() => {
      driver.advance(1500);
    });
    await act(async () => {
      await testMutate(() => true);
    });

    // Banner now shows 1 alert will be sent
    expect(screen.getByRole('status')).toHaveTextContent(/1 alert will be sent/i);

    // Advance another 1500ms -> Second notification sent
    act(() => {
      driver.advance(1500);
    });
    await act(async () => {
      await testMutate(() => true);
    });

    // Both sent, banner disappears
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });
});
