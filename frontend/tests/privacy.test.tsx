import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import HomePage from '@/app/page';
import MachinePage from '@/app/machine/page';
import CountsPage from '@/app/counts/page';
import { DataProvider } from '@/data/provider';
import { MockSource } from '@/data/mock/MockSource';
import { FakeClock } from '@/lib/clock';
import { SWRConfig } from 'swr';

vi.mock('next/navigation', () => ({
  useRouter: () => ({
    push: vi.fn(),
    replace: vi.fn(),
    prefetch: vi.fn(),
  }),
  usePathname: () => '/',
  useSearchParams: () => ({
    get: (key: string) => (key === 'id' ? 'm-01' : null),
  }),
}));

describe('Privacy enforcement on remote pages', () => {
  let clock: FakeClock;
  let source: MockSource;

  beforeEach(() => {
    vi.stubEnv('NEXT_PUBLIC_MENDRO_VIEW', 'remote');
    vi.stubEnv('NEXT_PUBLIC_DATA_SOURCE', 'mock');
    clock = new FakeClock(1700000000);
    source = new MockSource({ clock, seed: 42 });
  });

  const renderWithProviders = (ui: React.ReactElement) => {
    return render(
      <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
        <DataProvider source={source} isMock={true}>
          {ui}
        </DataProvider>
      </SWRConfig>
    );
  };

  const assertPrivacyConstraints = (container: HTMLElement) => {
    const text = container.textContent || '';
    const html = container.innerHTML;

    // 1. No raw sensor readings (CPU, RAM, disk percentages)
    expect(text).not.toMatch(/\b\d+%\s*(?:cpu|ram|disk|memory|processor)/i);
    expect(text).not.toMatch(/\b(?:cpu|ram|disk|memory)\s*use\b/i);

    // 2. No anomaly scores
    expect(text).not.toMatch(/anomaly\s*score/i);
    expect(html).not.toMatch(/\banomaly_score\b/i);

    // 3. No verifier check names (C1..C6) or check details
    expect(text).not.toMatch(/\bC[1-6]\b/);
    expect(text).not.toMatch(
      /\b(?:valid_schema|problem_present|action_allowed|target_in_scope|target_safe|recovery_available)\b/
    );

    // 4. No evidence dictionaries or raw system paths
    expect(text).not.toMatch(/(?:\/tmp\/|\/var\/log|\/etc\/|C:\\)/i);
    expect(html).not.toMatch(/\{"path":/);

    // 5. No audit log entries
    expect(text).not.toMatch(/audit\s*(?:trail|log)/i);

    // 6. No interactive command buttons (Restart, Run fix, Clear, Demo inject, Settings save)
    const buttons = Array.from(container.querySelectorAll('button')).map((b) =>
      b.textContent?.trim().toLowerCase()
    );
    for (const btnText of buttons) {
      expect(btnText).not.toMatch(/\b(?:restart|run\s*fix|clear|inject|save|apply\s*fix)\b/i);
    }
  };

  it('enforces privacy constraints on Fleet page (/)', async () => {
    const { container } = renderWithProviders(<HomePage />);
    await screen.findByRole('heading', { level: 1, name: 'Machines' });
    assertPrivacyConstraints(container);
  });

  it('enforces privacy constraints on Machine detail page (/machine/?id=m-01)', async () => {
    const { container } = renderWithProviders(<MachinePage />);
    await screen.findByRole('heading', { level: 1, name: 'Front counter PC' });
    assertPrivacyConstraints(container);
  });

  it('enforces privacy constraints on Incident counts page (/counts/)', async () => {
    const { container } = renderWithProviders(<CountsPage />);
    await screen.findByRole('heading', { level: 1, name: 'Incident counts' });
    assertPrivacyConstraints(container);
  });
});
