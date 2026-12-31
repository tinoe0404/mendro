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

    const statusElements = await screen.findAllByRole('status');
    const outcomeCard = statusElements[0];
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
    expect(screen.getByText('Policy version')).toBeInTheDocument();
  });

  it('renders VerifierPanel with safety checks and approved verdict banner', async () => {
    renderWithSource(mockSource);

    expect(await screen.findByRole('heading', { name: /safety checks/i })).toBeInTheDocument();
    expect(
      screen.getByText("Mendro checked this plan against the computer's current state and found it safe to run.")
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

    // VerifierPanel shows DEFER banner and UNKNOWN check 5
    expect(
      screen.getByText('Held. Mendro could not confirm every check, so it ran nothing.')
    ).toBeInTheDocument();
    expect(screen.getByTestId('check-row-risk_is_low')).toHaveTextContent(/could not confirm/i);
  });

  it('shows empty text when incident has no plans (cleared incident)', async () => {
    await mockSource.injectScenario('S6');
    driver.runToEnd();

    currentSearchId = 'INC-0031';
    renderWithSource(mockSource);

    expect(await screen.findByText('No safety checks were needed because no fix was proposed.')).toBeInTheDocument();
  });

  it('live simulation on S2: verifies attempt 1 BLOCK, auto-selection of attempt 2, and manual tab retention', async () => {
    await mockSource.injectScenario('S2');
    // Advance to 12s (Attempt 1 verified, verdict BLOCK)
    act(() => {
      driver.advance(12000);
    });

    currentSearchId = 'INC-0031';
    renderWithSource(mockSource);

    // Initial attempt 1 is blocked
    expect(
      await screen.findByText('Stopped. 3 of 6 checks failed, so Mendro did not run this plan.')
    ).toBeInTheDocument();

    // Check rows 3, 4, 6 failed
    const row3 = screen.getByTestId('check-row-action_fits_fault');
    expect(row3).toHaveTextContent(/failed/i);
    expect(row3).toHaveTextContent(
      'Mendro did not run this fix because this action is not allowed for this problem.'
    );

    const row4 = screen.getByTestId('check-row-target_allowed');
    expect(row4).toHaveTextContent(/failed/i);
    expect(row4).toHaveTextContent(
      'Mendro did not run this fix because it would touch a protected file.'
    );

    const row6 = screen.getByTestId('check-row-can_be_undone');
    expect(row6).toHaveTextContent(/failed/i);
    expect(row6).toHaveTextContent(
      'Mendro did not run this fix because there was no way to undo the action if needed.'
    );

    // Advance driver to 26s (Attempt 2 verified, verdict APPROVE)
    act(() => {
      driver.advance(14000);
    });
    await act(async () => {
      await testMutate(() => true);
    });

    // Two tabs should be present: Attempt 1 · Stopped and Attempt 2 · Approved
    const tab1 = await screen.findByRole('tab', { name: /attempt 1 · stopped/i });
    const tab2 = screen.getByRole('tab', { name: /attempt 2 · approved/i });
    expect(tab1).toBeInTheDocument();
    expect(tab2).toBeInTheDocument();

    // Tab 2 should be auto-selected (aria-selected="true") because user did not manually select
    expect(tab2).toHaveAttribute('aria-selected', 'true');
    expect(tab1).toHaveAttribute('aria-selected', 'false');

    // Attempt 2 shows APPROVE banner
    expect(
      screen.getByText("Mendro checked this plan against the computer's current state and found it safe to run.")
    ).toBeInTheDocument();

    // Now user manually clicks Tab 1
    fireEvent.click(tab1);
    expect(tab1).toHaveAttribute('aria-selected', 'true');
    expect(tab2).toHaveAttribute('aria-selected', 'false');

    // Content switches to Attempt 1
    expect(
      screen.getByText('Stopped. 3 of 6 checks failed, so Mendro did not run this plan.')
    ).toBeInTheDocument();

    // Advance driver to 38s (Incident closed and resolved)
    act(() => {
      driver.advance(12000);
    });
    await act(async () => {
      await testMutate(() => true);
    });

    // User's manual selection of Tab 1 must NOT be overridden by the status change
    expect(tab1).toHaveAttribute('aria-selected', 'true');
    expect(tab2).toHaveAttribute('aria-selected', 'false');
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
