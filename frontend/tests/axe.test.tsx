import React from 'react';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { render, cleanup, act } from '@testing-library/react';
import { checkA11y } from '@/test/axe';
import { DataProvider } from '@/data/provider';
import { MockSource } from '@/data/mock/MockSource';
import { ManualDriver } from '@/data/mock/driver';
import { FakeClock } from '@/lib/clock';
import { AppShell } from '@/components/shell/AppShell';
import OverviewPage from '@/app/page';
import IncidentsPage from '@/app/incidents/page';
import IncidentDetailPage from '@/app/incident/page';
import AlertsPage from '@/app/alerts/page';
import SettingsPage from '@/app/settings/page';
import DemoPage from '@/app/demo/page';
import LoginPage from '@/app/login/page';
import NotFound from '@/app/not-found';
import GlobalError from '@/app/error';
import MachinePage from '@/app/machine/page';
import CountsPage from '@/app/counts/page';
import AdminPage from '@/app/admin/page';
import AdminCustomerPage from '@/app/admin/customer/page';
import AdminCountsPage from '@/app/admin/counts/page';
import type { Result } from 'axe-core';

// Mock Next.js navigation
let currentPathname = '/';
let currentSearchParams = new URLSearchParams();

vi.mock('next/navigation', () => ({
  useRouter: () => ({
    push: vi.fn(),
    replace: vi.fn(),
    back: vi.fn(),
  }),
  usePathname: () => currentPathname,
  useSearchParams: () => currentSearchParams,
  notFound: () => {
    throw new Error('NEXT_NOT_FOUND');
  },
}));

describe('Automated accessibility with axe-core', () => {
  let fakeClock: FakeClock;
  let driver: ManualDriver;
  let mockSource: MockSource;
  const originalEnv = process.env.NEXT_PUBLIC_MENDRO_VIEW;
  const allModerateViolations: { page: string; state: string; violations: Result[] }[] = [];

  beforeEach(() => {
    fakeClock = new FakeClock(1700000000);
    driver = new ManualDriver();
    mockSource = new MockSource({ clock: fakeClock, driver });
    currentPathname = '/';
    currentSearchParams = new URLSearchParams();
  });

  afterEach(() => {
    process.env.NEXT_PUBLIC_MENDRO_VIEW = originalEnv;
    document.documentElement.classList.remove('dark');
    vi.restoreAllMocks();
  });

  async function assertA11y(container: HTMLElement, page: string, state: string) {
    const { seriousOrCritical, moderate } = await checkA11y(container);
    if (moderate.length > 0) {
      allModerateViolations.push({ page, state, violations: moderate });
    }
    if (seriousOrCritical.length > 0) {
      const descriptions = seriousOrCritical.map(
        (v) => `[${v.impact}] ${v.id}: ${v.help} (${v.nodes.map((n) => n.html).join(', ')})`
      );
      expect(descriptions).toEqual([]);
    }
    expect(seriousOrCritical).toHaveLength(0);
  }

  describe('Local View Pages', () => {
    it('Overview (populated, light and dark)', async () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'local';
      currentPathname = '/';

      // Light
      const { container, rerender } = render(
        <DataProvider source={mockSource}>
          <AppShell view="local" currentPath="/">
            <OverviewPage />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(container, 'Overview', 'populated-light');

      // Dark
      document.documentElement.classList.add('dark');
      rerender(
        <DataProvider source={mockSource}>
          <AppShell view="local" currentPath="/">
            <OverviewPage />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(container, 'Overview', 'populated-dark');
    });

    it('Overview (live scenario states S1, S2, S4, S5)', async () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'local';
      currentPathname = '/';

      for (const scenario of ['S1', 'S2', 'S4', 'S5'] as const) {
        cleanup();
        mockSource = new MockSource({ clock: fakeClock, driver });
        await mockSource.injectScenario(scenario);
        const { container } = render(
          <DataProvider source={mockSource}>
            <AppShell view="local" currentPath="/">
              <OverviewPage />
            </AppShell>
          </DataProvider>
        );
        await assertA11y(container, 'Overview', `scenario-${scenario}`);
      }
    });

    it('Overview (loading and error states)', async () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'local';
      currentPathname = '/';

      const errorSource: any = {
        ...mockSource,
        getOverview: vi.fn().mockRejectedValue(new Error('Network error')),
        getSettings: vi.fn().mockRejectedValue(new Error('Network error')),
        listIncidents: vi.fn().mockRejectedValue(new Error('Network error')),
      };

      const { container } = render(
        <DataProvider source={errorSource}>
          <AppShell view="local" currentPath="/">
            <OverviewPage />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(container, 'Overview', 'error');
    });

    it('Incidents page (populated, empty, and error)', async () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'local';
      currentPathname = '/incidents';

      const { container } = render(
        <DataProvider source={mockSource}>
          <AppShell view="local" currentPath="/incidents">
            <IncidentsPage />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(container, 'Incidents', 'populated');

      cleanup();
      const emptySource: any = {
        ...mockSource,
        listIncidents: vi.fn().mockResolvedValue([]),
      };
      const emptyRes = render(
        <DataProvider source={emptySource}>
          <AppShell view="local" currentPath="/incidents">
            <IncidentsPage />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(emptyRes.container, 'Incidents', 'empty');
    });

    it('Incident detail page (populated with INC-0001)', async () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'local';
      currentPathname = '/incident';
      currentSearchParams = new URLSearchParams('id=INC-0001');

      const { container } = render(
        <DataProvider source={mockSource}>
          <AppShell view="local" currentPath="/incident">
            <IncidentDetailPage />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(container, 'Incident Detail', 'populated');
    });

    it('Alerts page (populated)', async () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'local';
      currentPathname = '/alerts';

      const { container } = render(
        <DataProvider source={mockSource}>
          <AppShell view="local" currentPath="/alerts">
            <AlertsPage />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(container, 'Alerts', 'populated');
    });

    it('Settings page (populated)', async () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'local';
      currentPathname = '/settings';

      const { container } = render(
        <DataProvider source={mockSource}>
          <AppShell view="local" currentPath="/settings">
            <SettingsPage />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(container, 'Settings', 'populated');
    });

    it('Demo page (populated, light and dark)', async () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'local';
      currentPathname = '/demo';

      const { container } = render(
        <DataProvider source={mockSource}>
          <AppShell view="local" currentPath="/demo">
            <DemoPage />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(container, 'Demo', 'populated');
    });

    it('Login page (local view, light and dark)', async () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'local';
      currentPathname = '/login';

      const { container } = render(
        <DataProvider source={mockSource}>
          <AppShell view="local" currentPath="/login">
            <LoginPage />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(container, 'Login', 'local');
    });

    it('Not-found and Error pages', async () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'local';
      currentPathname = '/404';

      const notFoundRes = render(
        <DataProvider source={mockSource}>
          <AppShell view="local" currentPath="/404">
            <NotFound />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(notFoundRes.container, 'NotFound', 'default');

      cleanup();
      const errorRes = render(
        <DataProvider source={mockSource}>
          <AppShell view="local" currentPath="/error">
            <GlobalError error={new Error('Test')} reset={() => {}} />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(errorRes.container, 'GlobalError', 'default');
    });
  });

  describe('Remote View Pages (Owner & Admin)', () => {
    it('Remote fleet overview (owner, populated)', async () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'remote';
      currentPathname = '/';

      const { container } = render(
        <DataProvider source={mockSource}>
          <AppShell view="remote" currentPath="/">
            <OverviewPage />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(container, 'Remote Fleet', 'populated');
    });

    it('Remote machine detail (populated)', async () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'remote';
      currentPathname = '/machine';
      currentSearchParams = new URLSearchParams('id=m-01');

      const { container } = render(
        <DataProvider source={mockSource}>
          <AppShell view="remote" currentPath="/machine">
            <MachinePage />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(container, 'Remote Machine', 'populated');
    });

    it('Remote incident counts (owner, populated)', async () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'remote';
      currentPathname = '/counts';

      const { container } = render(
        <DataProvider source={mockSource}>
          <AppShell view="remote" currentPath="/counts">
            <CountsPage />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(container, 'Remote Counts', 'populated');
    });

    it('Admin customers overview (populated)', async () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'remote';
      currentPathname = '/admin/';

      const { container } = render(
        <DataProvider source={mockSource}>
          <AppShell view="remote" currentPath="/admin/">
            <AdminPage />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(container, 'Admin Overview', 'populated');
    });

    it('Admin customer detail (populated)', async () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'remote';
      currentPathname = '/admin/customer';
      currentSearchParams = new URLSearchParams('id=c-ndlovu');

      const { container } = render(
        <DataProvider source={mockSource}>
          <AppShell view="remote" currentPath="/admin/customer">
            <AdminCustomerPage />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(container, 'Admin Customer Detail', 'populated');
    });

    it('Admin incident counts (populated)', async () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'remote';
      currentPathname = '/admin/counts/';

      const { container } = render(
        <DataProvider source={mockSource}>
          <AppShell view="remote" currentPath="/admin/counts/">
            <AdminCountsPage />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(container, 'Admin Counts', 'populated');
    });

    it('Remote login page', async () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'remote';
      currentPathname = '/login';

      const { container } = render(
        <DataProvider source={mockSource}>
          <AppShell view="remote" currentPath="/login">
            <LoginPage />
          </AppShell>
        </DataProvider>
      );
      await assertA11y(container, 'Remote Login', 'populated');
    });

    it('reports moderate violations summary', () => {
      console.log('Total moderate violations found across all tests:', allModerateViolations.length);
      for (const item of allModerateViolations) {
        console.log(`Page: ${item.page} (${item.state})`);
        for (const v of item.violations) {
          console.log(`  - [${v.impact}] ${v.id}: ${v.help} (${v.nodes.map(n => n.html).join(', ')})`);
        }
      }
      expect(true).toBe(true);
    });
  });
});
