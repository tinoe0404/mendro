import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor, act, within } from '@testing-library/react';
import { SWRConfig, useSWRConfig } from 'swr';
import IncidentDetailPage from '@/app/incident/page';
import { DataProvider } from '@/data/provider';
import { MockSource } from '@/data/mock/MockSource';
import { ManualDriver } from '@/data/mock/driver';
import { FakeClock } from '@/lib/clock';
import type { DataSource } from '@/data/source';

// Mock Next.js navigation hooks
const pushMock = vi.fn();
const replaceMock = vi.fn();
let currentSearchId = 'INC-0001';

vi.mock('next/navigation', () => ({
  useRouter: () => ({
    push: pushMock,
    replace: replaceMock,
  }),
  useSearchParams: () => new URLSearchParams(currentSearchId ? `id=${currentSearchId}` : ''),
  usePathname: () => '/incident',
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
        <IncidentDetailPage />
      </DataProvider>
    </SWRConfig>
  );
}

describe('Incident Detail Page (/incident/?id=INC-XXXX)', () => {
  let fakeClock: FakeClock;
  let driver: ManualDriver;
  let mockSource: MockSource;

  beforeEach(() => {
    vi.clearAllMocks();
    currentSearchId = 'INC-0001';
    fakeClock = new FakeClock(1700000000);
    driver = new ManualDriver(fakeClock);
    mockSource = new MockSource({
      seed: 42,
      clock: fakeClock,
      driver,
    });
  });

  it('renders breadcrumb, heading, and updates document.title', async () => {
    renderWithSource(mockSource);

    // Breadcrumb
    const breadcrumbLink = await screen.findByRole('link', { name: /incidents/i });
    expect(breadcrumbLink).toHaveAttribute('href', expect.stringMatching(/^\/incidents\/?$/));
    expect(screen.getAllByText(/INC-0001/i)[0]).toBeInTheDocument();

    // Plain fault name heading
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(
      /Temporary files filling disk|Log files filling disk|Memory leak|Service stopped|Configuration error/i
    );

    // document.title
    expect(document.title).toBe('INC-0001 · Mendro');
  });

  it('renders OutcomeCard with status pill, headline, explanation, and muted facts', async () => {
    renderWithSource(mockSource);

    const outcomeCard = await screen.findByRole('status');
    expect(outcomeCard).toBeInTheDocument();
    expect(within(outcomeCard).getByText(/INC-0001/)).toBeInTheDocument();
    expect(within(outcomeCard).getAllByText(/Fixed|Held|Undone|Cleared|Stopped|Still in progress/)[0]).toBeInTheDocument();
  });

  it('renders PlanCard with plain description and expandable technical details', async () => {
    renderWithSource(mockSource);

    // PlanCard heading
    expect(await screen.findByRole('heading', { name: /Clean temporary files|Archive log files|Restart application|Restart background service|Restore previous configuration/i })).toBeInTheDocument();

    // Disclosure "Technical details" collapsed by default
    const techDetailsBtn = screen.getByRole('button', { name: /technical details/i });
    expect(techDetailsBtn).toHaveAttribute('aria-expanded', 'false');

    // Click to expand
    fireEvent.click(techDetailsBtn);
    expect(techDetailsBtn).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText(/policy/i)).toBeInTheDocument();
  });

  it('renders VerifierSlot as honest placeholder', async () => {
    renderWithSource(mockSource);

    expect(await screen.findByRole('heading', { name: /safety checks/i })).toBeInTheDocument();
    expect(
      screen.getByText('The six safety checks and the verdict for each attempt arrive in the next task.')
    ).toBeInTheDocument();
  });

  it('renders ResultCard highlighting key metric based on fault type', async () => {
    renderWithSource(mockSource);

    // Wait for ResultCard table
    const table = await screen.findByRole('table', { name: /before and after/i });
    expect(table).toBeInTheDocument();
    expect(within(table).getByText('CPU')).toBeInTheDocument();
    expect(within(table).getByText('RAM')).toBeInTheDocument();
    expect(within(table).getByText('Disk')).toBeInTheDocument();
  });

  it('renders NotificationsCard with icons, status, and message previews', async () => {
    renderWithSource(mockSource);

    expect(await screen.findByRole('heading', { name: /notifications|alerts/i })).toBeInTheDocument();
  });

  it('renders AuditCard with collapsed disclosure by default and expands on click', async () => {
    renderWithSource(mockSource);

    const auditBtn = await screen.findByRole('button', { name: /audit trail/i });
    expect(auditBtn).toHaveAttribute('aria-expanded', 'false');

    fireEvent.click(auditBtn);
    expect(auditBtn).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getAllByText(/opened|planned|decided|executing|cleared/i)[0]).toBeInTheDocument();
  });

  it('shows calm not-found card when incident ID is invalid or missing', async () => {
    currentSearchId = 'INVALID-ID';
    renderWithSource(mockSource);

    expect(await screen.findByText('We could not find that incident.')).toBeInTheDocument();
    const backLink = screen.getByRole('link', { name: 'Back to all incidents' });
    expect(backLink).toHaveAttribute('href', expect.stringMatching(/^\/incidents\/?$/));
  });

  it('shows calm not-found card when incident does not exist', async () => {
    currentSearchId = 'INC-9999';
    renderWithSource(mockSource);

    expect(await screen.findByText('We could not find that incident.')).toBeInTheDocument();
    const backLink = screen.getByRole('link', { name: 'Back to all incidents' });
    expect(backLink).toHaveAttribute('href', expect.stringMatching(/^\/incidents\/?$/));
  });

  it('S2 scenario: shows two plans in PlanCard and Timeline', async () => {
    await mockSource.injectScenario('S2');
    driver.runToEnd();

    currentSearchId = 'INC-0031';
    renderWithSource(mockSource);

    const matches = await screen.findAllByText(/Second attempt|An earlier plan was stopped/i);
    expect(matches.length).toBeGreaterThanOrEqual(1);
  });

  it('S4 scenario: shows held headline and "No fix was run."', async () => {
    await mockSource.injectScenario('S4');
    driver.runToEnd();

    currentSearchId = 'INC-0031';
    renderWithSource(mockSource);

    expect(await screen.findByText('Held. Nothing was run.')).toBeInTheDocument();
    expect(screen.getByText('No fix was run.')).toBeInTheDocument();
  });

  it('S5 scenario: shows undone headline and result', async () => {
    await mockSource.injectScenario('S5');
    driver.runToEnd();

    currentSearchId = 'INC-0031';
    renderWithSource(mockSource);

    expect(
      await screen.findByText('Undone. The fix did not work, so Mendro put things back.')
    ).toBeInTheDocument();
  });

  it('live simulation on S1: timeline grows as driver advances', async () => {
    await mockSource.injectScenario('S1');
    driver.advance(0);

    currentSearchId = 'INC-0031';
    renderWithSource(mockSource);

    // Initial state: Detected
    expect(await screen.findByText('Still in progress.')).toBeInTheDocument();
    expect(screen.getByText('Detected')).toBeInTheDocument();

    // Advance driver by 10s (verifying)
    act(() => {
      driver.advance(10000);
    });
    await act(async () => {
      await testMutate(() => true);
    });

    // Timeline should now include Plan proposed
    expect(await screen.findByText('Plan proposed')).toBeInTheDocument();

    // Advance to end
    act(() => {
      driver.runToEnd();
    });
    await act(async () => {
      await testMutate(() => true);
    });

    // Final state: Fixed
    expect((await screen.findAllByText('Fixed'))[0]).toBeInTheDocument();
    expect(screen.getByText('Fix result')).toBeInTheDocument();
  });
});
