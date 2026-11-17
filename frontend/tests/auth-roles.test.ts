import { describe, it, expect, beforeEach, vi } from 'vitest';
import { MockAuth } from '@/auth/MockAuth';
import { FakeClock } from '@/lib/clock';

describe('Auth roles and accounts (src/auth/MockAuth.ts)', () => {
  let clock: FakeClock;

  beforeEach(() => {
    clock = new FakeClock(1700000000);
    sessionStorage.clear();
    vi.unstubAllEnvs();
  });

  it('signs in as admin when email local part starts with admin in remote view', async () => {
    vi.stubEnv('NEXT_PUBLIC_MENDRO_VIEW', 'remote');
    const auth = new MockAuth({ clock });

    const res = await auth.signIn({ identifier: 'admin@provider.com', password: 'valid-password' });
    expect(res.ok).toBe(true);
    if (res.ok) {
      expect(res.account).toEqual({
        id: 'a-1',
        name: 'Provider admin',
        role: 'admin',
        customer_id: null,
      });
    }

    expect(auth.isSignedIn()).toBe(true);
    expect(auth.getAccount()).toEqual({
      id: 'a-1',
      name: 'Provider admin',
      role: 'admin',
      customer_id: null,
    });

    // Check stored in sessionStorage
    const stored = JSON.parse(sessionStorage.getItem('mendro.account') || '{}');
    expect(stored.role).toBe('admin');
  });

  it('signs in as owner when email does not start with admin in remote view', async () => {
    vi.stubEnv('NEXT_PUBLIC_MENDRO_VIEW', 'remote');
    const auth = new MockAuth({ clock });

    const res = await auth.signIn({ identifier: 'ndlovu@pharmacy.co.zw', password: 'valid-password' });
    expect(res.ok).toBe(true);
    if (res.ok) {
      expect(res.account).toEqual({
        id: 'o-1',
        name: 'Ndlovu Pharmacy',
        role: 'owner',
        customer_id: 'c-ndlovu',
      });
    }

    expect(auth.isSignedIn()).toBe(true);
    expect(auth.getAccount()).toEqual({
      id: 'o-1',
      name: 'Ndlovu Pharmacy',
      role: 'owner',
      customer_id: 'c-ndlovu',
    });
  });

  it('signs in as local computer in local view regardless of email', async () => {
    vi.stubEnv('NEXT_PUBLIC_MENDRO_VIEW', 'local');
    const auth = new MockAuth({ clock });

    const res = await auth.signIn({ password: 'valid-password' });
    expect(res.ok).toBe(true);
    if (res.ok) {
      expect(res.account).toEqual({
        id: 'local',
        name: 'This computer',
        role: 'owner',
        customer_id: null,
      });
    }

    expect(auth.getAccount()?.id).toBe('local');
  });

  it('clears account and signedIn state on signOut', async () => {
    vi.stubEnv('NEXT_PUBLIC_REQUIRE_LOGIN', 'true');
    vi.stubEnv('NEXT_PUBLIC_MENDRO_VIEW', 'remote');
    const auth = new MockAuth({ clock });
    await auth.signIn({ identifier: 'admin@test.com', password: 'pass' });

    expect(auth.isSignedIn()).toBe(true);
    expect(auth.getAccount()).not.toBeNull();

    auth.signOut();
    expect(auth.isSignedIn()).toBe(false);
    expect(auth.getAccount()).toBeNull();
    expect(sessionStorage.getItem('mendro.account')).toBeNull();
  });

  it('provides default account when NEXT_PUBLIC_REQUIRE_LOGIN is false', () => {
    vi.stubEnv('NEXT_PUBLIC_REQUIRE_LOGIN', 'false');
    vi.stubEnv('NEXT_PUBLIC_MENDRO_VIEW', 'remote');
    vi.stubEnv('NEXT_PUBLIC_MOCK_ROLE', 'admin');

    const auth = new MockAuth({ clock });
    expect(auth.getAccount()?.role).toBe('admin');

    vi.stubEnv('NEXT_PUBLIC_MOCK_ROLE', 'owner');
    const authOwner = new MockAuth({ clock });
    expect(authOwner.getAccount()?.role).toBe('owner');
    expect(authOwner.getAccount()?.customer_id).toBe('c-ndlovu');
  });

  it('maintains lockout on 5 consecutive failures', async () => {
    const auth = new MockAuth({ clock });
    for (let i = 0; i < 4; i++) {
      const res = await auth.signIn({ password: 'wrong' });
      expect(res.ok).toBe(false);
      if (!res.ok) expect(res.reason).toBe('wrong');
    }

    const res5 = await auth.signIn({ password: 'wrong' });
    expect(res5.ok).toBe(false);
    if (!res5.ok) {
      expect(res5.reason).toBe('locked');
      expect(res5.retryInSeconds).toBe(30);
    }
  });
});
