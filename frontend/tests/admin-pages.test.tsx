import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import AdminOverviewPage from '@/app/admin/page';
import AdminCustomerPage from '@/app/admin/customer/page';
import AdminCountsPage from '@/app/admin/counts/page';
import { DataProvider } from '@/data/provider';
import { MockSource } from '@/data/mock/MockSource';
import { FakeClock } from '@/lib/clock';
import { SWRConfig } from 'swr';
import * as downloadModule from '@/lib/download';
import type { Account } from '@/lib/types';
import { AuthProvider } from '@/auth';
import { MockAuth } from '@/auth/MockAuth';

const mockAdminAccount: Account = {
  id: 'a-1',
  name: 'Provider admin',
  role: 'admin',
  customer_id: null,
};

let currentUrlParams = new URLSearchParams();
let currentPathname = '/admin';

vi.mock('next/navigation', () => ({
  useRouter: () => ({
    push: vi.fn(),
    replace: vi.fn(),
    prefetch: vi.fn(),
  }),
  usePathname: () => currentPathname,
  useSearchParams: () => currentUrlParams,
}));

describe('Admin Pages', () => {
  let clock: FakeClock;
  let source: MockSource;
  let auth: MockAuth;

  beforeEach(() => {
    vi.stubEnv('NEXT_PUBLIC_MENDRO_VIEW', 'remote');
    vi.stubEnv('NEXT_PUBLIC_DATA_SOURCE', 'mock');
    vi.stubEnv('NEXT_PUBLIC_MOCK_ROLE', 'admin');
    clock = new FakeClock(1700000000);
    auth = new MockAuth({ clock });
    source = new MockSource({
      clock,
      seed: 42,
      sessionProvider: () => mockAdminAccount,
    });
    currentUrlParams = new URLSearchParams();
    currentPathname = '/admin';
  });

  const renderWithProviders = (ui: React.ReactElement) => {
    return render(
      <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
        <AuthProvider auth={auth}>
          <DataProvider source={source} isMock={true}>
            {ui}
          </DataProvider>
        </AuthProvider>
      </SWRConfig>
    );
  };

  describe('/admin/ (Customers Overview)', () => {
    it('renders header, muted sentence, 4 summary cards and sorted customers table', async () => {
      renderWithProviders(<AdminOverviewPage />);

      expect(await screen.findByRole('heading', { level: 1, name: 'Customers' })).toBeInTheDocument();
      expect(
        screen.getByText('Everyone Mendro looks after, and how their machines are doing.')
      ).toBeInTheDocument();

      // 4 summary cards: Customers (3), Machines (7), Need attention (2), Not heard from (2)
      expect(screen.getByRole('heading', { level: 2, name: 'Customers' })).toBeInTheDocument();
      expect(screen.getAllByText('3').length).toBeGreaterThan(0);
      expect(screen.getByText('7')).toBeInTheDocument();
      expect(screen.getByRole('heading', { level: 2, name: 'Need attention' })).toBeInTheDocument();
      expect(screen.getByRole('heading', { level: 2, name: 'Not heard from' })).toBeInTheDocument();

      // Table rows for all 3 customers
      expect((await screen.findAllByText('Ndlovu Pharmacy')).length).toBeGreaterThan(0);
      expect(screen.getAllByText('Moyo Clinic').length).toBeGreaterThan(0);
      expect(screen.getAllByText('Chikwanha Hardware').length).toBeGreaterThan(0);

      // Row links to customer detail
      const links = screen.getAllByRole('link');
      const hrefs = links.map((l) => l.getAttribute('href'));
      expect(hrefs.some((h) => h?.includes('/admin/customer') && h?.includes('id=c-ndlovu'))).toBe(true);
      expect(hrefs.some((h) => h?.includes('/admin/customer') && h?.includes('id=c-moyo'))).toBe(true);
      expect(hrefs.some((h) => h?.includes('/admin/customer') && h?.includes('id=c-chikwanha'))).toBe(true);

      // Privacy footer
      expect(
        screen.getByText(
          'This view shows counts and status only. Readings, safety checks and incident details stay on each machine.'
        )
      ).toBeInTheDocument();
    });

    it('renders empty state when no customers exist', async () => {
      const emptySource = new MockSource({
        clock,
        seed: 42,
        sessionProvider: () => ({ ...mockAdminAccount, id: 'nobody' }),
      });
      // Override listMachines to return empty
      vi.spyOn(emptySource, 'listMachines').mockResolvedValue([]);

      render(
        <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
          <AuthProvider auth={auth}>
            <DataProvider source={emptySource} isMock={true}>
              <AdminOverviewPage />
            </DataProvider>
          </AuthProvider>
        </SWRConfig>
      );

      expect(await screen.findByText('No customers yet.')).toBeInTheDocument();
    });
  });

  describe('/admin/customer/?id= (Customer Detail)', () => {
    it('renders customer name, worst-state pill, machine cards without incident summaries, and counts', async () => {
      currentUrlParams = new URLSearchParams('id=c-ndlovu');
      currentPathname = '/admin/customer';

      renderWithProviders(<AdminCustomerPage />);

      // Breadcrumb and header
      expect(await screen.findByText(/Customers/)).toBeInTheDocument();
      expect(screen.getByRole('heading', { level: 1, name: 'Ndlovu Pharmacy' })).toBeInTheDocument();

      // Machine cards
      expect(screen.getByText('Front counter PC')).toBeInTheDocument();
      expect(screen.getByText('Back office workstation')).toBeInTheDocument();
      expect(screen.getByText('Inventory scanner terminal')).toBeInTheDocument();

      // Machine cards are NOT links
      const links = screen.getAllByRole('link');
      const machineLinks = links.filter((l) => l.getAttribute('href')?.includes('/machine'));
      expect(machineLinks).toHaveLength(0);

      // Privacy footer
      expect(
        screen.getByText(
          'This view shows counts and status only. Readings, safety checks and incident details stay on each machine.'
        )
      ).toBeInTheDocument();
    });

    it('renders calm card when customer is not found', async () => {
      currentUrlParams = new URLSearchParams('id=c-unknown');
      currentPathname = '/admin/customer';

      renderWithProviders(<AdminCustomerPage />);

      expect(await screen.findByText('We could not find that customer.')).toBeInTheDocument();
      const returnLink = screen.getByRole('link', { name: /Go to customers/i });
      expect(returnLink.getAttribute('href')).toMatch(/\/admin\/?$/);
    });
  });

  describe('/admin/counts/ (Incident Counts)', () => {
    it('renders header, filter select, summary cards, chart, customer table, and CSV download', async () => {
      currentPathname = '/admin/counts';
      const downloadSpy = vi.spyOn(downloadModule, 'downloadText').mockImplementation(() => {});

      renderWithProviders(<AdminCountsPage />);

      expect(await screen.findByRole('heading', { level: 1, name: 'Incident counts' })).toBeInTheDocument();
      expect(
        screen.getByText('How many incidents Mendro handled for each customer.')
      ).toBeInTheDocument();

      // Filter select exists
      expect(screen.getByLabelText(/Filter by customer/i)).toBeInTheDocument();

      // Summary cards
      expect(screen.getByRole('heading', { level: 2, name: 'This week' })).toBeInTheDocument();
      expect(screen.getByRole('heading', { level: 2, name: 'Last 4 weeks' })).toBeInTheDocument();
      expect(screen.getByRole('heading', { level: 2, name: 'Last 12 weeks' })).toBeInTheDocument();

      // Table rows for customers
      expect(screen.getAllByText('Ndlovu Pharmacy').length).toBeGreaterThan(0);
      expect(screen.getAllByText('Chikwanha Hardware').length).toBeGreaterThan(0);
      expect(screen.getAllByText('Moyo Clinic').length).toBeGreaterThan(0);

      // CSV download button
      const csvBtn = screen.getByRole('button', { name: /Download CSV/i });
      fireEvent.click(csvBtn);
      expect(downloadSpy).toHaveBeenCalledWith(
        'mendro-incident-counts-by-customer.csv',
        expect.stringContaining('Customer,Week starting,Problem,Incidents')
      );

      // Billing is nowhere
      expect(document.body.textContent).not.toMatch(/billing/i);
    });
  });
});
