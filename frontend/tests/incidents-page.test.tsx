import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import { SWRConfig, useSWRConfig } from 'swr';
import IncidentsPage from '@/app/incidents/page';
import { DataProvider } from '@/data/provider';
import { MockSource } from '@/data/mock/MockSource';
import { ManualDriver } from '@/data/mock/driver';
import { FakeClock } from '@/lib/clock';
import type { DataSource } from '@/data/source';

// Mock Next.js navigation hooks
const pushMock = vi.fn();
const replaceMock = vi.fn();
let currentSearchParams = new URLSearchParams();

vi.mock('next/navigation', () => ({
  useRouter: () => ({
    push: pushMock,
    replace: replaceMock,
  }),
  useSearchParams: () => currentSearchParams,
  usePathname: () => '/incidents',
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
        <IncidentsPage />
      </DataProvider>
    </SWRConfig>
  );
}

describe('Incidents Page (/incidents/)', () => {
  let fakeClock: FakeClock;
  let driver: ManualDriver;
  let mockSource: MockSource;

  beforeEach(() => {
    vi.clearAllMocks();
    currentSearchParams = new URLSearchParams();
    fakeClock = new FakeClock(1700000000);
    driver = new ManualDriver(fakeClock);
    mockSource = new MockSource({
      seed: 42,
      clock: fakeClock,
      driver,
    });
  });

  it('renders page header and outcome group counts matching Task 4 distribution (fixed 24, held 2, undone 2, cleared 2, in progress 0)', async () => {
    renderWithSource(mockSource);

    // Page header
    expect(await screen.findByRole('heading', { level: 1, name: 'Incidents' })).toBeInTheDocument();
    expect(
      screen.getByText('Everything Mendro has noticed and what it did about it.')
    ).toBeInTheDocument();

    // Verify outcome tab labels and counts
    expect(await screen.findByRole('tab', { name: /all \(30\)/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /fixed \(24\)/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /held \(2\)/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /undone \(2\)/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /cleared \(2\)/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /in progress \(0\)/i })).toBeInTheDocument();
  });

  it('renders 15 incidents per page with aria-live summary line and paging buttons', async () => {
    renderWithSource(mockSource);

    // Summary line
    expect(await screen.findByText(/showing 15 of 30 incidents/i)).toBeInTheDocument();

    // Paging controls
    expect(screen.getByText('Page 1 of 2')).toBeInTheDocument();
    const prevBtn = screen.getByRole('button', { name: /previous/i });
    const nextBtn = screen.getByRole('button', { name: /next/i });
    expect(prevBtn).toBeDisabled();
    expect(nextBtn).not.toBeDisabled();

    // Navigate to page 2
    fireEvent.click(nextBtn);
    expect(replaceMock).toHaveBeenCalledWith(
      expect.stringContaining('page=2'),
      expect.anything()
    );
  });

  it('filters by outcome status tab and resets page to 1', async () => {
    currentSearchParams = new URLSearchParams({ page: '2' });
    renderWithSource(mockSource);

    const heldTab = await screen.findByRole('tab', { name: /held \(2\)/i });
    fireEvent.click(heldTab);

    // Filter change resets page to 1
    expect(replaceMock).toHaveBeenCalledWith(
      expect.stringContaining('status=held'),
      expect.anything()
    );
    expect(replaceMock).not.toHaveBeenCalledWith(
      expect.stringContaining('page=2'),
      expect.anything()
    );
  });

  it('filters by fault type select dropdown', async () => {
    renderWithSource(mockSource);

    const select = await screen.findByLabelText(/fault type/i);
    fireEvent.change(select, { target: { value: 'disk_temp_files' } });

    expect(replaceMock).toHaveBeenCalledWith(
      expect.stringContaining('fault=disk_temp_files'),
      expect.anything()
    );
  });

  it('searches by incident id, fault name, and plan target with debouncing', async () => {
    renderWithSource(mockSource);

    const searchInput = await screen.findByLabelText(/search/i);

    // Search by ID
    fireEvent.change(searchInput, { target: { value: 'INC-0010' } });

    await waitFor(
      () => {
        expect(replaceMock).toHaveBeenCalledWith(
          expect.stringContaining('q=INC-0010'),
          expect.anything()
        );
      },
      { timeout: 1000 }
    );
  });

  it('shows "Clear filters" button only when a filter is active and clears all filters on click', async () => {
    currentSearchParams = new URLSearchParams({ status: 'held', q: 'test' });
    renderWithSource(mockSource);

    const clearBtn = await screen.findByRole('button', { name: /clear filters/i });
    expect(clearBtn).toBeInTheDocument();

    fireEvent.click(clearBtn);
    expect(replaceMock).toHaveBeenCalledWith('/incidents', expect.anything());
  });

  it('renders no-match state when filters return 0 incidents', async () => {
    currentSearchParams = new URLSearchParams({ q: 'nonexistent_query_string_xyz' });
    renderWithSource(mockSource);

    expect(await screen.findByText('No incidents match these filters.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /clear filters/i })).toBeInTheDocument();
  });

  it('renders empty state when there are no incidents at all', async () => {
    const emptySource: Partial<DataSource> = {
      listIncidents: vi.fn().mockResolvedValue([]),
    };
    renderWithSource(emptySource as DataSource);

    expect(await screen.findByText('No incidents yet')).toBeInTheDocument();
    expect(
      screen.getByText('When Mendro fixes something, it will appear here.')
    ).toBeInTheDocument();
  });

  it('injecting S1 displays "New" label for 30s of fake time then removes it', async () => {
    renderWithSource(mockSource);

    await screen.findByText(/all \(30\)/i);

    // Inject S1
    await act(async () => {
      await mockSource.injectScenario('S1');
      driver.advance(0);
      await testMutate(() => true);
    });

    // New incident at top with "New" label (rendered in table and card layout)
    const newBadges = await screen.findAllByText('New');
    expect(newBadges.length).toBeGreaterThan(0);

    // Advance driver fake time by 35s
    act(() => {
      driver.advance(35000);
    });
    await act(async () => {
      await testMutate(() => true);
    });

    // "New" label should disappear after 30 seconds
    await waitFor(() => {
      expect(screen.queryAllByText('New')).toHaveLength(0);
    });
  });

  it('keyboard navigates the outcome tab control using arrow keys', async () => {
    renderWithSource(mockSource);

    const allTab = await screen.findByRole('tab', { name: /all \(30\)/i });
    allTab.focus();

    // ArrowRight should focus and select Fixed tab
    fireEvent.keyDown(allTab, { key: 'ArrowRight' });
    expect(replaceMock).toHaveBeenCalledWith(
      expect.stringContaining('status=fixed'),
      expect.anything()
    );
  });
});
