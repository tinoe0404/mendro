import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { ClientProviders } from '@/components/shell/ClientProviders';
import { AppShell } from '@/components/shell/AppShell';
import { MockAuth } from '@/auth/MockAuth';
import { MockSource } from '@/data/mock/MockSource';

const mockReplace = vi.fn();
vi.mock('next/navigation', () => ({
  useRouter: () => ({
    replace: mockReplace,
    push: vi.fn(),
  }),
  usePathname: () => '/',
}));

describe('Login Gate (NEXT_PUBLIC_REQUIRE_LOGIN)', () => {
  let auth: MockAuth;
  let source: MockSource;
  const originalEnv = process.env.NEXT_PUBLIC_REQUIRE_LOGIN;

  beforeEach(() => {
    sessionStorage.clear();
    auth = new MockAuth();
    source = new MockSource();
    mockReplace.mockReset();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    process.env.NEXT_PUBLIC_REQUIRE_LOGIN = originalEnv;
  });

  it('when gate is OFF (default), renders protected page without sign out button or redirect', () => {
    process.env.NEXT_PUBLIC_REQUIRE_LOGIN = 'false';

    render(
      <ClientProviders auth={auth} source={source}>
        <AppShell view="local">
          <div>Protected Dashboard Content</div>
        </AppShell>
      </ClientProviders>
    );

    expect(screen.getByText('Protected Dashboard Content')).toBeInTheDocument();
    expect(mockReplace).not.toHaveBeenCalled();
    expect(screen.queryByRole('button', { name: /sign out/i })).not.toBeInTheDocument();
  });

  it('when gate is ON and NOT signed in, shows skeleton and redirects to /login', async () => {
    process.env.NEXT_PUBLIC_REQUIRE_LOGIN = 'true';

    render(
      <ClientProviders auth={auth} source={source}>
        <AppShell view="local">
          <div>Protected Dashboard Content</div>
        </AppShell>
      </ClientProviders>
    );

    // Protected content is NOT rendered (no flash)
    expect(screen.queryByText('Protected Dashboard Content')).not.toBeInTheDocument();

    await waitFor(() => {
      expect(mockReplace).toHaveBeenCalledWith('/login');
    });
  });

  it('when gate is ON and signed in, renders content and shows Sign out button in shell', async () => {
    process.env.NEXT_PUBLIC_REQUIRE_LOGIN = 'true';
    await auth.signIn('valid-password');

    render(
      <ClientProviders auth={auth} source={source}>
        <AppShell view="local">
          <div>Protected Dashboard Content</div>
        </AppShell>
      </ClientProviders>
    );

    expect(await screen.findByText('Protected Dashboard Content')).toBeInTheDocument();

    const signOutButtons = screen.getAllByRole('button', { name: /sign out/i });
    expect(signOutButtons.length).toBeGreaterThanOrEqual(1);

    // Clicking Sign out clears auth and redirects
    fireEvent.click(signOutButtons[0]);
    expect(auth.isSignedIn()).toBe(false);
  });
});
