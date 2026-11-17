import React from 'react';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { render, screen, cleanup, act } from '@testing-library/react';
import fs from 'fs';
import path from 'path';
import { DataProvider } from '@/data/provider';
import { MockSource } from '@/data/mock/MockSource';
import { ManualDriver } from '@/data/mock/driver';
import { FakeClock } from '@/lib/clock';
import { AppShell } from '@/components/shell/AppShell';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Switch } from '@/components/ui/Switch';
import { Tabs } from '@/components/ui/Tabs';
import { StatusBanner } from '@/components/overview/StatusBanner';
import { VerifierPanel } from '@/components/incident/VerifierPanel';
import { OutcomeCard } from '@/components/incident/OutcomeCard';
import { OfflineBanner } from '@/components/alerts/OfflineBanner';
import OverviewPage from '@/app/page';
import IncidentsPage from '@/app/incidents/page';
import IncidentDetailPage from '@/app/incident/page';
import AlertsPage from '@/app/alerts/page';
import SettingsPage from '@/app/settings/page';
import DemoPage from '@/app/demo/page';
import LoginPage from '@/app/login/page';
import NotFound from '@/app/not-found';
import GlobalError from '@/app/error';
import CountsPage from '@/app/counts/page';
import MachinePage from '@/app/machine/page';
import AdminPage from '@/app/admin/page';
import AdminCustomerPage from '@/app/admin/customer/page';
import AdminCountsPage from '@/app/admin/counts/page';
import type { Incident } from '@/lib/types';

// Mock Next.js navigation hooks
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

describe('Structure and keyboard accessibility tests', () => {
  let fakeClock: FakeClock;
  let driver: ManualDriver;
  let mockSource: MockSource;
  const originalEnv = process.env.NEXT_PUBLIC_MENDRO_VIEW;

  beforeEach(() => {
    fakeClock = new FakeClock(1700000000);
    driver = new ManualDriver();
    mockSource = new MockSource({ clock: fakeClock, driver });
    currentPathname = '/';
    currentSearchParams = new URLSearchParams();
  });

  afterEach(() => {
    cleanup();
    process.env.NEXT_PUBLIC_MENDRO_VIEW = originalEnv;
    vi.restoreAllMocks();
  });

  const pageRenders: { name: string; view: 'local' | 'remote'; path: string; search?: string; render: () => React.ReactElement }[] = [
    { name: 'Local Overview', view: 'local', path: '/', render: () => <OverviewPage /> },
    { name: 'Incidents List', view: 'local', path: '/incidents', render: () => <IncidentsPage /> },
    { name: 'Incident Detail', view: 'local', path: '/incident', search: 'id=INC-0001', render: () => <IncidentDetailPage /> },
    { name: 'Alerts', view: 'local', path: '/alerts', render: () => <AlertsPage /> },
    { name: 'Settings', view: 'local', path: '/settings', render: () => <SettingsPage /> },
    { name: 'Demo', view: 'local', path: '/demo', render: () => <DemoPage /> },
    { name: 'Login (local)', view: 'local', path: '/login', render: () => <LoginPage /> },
    { name: 'Not Found', view: 'local', path: '/404', render: () => <NotFound /> },
    { name: 'Error Boundary', view: 'local', path: '/error', render: () => <GlobalError error={new Error('Test')} reset={() => {}} /> },
    { name: 'Remote Fleet', view: 'remote', path: '/', render: () => <OverviewPage /> },
    { name: 'Remote Machine Detail', view: 'remote', path: '/machine', search: 'id=m-01', render: () => <MachinePage /> },
    { name: 'Remote Counts', view: 'remote', path: '/counts', render: () => <CountsPage /> },
    { name: 'Admin Customers', view: 'remote', path: '/admin/', render: () => <AdminPage /> },
    { name: 'Admin Customer Detail', view: 'remote', path: '/admin/customer', search: 'id=c-ndlovu', render: () => <AdminCustomerPage /> },
    { name: 'Admin Counts', view: 'remote', path: '/admin/counts/', render: () => <AdminCountsPage /> },
    { name: 'Remote Login', view: 'remote', path: '/login', render: () => <LoginPage /> },
  ];

  describe('Heading structure & landmarks across all pages', () => {
    for (const page of pageRenders) {
      it(`${page.name}: exactly one h1, no skipped heading levels, and single main landmark`, () => {
        cleanup();
        process.env.NEXT_PUBLIC_MENDRO_VIEW = page.view;
        process.env.NEXT_PUBLIC_MOCK_ROLE = page.path.startsWith('/admin') ? 'admin' : 'owner';
        currentPathname = page.path;
        currentSearchParams = new URLSearchParams(page.search || '');

        const { container } = render(
          <DataProvider source={mockSource}>
            <AppShell view={page.view} currentPath={page.path}>
              {page.render()}
            </AppShell>
          </DataProvider>
        );

        // 1. Exactly one h1
        const h1s = container.querySelectorAll('h1');
        expect(h1s).toHaveLength(1);

        // 2. Landmarks: nav or header present, single main
        const mains = container.querySelectorAll('main');
        expect(mains).toHaveLength(1);
        expect(mains[0]).toHaveAttribute('id', 'main-content');

        // 3. Headings never skip a level (e.g. h1 -> h3 without h2)
        const headings = Array.from(container.querySelectorAll('h1, h2, h3, h4, h5, h6'));
        let maxLevelSoFar = 0;
        for (const h of headings) {
          const level = parseInt(h.tagName.substring(1), 10);
          if (maxLevelSoFar > 0) {
            // Cannot jump more than 1 level deeper than previous level seen
            expect(level).toBeLessThanOrEqual(maxLevelSoFar + 1);
          }
          maxLevelSoFar = Math.max(maxLevelSoFar, level);
        }

        // 4. No positive tabindex
        const positiveTabIndices = container.querySelectorAll('[tabindex]:not([tabindex="-1"]):not([tabindex="0"])');
        expect(positiveTabIndices).toHaveLength(0);
      });
    }
  });

  describe('Skip link and keyboard navigation', () => {
    it('skip link is the first link in DOM and targets #main-content', () => {
      const { container } = render(
        <DataProvider source={mockSource}>
          <AppShell view="local" currentPath="/">
            <div>Content</div>
          </AppShell>
        </DataProvider>
      );

      const skipLink = screen.getByRole('link', { name: 'Skip to content' });
      expect(skipLink).toBeInTheDocument();
      expect(skipLink).toHaveAttribute('href', '#main-content');

      const allLinks = container.querySelectorAll('a');
      expect(allLinks[0]).toBe(skipLink);
    });

    it('every interactive element has an accessible name', () => {
      const { container } = render(
        <DataProvider source={mockSource}>
          <AppShell view="local" currentPath="/">
            <OverviewPage />
          </AppShell>
        </DataProvider>
      );

      const buttons = Array.from(container.querySelectorAll('button'));
      for (const btn of buttons) {
        const name = btn.getAttribute('aria-label') || btn.textContent?.trim();
        expect(name).toBeTruthy();
      }

      const links = Array.from(container.querySelectorAll('a'));
      for (const link of links) {
        const name = link.getAttribute('aria-label') || link.textContent?.trim();
        expect(name).toBeTruthy();
      }
    });

    it('focus-ring style is applied through shared UI components', () => {
      const { container } = render(
        <div>
          <Button variant="primary">Button Test</Button>
          <Input placeholder="Input Test" />
          <Select options={[{ value: '1', label: 'One' }]} />
          <Switch checked={false} onCheckedChange={() => {}} label="Switch Test" />
          <Tabs
            items={[
              { id: 't1', label: 'Tab 1', content: <div>Panel 1</div> },
              { id: 't2', label: 'Tab 2', content: <div>Panel 2</div> },
            ]}
          />
        </div>
      );

      const focusElements = container.querySelectorAll(
        'button, input, select'
      );
      for (const el of Array.from(focusElements)) {
        expect(el.className).toContain('focus-visible:ring-blue-300');
      }
    });

    it('focus moves to h1 on route change', async () => {
      vi.useFakeTimers();
      const { rerender } = render(
        <DataProvider source={mockSource}>
          <AppShell view="local" currentPath="/">
            <h1>Page 1</h1>
          </AppShell>
        </DataProvider>
      );

      act(() => {
        vi.advanceTimersByTime(100);
      });

      const h1First = screen.getByRole('heading', { level: 1, name: 'Page 1' });
      expect(document.activeElement).toBe(h1First);

      // Route change
      rerender(
        <DataProvider source={mockSource}>
          <AppShell view="local" currentPath="/incidents">
            <h1>Page 2</h1>
          </AppShell>
        </DataProvider>
      );

      act(() => {
        vi.advanceTimersByTime(100);
      });

      const h1Second = screen.getByRole('heading', { level: 1, name: 'Page 2' });
      expect(document.activeElement).toBe(h1Second);
      vi.useRealTimers();
    });
  });

  describe('Reduced motion stylesheet assertions', () => {
    it('disables banner pulse and transitions under prefers-reduced-motion: reduce', () => {
      const cssPath = path.resolve(__dirname, '../src/app/globals.css');
      const cssContent = fs.readFileSync(cssPath, 'utf8');

      expect(cssContent).toContain('@media (prefers-reduced-motion: reduce)');
      expect(cssContent).toContain('animation: none');
      expect(cssContent).toContain('transition-duration: 0.01ms');
    });
  });

  describe('Aria-live regions configuration', () => {
    it('StatusBanner has role="status" and aria-live="polite"', () => {
      const { container } = render(<StatusBanner health="healthy" />);
      const statusEl = container.querySelector('[role="status"]');
      expect(statusEl).toBeInTheDocument();
      expect(statusEl).toHaveAttribute('aria-live', 'polite');
    });

    it('VerifierPanel verdict banner has role="status" and aria-live="polite"', () => {
      const mockIncident: Incident = {
        id: 'INC-0001',
        status: 'resolved',
        fault_type: 'disk_temp_files',
        opened_at: 1700000000,
        closed_at: 1700000060,
        plans: [],
        decisions: [
          {
            verdict: 'APPROVE',
            results: [],
            policy_version: '1.0',
            decided_at: 1700000010,
          },
        ],
        execution: null,
        explanation: 'Cleaned files',
        notifications: [],
        audit: [],
      };
      const { container } = render(<VerifierPanel incident={mockIncident} />);
      const statusEl = container.querySelector('[role="status"]');
      expect(statusEl).toBeInTheDocument();
      expect(statusEl).toHaveAttribute('aria-live', 'polite');
    });

    it('OutcomeCard has role="status" and aria-live="polite"', () => {
      const mockIncident: Incident = {
        id: 'INC-0001',
        status: 'resolved',
        fault_type: 'disk_temp_files',
        opened_at: 1700000000,
        closed_at: 1700000060,
        plans: [],
        decisions: [],
        execution: null,
        explanation: 'Cleaned files',
        notifications: [],
        audit: [],
      };
      const { container } = render(<OutcomeCard incident={mockIncident} />);
      const statusEl = container.querySelector('[role="status"]');
      expect(statusEl).toBeInTheDocument();
      expect(statusEl).toHaveAttribute('aria-live', 'polite');
    });

    it('OfflineBanner has role="status" and aria-live="polite"', () => {
      const { container } = render(<OfflineBanner connectivity="offline" queuedCount={2} />);
      const statusEl = container.querySelector('[role="status"]');
      expect(statusEl).toBeInTheDocument();
      expect(statusEl).toHaveAttribute('aria-live', 'polite');
    });
  });
});
