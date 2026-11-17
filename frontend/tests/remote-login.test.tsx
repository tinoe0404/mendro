import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import LoginPage from '@/app/login/page';
import { AuthProvider } from '@/auth';
import { MockAuth } from '@/auth/MockAuth';
import { FakeClock } from '@/lib/clock';
import { DataProvider } from '@/data/provider';
import { MockSource } from '@/data/mock/MockSource';

const mockReplace = vi.fn();

vi.mock('next/navigation', () => ({
  useRouter: () => ({
    push: vi.fn(),
    replace: mockReplace,
    prefetch: vi.fn(),
  }),
  usePathname: () => '/login',
  useSearchParams: () => new URLSearchParams(),
}));

describe('Remote Login page (/login/)', () => {
  let clock: FakeClock;
  let auth: MockAuth;
  let source: MockSource;

  beforeEach(() => {
    vi.stubEnv('NEXT_PUBLIC_MENDRO_VIEW', 'remote');
    vi.stubEnv('NEXT_PUBLIC_DATA_SOURCE', 'mock');
    sessionStorage.clear();
    mockReplace.mockClear();

    clock = new FakeClock(1700000000);
    auth = new MockAuth({ clock });
    source = new MockSource({ clock, seed: 42 });
  });

  const renderWithProviders = (isMock = true, activeAuth = auth) => {
    return render(
      <DataProvider source={source} isMock={isMock}>
        <AuthProvider auth={activeAuth}>
          <LoginPage />
        </AuthProvider>
      </DataProvider>
    );
  };

  it('renders wordmark, heading "Remote sign in", email and password inputs, and sign in button', () => {
    renderWithProviders();

    expect(screen.getByText('Mendro')).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: 'Remote sign in' })).toBeInTheDocument();
    expect(
      screen.getByText('Sign in to your Mendro account.')
    ).toBeInTheDocument();

    const emailInput = screen.getByLabelText(/email/i);
    expect(emailInput).toHaveAttribute('type', 'email');

    const passwordInput = screen.getByLabelText(/^password$/i);
    expect(passwordInput).toHaveAttribute('type', 'password');

    const submitBtn = screen.getByRole('button', { name: 'Sign in' });
    expect(submitBtn).toBeInTheDocument();
  });

  it('renders mock-only helper line in mock mode but not in live mode', () => {
    const { unmount } = renderWithProviders(true);
    expect(
      screen.getByText(
        'Demonstration build: any email and password work. Emails starting with admin sign in as the provider admin.'
      )
    ).toBeInTheDocument();
    unmount();

    vi.stubEnv('NEXT_PUBLIC_DATA_SOURCE', 'live');
    renderWithProviders(false);
    expect(
      screen.queryByText(/demonstration build/i)
    ).not.toBeInTheDocument();
  });

  it('signs in successfully navigating by role: owner to / and admin to /admin/', async () => {
    const { unmount } = renderWithProviders();

    const emailInput = screen.getByLabelText(/email/i);
    const passwordInput = screen.getByLabelText(/^password$/i);

    // 1. Admin login navigates to /admin/
    fireEvent.change(emailInput, { target: { value: 'admin@provider.com' } });
    fireEvent.change(passwordInput, { target: { value: 'any-password' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    await waitFor(() => {
      expect(mockReplace).toHaveBeenCalledWith('/admin/');
    });
    expect(auth.isSignedIn()).toBe(true);
    expect(auth.getAccount()?.role).toBe('admin');
    unmount();

    // 2. Owner login navigates to /
    auth.signOut();
    mockReplace.mockClear();
    renderWithProviders();

    const emailInputOwner = screen.getByLabelText(/email/i);
    const passwordInputOwner = screen.getByLabelText(/^password$/i);

    fireEvent.change(emailInputOwner, { target: { value: 'ndlovu@pharmacy.com' } });
    fireEvent.change(passwordInputOwner, { target: { value: 'any-password' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    await waitFor(() => {
      expect(mockReplace).toHaveBeenCalledWith('/');
    });
    expect(auth.isSignedIn()).toBe(true);
    expect(auth.getAccount()?.role).toBe('owner');
  });

  it('shows calm error message when email is invalid or password is "wrong"', async () => {
    renderWithProviders();

    const emailInput = screen.getByLabelText(/email/i);
    const passwordInput = screen.getByLabelText(/^password$/i);

    // Invalid email without '@'
    fireEvent.change(emailInput, { target: { value: 'invalid.email' } });
    fireEvent.change(passwordInput, { target: { value: 'valid-password' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    await waitFor(() => {
      expect(screen.getByText(/did not work/i)).toBeInTheDocument();
    });

    // Password "wrong"
    fireEvent.change(emailInput, { target: { value: 'user@example.com' } });
    fireEvent.change(passwordInput, { target: { value: 'wrong' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    await waitFor(() => {
      expect(screen.getByText(/did not work/i)).toBeInTheDocument();
    });
  });

  it('locks out after 5 consecutive failures, displays countdown, and re-enables button', async () => {
    renderWithProviders();

    const emailInput = screen.getByLabelText(/email/i);
    const passwordInput = screen.getByLabelText(/^password$/i);
    const submitBtn = screen.getByRole('button', { name: 'Sign in' });

    fireEvent.change(emailInput, { target: { value: 'user@example.com' } });

    for (let i = 0; i < 4; i++) {
      fireEvent.change(passwordInput, { target: { value: 'wrong' } });
      fireEvent.click(submitBtn);
      await screen.findByText(/that email or password did not work/i);
    }

    // 5th attempt triggers lock-out
    fireEvent.change(passwordInput, { target: { value: 'wrong' } });
    fireEvent.click(submitBtn);

    expect(
      await screen.findByText(/too many attempts\. try again in (?:30|29) seconds\./i)
    ).toBeInTheDocument();
    expect(submitBtn).toBeDisabled();

    // Advance clock past 30 seconds
    clock.advance(31);

    await waitFor(() => {
      expect(submitBtn).not.toBeDisabled();
    });
  });
});
