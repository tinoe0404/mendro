import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import LoginPage from '@/app/login/page';
import { AppShell } from '@/components/shell/AppShell';
import { MockAuth } from '@/auth/MockAuth';
import { AuthProvider } from '@/auth';
import { FakeClock } from '@/lib/clock';
import { DataProvider } from '@/data/provider';
import { MockSource } from '@/data/mock/MockSource';

const mockReplace = vi.fn();
vi.mock('next/navigation', () => ({
  useRouter: () => ({
    replace: mockReplace,
    push: vi.fn(),
  }),
  usePathname: () => '/login',
}));

describe('Login page (/login/)', () => {
  let clock: FakeClock;
  let auth: MockAuth;
  let source: MockSource;

  beforeEach(() => {
    sessionStorage.clear();
    clock = new FakeClock(1000);
    auth = new MockAuth({ clock });
    source = new MockSource({ clock });
    mockReplace.mockReset();
    vi.restoreAllMocks();
  });

  function renderLogin(isMock = true) {
    return render(
      <DataProvider source={source} isMock={isMock}>
        <AuthProvider auth={auth}>
          <LoginPage />
        </AuthProvider>
      </DataProvider>
    );
  }

  it('renders wordmark, heading, explanation, password field with show/hide toggle, and sign in button', () => {
    renderLogin(true);

    expect(screen.getByText('Mendro')).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: /sign in/i })).toBeInTheDocument();
    expect(
      screen.getByText(
        "This computer's dashboard is protected with a password set by your technician."
      )
    ).toBeInTheDocument();

    const passwordInput = screen.getByLabelText(/^password$/i);
    expect(passwordInput).toBeInTheDocument();
    expect(passwordInput).toHaveAttribute('type', 'password');

    const toggleButton = screen.getByRole('button', { name: /show password/i });
    expect(toggleButton).toHaveAttribute('aria-pressed', 'false');

    // Toggle to show password
    fireEvent.click(toggleButton);
    expect(passwordInput).toHaveAttribute('type', 'text');
    expect(toggleButton).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: /hide password/i })).toBeInTheDocument();

    // Toggle back
    fireEvent.click(toggleButton);
    expect(passwordInput).toHaveAttribute('type', 'password');

    // Sign in button
    expect(screen.getByRole('button', { name: /^sign in$/i })).toBeInTheDocument();

    // Mock helper line
    expect(
      screen.getByText('Demonstration build: any password works.')
    ).toBeInTheDocument();
  });

  it('does NOT render mock helper line in production live build', () => {
    renderLogin(false); // isMock = false

    expect(
      screen.queryByText('Demonstration build: any password works.')
    ).not.toBeInTheDocument();
  });

  it('signs in successfully with non-empty password, Enter key submits, and redirects to / with replace', async () => {
    renderLogin(true);

    const passwordInput = screen.getByLabelText(/^password$/i);
    fireEvent.change(passwordInput, { target: { value: 'mypassword' } });
    fireEvent.submit(passwordInput.closest('form')!);

    await waitFor(() => {
      expect(mockReplace).toHaveBeenCalledWith('/');
    });
    expect(auth.isSignedIn()).toBe(true);
  });

  it('shows calm error message and sets aria-invalid when password is wrong', async () => {
    renderLogin(true);

    const passwordInput = screen.getByLabelText(/^password$/i);
    const submitBtn = screen.getByRole('button', { name: /^sign in$/i });

    fireEvent.change(passwordInput, { target: { value: 'wrong' } });
    fireEvent.click(submitBtn);

    expect(
      await screen.findByText('That password did not work.')
    ).toBeInTheDocument();
    expect(passwordInput).toHaveAttribute('aria-invalid', 'true');

    // Live region announces error
    const liveRegion = screen.getByText('That password did not work.').closest('[aria-live="polite"]');
    expect(liveRegion).toBeInTheDocument();
  });

  it('locks out after 5 consecutive failures, shows countdown, and re-enables button when ended', async () => {
    renderLogin(true);

    const passwordInput = screen.getByLabelText(/^password$/i);
    const submitBtn = screen.getByRole('button', { name: /^sign in$/i });

    for (let i = 0; i < 4; i++) {
      fireEvent.change(passwordInput, { target: { value: 'wrong' } });
      fireEvent.click(submitBtn);
      await screen.findByText('That password did not work.');
    }

    // 5th attempt triggers lock-out
    fireEvent.change(passwordInput, { target: { value: 'wrong' } });
    fireEvent.click(submitBtn);

    expect(
      await screen.findByText(/too many attempts\. try again in (?:30|29) seconds\./i)
    ).toBeInTheDocument();
    expect(submitBtn).toBeDisabled();

    // Advance clock by 30 seconds
    clock.advance(30);

    // Live countdown update or re-check
    await waitFor(() => {
      expect(submitBtn).toBeEnabled();
    });
  });

  it('AppShell renders bare layout with skip link and main, but no sidebar or top bar on /login/', () => {
    render(
      <AppShell view="local" currentPath="/login">
        <LoginPage />
      </AppShell>
    );

    // Skip to content link is present
    expect(screen.getByRole('link', { name: /skip to content/i })).toBeInTheDocument();

    // Main landmark is present
    expect(screen.getByRole('main')).toBeInTheDocument();

    // No navigation landmark or mobile menu button
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /open menu/i })).not.toBeInTheDocument();
  });
});
