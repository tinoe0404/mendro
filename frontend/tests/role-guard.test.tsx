import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { RoleGuard } from '@/components/remote/RoleGuard';
import { AuthProvider } from '@/auth';
import type { Auth, Account } from '@/auth/types';

const mockReplace = vi.fn();
let currentPathname = '/admin';

vi.mock('next/navigation', () => ({
  useRouter: () => ({
    push: vi.fn(),
    replace: mockReplace,
    prefetch: vi.fn(),
  }),
  usePathname: () => currentPathname,
}));

function createFakeAuth(account: Account | null, signedIn: boolean): Auth {
  return {
    isSignedIn: () => signedIn,
    getAccount: () => account,
    signIn: vi.fn(),
    signOut: vi.fn(),
  };
}

describe('RoleGuard (src/components/remote/RoleGuard.tsx)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.unstubAllEnvs();
    currentPathname = '/admin';
  });

  it('redirects to /login when require login is true and user is not signed in', () => {
    vi.stubEnv('NEXT_PUBLIC_REQUIRE_LOGIN', 'true');
    const auth = createFakeAuth(null, false);

    render(
      <AuthProvider auth={auth}>
        <RoleGuard>
          <div>Protected Content</div>
        </RoleGuard>
      </AuthProvider>
    );

    expect(screen.queryByText('Protected Content')).not.toBeInTheDocument();
    expect(mockReplace).toHaveBeenCalledWith('/login');
  });

  it('shows calm access denied card when owner opens an /admin route', () => {
    vi.stubEnv('NEXT_PUBLIC_REQUIRE_LOGIN', 'true');
    currentPathname = '/admin';
    const ownerAccount: Account = {
      id: 'o-1',
      name: 'Ndlovu Pharmacy',
      role: 'owner',
      customer_id: 'c-ndlovu',
    };
    const auth = createFakeAuth(ownerAccount, true);

    render(
      <AuthProvider auth={auth}>
        <RoleGuard>
          <div>Protected Content</div>
        </RoleGuard>
      </AuthProvider>
    );

    expect(screen.queryByText('Protected Content')).not.toBeInTheDocument();
    expect(screen.getByText('You do not have access to this page.')).toBeInTheDocument();
    const linkButton = screen.getByRole('link', { name: 'Go to your machines' });
    expect(linkButton).toBeInTheDocument();
    expect(linkButton).toHaveAttribute('href', '/');
  });

  it('redirects admin opening an owner route to /admin/ without flashing owner content', () => {
    vi.stubEnv('NEXT_PUBLIC_REQUIRE_LOGIN', 'true');
    currentPathname = '/';
    const adminAccount: Account = {
      id: 'a-1',
      name: 'Provider admin',
      role: 'admin',
      customer_id: null,
    };
    const auth = createFakeAuth(adminAccount, true);

    render(
      <AuthProvider auth={auth}>
        <RoleGuard>
          <div>Owner Protected Content</div>
        </RoleGuard>
      </AuthProvider>
    );

    expect(screen.queryByText('Owner Protected Content')).not.toBeInTheDocument();
    expect(mockReplace).toHaveBeenCalledWith('/admin/');
  });

  it('renders protected content when role is authorized', () => {
    vi.stubEnv('NEXT_PUBLIC_REQUIRE_LOGIN', 'true');
    currentPathname = '/admin';
    const adminAccount: Account = {
      id: 'a-1',
      name: 'Provider admin',
      role: 'admin',
      customer_id: null,
    };
    const auth = createFakeAuth(adminAccount, true);

    render(
      <AuthProvider auth={auth}>
        <RoleGuard>
          <div>Admin Content Rendered</div>
        </RoleGuard>
      </AuthProvider>
    );

    expect(screen.getByText('Admin Content Rendered')).toBeInTheDocument();
  });
});
