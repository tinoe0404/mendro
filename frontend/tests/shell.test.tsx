import React from 'react';
import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { Navigation } from '@/components/shell/Navigation';
import { AppShell } from '@/components/shell/AppShell';

describe('Navigation component', () => {
  it('renders all local links and no remote links in local mode', () => {
    render(<Navigation view="local" />);

    // Verify local links exist
    expect(screen.getByRole('link', { name: /overview/i })).toHaveAttribute('href', '/');
    expect(screen.getByRole('link', { name: /incidents/i })).toHaveAttribute('href', '/incidents');
    expect(screen.getByRole('link', { name: /incident detail/i })).toHaveAttribute('href', '/incident');
    expect(screen.getByRole('link', { name: /alerts/i })).toHaveAttribute('href', '/alerts');
    expect(screen.getByRole('link', { name: /settings/i })).toHaveAttribute('href', '/settings');
    expect(screen.getByRole('link', { name: /demo/i })).toHaveAttribute('href', '/demo');
    expect(screen.getByRole('link', { name: /login/i })).toHaveAttribute('href', '/login');

    // Remote links must NOT be present
    expect(screen.queryByRole('link', { name: /machine/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /counts/i })).not.toBeInTheDocument();
  });

  it('renders all remote links and no local links in remote mode', () => {
    render(<Navigation view="remote" />);

    // Verify remote links exist
    expect(screen.getByRole('link', { name: /fleet/i })).toHaveAttribute('href', '/');
    expect(screen.getByRole('link', { name: /machine/i })).toHaveAttribute('href', '/machine');
    expect(screen.getByRole('link', { name: /counts/i })).toHaveAttribute('href', '/counts');

    // Local-only links must NOT be present
    expect(screen.queryByRole('link', { name: /incidents/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /alerts/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /settings/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /demo/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /login/i })).not.toBeInTheDocument();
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

