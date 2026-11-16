import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, act } from '@testing-library/react';
import { SWRConfig, useSWRConfig } from 'swr';
import RootPage from '@/app/page';
import { DataProvider } from '@/data/provider';
import { MockSource } from '@/data/mock/MockSource';
import { ManualDriver } from '@/data/mock/driver';
import { FakeClock } from '@/lib/clock';
import type { DataSource } from '@/data/source';
import { MOCK_SETTINGS } from '@/data/mock/settings';
import {
  HEALTHY_HEADLINE,
  INCIDENT_HEADLINE,
  ATTENTION_HEADLINE,
  ATTENTION_CAUSE_TEXT,
  ATTENTION_CTA,
} from '@/lib/bannerText';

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
        <RootPage />
      </DataProvider>
    </SWRConfig>
  );
}

describe('Overview Page', () => {
  let fakeClock: FakeClock;
  let driver: ManualDriver;
  let mockSource: MockSource;

  beforeEach(() => {
    fakeClock = new FakeClock(1700000000);
    driver = new ManualDriver(fakeClock);
    mockSource = new MockSource({
      seed: 42,
      clock: fakeClock,
      driver,
    });
  });

  describe('Loading State', () => {
    it('shows skeletons shaped like final layout and no spinner', async () => {
      const hangingSource: Partial<DataSource> = {
        getOverview: () => new Promise(() => {}),
        getSettings: () => new Promise(() => {}),
        getIncident: () => new Promise(() => {}),
      };

      const { container } = renderWithSource(hangingSource as DataSource);

      // Verify skeleton elements are present
      const skeletons = container.querySelectorAll('.animate-pulse');
      expect(skeletons.length).toBeGreaterThan(0);

      // Verify no spinner is rendered
      expect(screen.queryByRole('progressbar')).not.toBeInTheDocument();
      expect(container.querySelector('.animate-spin')).not.toBeInTheDocument();
    });
  });

  describe('Error State', () => {
    it('shows calm card with Retry button and no raw error text when no earlier data exists', async () => {
      const errorSource: Partial<DataSource> = {
        getOverview: vi.fn().mockRejectedValue(new Error('Fatal raw network failure 500')),
        getSettings: vi.fn().mockResolvedValue(MOCK_SETTINGS),
        getIncident: vi.fn().mockResolvedValue(null),
      };

      renderWithSource(errorSource as DataSource);

      // Calm error message
      expect(
        await screen.findByText('Mendro could not load the latest readings.')
      ).toBeInTheDocument();

      // Retry button exists
      expect(screen.getByRole('button', { name: /retry/i })).toBeInTheDocument();

      // No raw error text shown
      expect(screen.queryByText(/fatal raw network failure/i)).not.toBeInTheDocument();
      expect(screen.queryByText(/500/)).not.toBeInTheDocument();
    });

    it('shows calm card with last known data line when earlier data exists', async () => {
      let fail = false;
      const initialOverview = await mockSource.getOverview();

      const flapSource: Partial<DataSource> = {
        getOverview: vi.fn().mockImplementation(async () => {
          if (fail) {
            throw new Error('Raw socket disconnection');
          }
          return initialOverview;
        }),
        getSettings: vi.fn().mockResolvedValue(MOCK_SETTINGS),
        getIncident: vi.fn().mockResolvedValue(null),
      };

      renderWithSource(flapSource as DataSource);

      // Wait for first successful load
      expect(await screen.findByText('Front counter PC')).toBeInTheDocument();
      expect(screen.getByText(HEALTHY_HEADLINE)).toBeInTheDocument();

      // Now trigger failure on revalidation
      fail = true;
      await act(async () => {
        try {
          await testMutate('overview');
        } catch {
          // Expected rejection from SWR revalidate
        }
      });

      // Assert calm error card appears WITH "Showing the last known readings from..."
      expect(
        await screen.findByText('Mendro could not load the latest readings.')
      ).toBeInTheDocument();
      expect(screen.getByText(/showing the last known readings from/i)).toBeInTheDocument();

      // Earlier data is still visible
      expect(screen.getByText('Front counter PC')).toBeInTheDocument();
      expect(screen.getByText(HEALTHY_HEADLINE)).toBeInTheDocument();

      // No raw error text
      expect(screen.queryByText(/raw socket disconnection/i)).not.toBeInTheDocument();
    });
  });

  describe('Normal State Page Layout', () => {
    it('renders PageHeader with machine name, banner, 3 gauges, strip, and muted line', async () => {
      renderWithSource(mockSource);

      // PageHeader with machine name
      expect(await screen.findByRole('heading', { level: 1, name: 'Overview' })).toBeInTheDocument();
      expect(screen.getByText('Front counter PC')).toBeInTheDocument();

      // StatusBanner (starts healthy)
      expect(screen.getByText(HEALTHY_HEADLINE)).toBeInTheDocument();

      // 3 Gauges in a row
      const meters = screen.getAllByRole('meter');
      expect(meters).toHaveLength(3);
      expect(screen.getByRole('meter', { name: 'CPU use' })).toBeInTheDocument();
      expect(screen.getByRole('meter', { name: 'Memory use' })).toBeInTheDocument();
      expect(screen.getByRole('meter', { name: 'Disk use' })).toBeInTheDocument();

      // StatusStrip
      expect(screen.getByText('Online')).toBeInTheDocument();
      expect(screen.getByText('No alerts waiting')).toBeInTheDocument();
      expect(screen.getByText('Policy v1')).toBeInTheDocument();

      // Muted line
      expect(
        screen.getByText('The score chart, progress tracker and recent incidents arrive in the next task.')
      ).toBeInTheDocument();
    });
  });

  describe('Integration with MockSource and Scenarios', () => {
    it('S1: banner goes from healthy to incident and back to healthy upon resolution', async () => {
      renderWithSource(mockSource);

      expect(await screen.findByText(HEALTHY_HEADLINE)).toBeInTheDocument();

      // Inject S1
      await act(async () => {
        await mockSource.injectScenario('S1');
        await testMutate('overview');
      });

      // Banner reflects incident
      expect(await screen.findByText(INCIDENT_HEADLINE)).toBeInTheDocument();

      // Advance through planning, verifying, executing
      act(() => {
        driver.advance(15000);
      });
      await act(async () => {
        await testMutate('overview');
      });

      // Still incident in progress
      expect(screen.getByText(INCIDENT_HEADLINE)).toBeInTheDocument();

      // Advance to end of scenario S1 (duration 35s)
      act(() => {
        driver.advance(25000);
      });
      await act(async () => {
        await testMutate('overview');
      });

      // Resolved -> returns to healthy
      await waitFor(() => {
        expect(screen.getByText(HEALTHY_HEADLINE)).toBeInTheDocument();
      });
    });

    it('S4: ends on attention with deferred sentence and contact technician CTA', async () => {
      renderWithSource(mockSource);

      await screen.findByText(HEALTHY_HEADLINE);

      await act(async () => {
        await mockSource.injectScenario('S4');
        await testMutate('overview');
      });

      // Advance through S4 to completion (duration 30s)
      act(() => {
        driver.runToEnd();
      });
      await act(async () => {
        await testMutate(() => true);
      });

      // Ends on attention
      await waitFor(() => {
        expect(screen.getByText(ATTENTION_HEADLINE)).toBeInTheDocument();
      });

      expect(screen.getByText(ATTENTION_CAUSE_TEXT.deferred)).toBeInTheDocument();
      expect(screen.getByText(ATTENTION_CTA)).toBeInTheDocument();
    });

    it('S5: ends on attention with rolled_back sentence and contact technician CTA', async () => {
      renderWithSource(mockSource);

      await screen.findByText(HEALTHY_HEADLINE);

      await act(async () => {
        await mockSource.injectScenario('S5');
        await testMutate('overview');
      });

      // Advance through S5 to completion (duration 35s)
      act(() => {
        driver.runToEnd();
      });
      await act(async () => {
        await testMutate(() => true);
      });

      // Ends on attention with rolled back cause
      await waitFor(() => {
        expect(screen.getByText(ATTENTION_HEADLINE)).toBeInTheDocument();
      });

      expect(screen.getByText(ATTENTION_CAUSE_TEXT.rolled_back)).toBeInTheDocument();
      expect(screen.getByText(ATTENTION_CTA)).toBeInTheDocument();
    });

    it('S6: starts healthy, enters incident, and returns to healthy when cleared', async () => {
      renderWithSource(mockSource);

      await screen.findByText(HEALTHY_HEADLINE);

      await act(async () => {
        await mockSource.injectScenario('S6');
        await testMutate('overview');
      });

      expect(await screen.findByText(INCIDENT_HEADLINE)).toBeInTheDocument();

      // Advance through S6 to cleared (duration 25s)
      act(() => {
        driver.runToEnd();
      });
      await act(async () => {
        await testMutate('overview');
      });

      await waitFor(() => {
        expect(screen.getByText(HEALTHY_HEADLINE)).toBeInTheDocument();
      });
    });
  });
});
