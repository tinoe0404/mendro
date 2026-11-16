import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { Navigation } from '@/components/shell/Navigation';
import { AppShell } from '@/components/shell/AppShell';
import * as useSettingsModule from '@/hooks/useSettings';

describe('Navigation component', () => {
  it('renders local links without Demo when demo_mode is false or loading', () => {
    vi.spyOn(useSettingsModule, 'useSettings').mockReturnValue({
      data: undefined, // loading
      error: undefined,
      isLoading: true,
      mutate: vi.fn(),
    });

    const { rerender } = render(<Navigation view="local" />);

    // Verify local links exist
    expect(screen.getByRole('link', { name: /overview/i })).toHaveAttribute('href', '/');
    expect(screen.getByRole('link', { name: /incidents/i })).toHaveAttribute('href', '/incidents');
    expect(screen.getByRole('link', { name: /alerts/i })).toHaveAttribute('href', '/alerts');
    expect(screen.getByRole('link', { name: /settings/i })).toHaveAttribute('href', '/settings');

    expect(screen.getByRole('link', { name: /incident detail/i })).toHaveAttribute('href', '/incident');

    // /login has nav: false so must NOT be in the navigation links
    expect(screen.queryByRole('link', { name: /login/i })).not.toBeInTheDocument();

    // Demo must NOT be shown while loading
    expect(screen.queryByRole('link', { name: /demo/i })).not.toBeInTheDocument();

    // When settings load with demo_mode: false
    vi.spyOn(useSettingsModule, 'useSettings').mockReturnValue({
      data: { demo_mode: false } as any,
      error: undefined,
      isLoading: false,
      mutate: vi.fn(),
    });

    rerender(<Navigation view="local" />);
    expect(screen.queryByRole('link', { name: /demo/i })).not.toBeInTheDocument();
  });

  it('renders Demo link with active highlight and proper keyboard order when demo_mode is true', () => {
    vi.spyOn(useSettingsModule, 'useSettings').mockReturnValue({
      data: { demo_mode: true } as any,
      error: undefined,
      isLoading: false,
      mutate: vi.fn(),
    });

    render(<Navigation view="local" currentPath="/demo" />);

    const demoLink = screen.getByRole('link', { name: /demo/i });
    expect(demoLink).toBeInTheDocument();
    expect(demoLink).toHaveAttribute('href', '/demo');
    expect(demoLink).toHaveAttribute('aria-current', 'page');
    expect(demoLink.className).toContain('bg-blue-100');

    // Verify keyboard / DOM order: Overview -> Incidents -> Alerts -> Settings -> Demo
    const links = screen.getAllByRole('link');
    const hrefs = links.map((l) => l.getAttribute('href'));
    expect(hrefs).toEqual([
      '/',
      '/incidents',
      '/incident',
      '/alerts',
      '/settings',
      '/demo',
    ]);
  });

  it('renders all remote links and no local links in remote mode', () => {
    render(<Navigation view="remote" />);

    // Verify remote links exist (only nav: true routes: / "Machines" and /counts "Incident counts")
    expect(screen.getByRole('link', { name: /machines/i })).toHaveAttribute('href', '/');
    expect(screen.getByRole('link', { name: /incident counts/i })).toHaveAttribute('href', '/counts');

    // /machine and /login have nav: false so must NOT be in navigation
    expect(screen.queryByRole('link', { name: /^machine$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /login/i })).not.toBeInTheDocument();

    // Local-only links must NOT be present
    expect(screen.queryByRole('link', { name: /incidents/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /alerts/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /settings/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /demo/i })).not.toBeInTheDocument();
  });
});

describe('AppShell component', () => {
  it('renders children with navigation', () => {
    render(
      <AppShell view="local">
        <main>
          <h1>Test Content</h1>
        </main>
      </AppShell>
    );

    expect(screen.getByRole('heading', { level: 1, name: /test content/i })).toBeInTheDocument();
    expect(screen.getByRole('navigation')).toBeInTheDocument();
  });
});

