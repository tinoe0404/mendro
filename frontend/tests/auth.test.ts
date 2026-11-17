import { describe, it, expect, beforeEach, vi } from 'vitest';
import { MockAuth } from '@/auth/MockAuth';
import { LiveAuth } from '@/auth/LiveAuth';
import { createAuth } from '@/auth';
import { FakeClock } from '@/lib/clock';
import { DataError } from '@/data/source';

describe('MockAuth', () => {
  let clock: FakeClock;
  let auth: MockAuth;

  beforeEach(() => {
    sessionStorage.clear();
    clock = new FakeClock(1000);
    auth = new MockAuth({ clock });
  });

  it('starts signed out and signs in with any non-empty password', async () => {
    expect(auth.isSignedIn()).toBe(false);

    const result = await auth.signIn({ password: 'technician-secret' });
    expect(result.ok).toBe(true);
    expect(auth.isSignedIn()).toBe(true);

    // Stored in sessionStorage under mendro.signedIn
    expect(sessionStorage.getItem('mendro.signedIn')).toBe('true');

    auth.signOut();
    expect(auth.isSignedIn()).toBe(false);
    expect(sessionStorage.getItem('mendro.signedIn')).toBeNull();
  });

  it('rejects password "wrong" with reason "wrong"', async () => {
    const result = await auth.signIn({ password: 'wrong' });
    expect(result).toEqual({ ok: false, reason: 'wrong' });
    expect(auth.isSignedIn()).toBe(false);
  });

  it('rejects empty password with reason "wrong"', async () => {
    const result = await auth.signIn({ password: '' });
    expect(result).toEqual({ ok: false, reason: 'wrong' });
    expect(auth.isSignedIn()).toBe(false);
  });

  it('validates identifier if provided: requires "@" and "."', async () => {
    // Missing "@"
    const noAt = await auth.signIn({ identifier: 'invalid.com', password: 'secret' });
    expect(noAt).toEqual({ ok: false, reason: 'wrong' });

    // Missing "."
    const noDot = await auth.signIn({ identifier: 'user@domain', password: 'secret' });
    expect(noDot).toEqual({ ok: false, reason: 'wrong' });

    // Valid email identifier
    const valid = await auth.signIn({ identifier: 'owner@example.com', password: 'secret' });
    expect(valid.ok).toBe(true);
    expect(auth.isSignedIn()).toBe(true);
  });

  it('locks out for 30 seconds after 5 consecutive failures', async () => {
    for (let i = 0; i < 4; i++) {
      const res = await auth.signIn({ password: 'wrong' });
      expect(res).toEqual({ ok: false, reason: 'wrong' });
    }

    // 5th failure triggers lock-out
    const fifthRes = await auth.signIn({ password: 'wrong' });
    expect(fifthRes).toEqual({ ok: false, reason: 'locked', retryInSeconds: 30 });

    // Subsequent attempt while locked out is still locked
    clock.advance(10);
    const lockedRes = await auth.signIn({ password: 'any-password' });
    expect(lockedRes).toEqual({ ok: false, reason: 'locked', retryInSeconds: 20 });

    // After 30 seconds elapse, lock ends and sign-in succeeds
    clock.advance(20);
    const successRes = await auth.signIn({ password: 'valid-password' });
    expect(successRes.ok).toBe(true);
    expect(auth.isSignedIn()).toBe(true);
  });

  it('resets consecutive failure counter on successful sign in', async () => {
    for (let i = 0; i < 4; i++) {
      await auth.signIn({ password: 'wrong' });
    }

    // 1 successful attempt resets the counter
    const successRes = await auth.signIn({ password: 'correct' });
    expect(successRes.ok).toBe(true);

    auth.signOut();

    // Now 1 more failure should NOT lock out
    const res = await auth.signIn({ password: 'wrong' });
    expect(res).toEqual({ ok: false, reason: 'wrong' });
  });

  it('falls back to memory if sessionStorage throws SecurityError', async () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('SecurityError: sessionStorage is disabled');
    });
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('SecurityError: sessionStorage is disabled');
    });
    vi.spyOn(Storage.prototype, 'removeItem').mockImplementation(() => {
      throw new Error('SecurityError: sessionStorage is disabled');
    });

    const memAuth = new MockAuth({ clock });
    expect(memAuth.isSignedIn()).toBe(false);

    const res = await memAuth.signIn({ password: 'secret' });
    expect(res.ok).toBe(true);
    expect(memAuth.isSignedIn()).toBe(true);

    memAuth.signOut();
    expect(memAuth.isSignedIn()).toBe(false);
  });
});

describe('LiveAuth', () => {
  it('throws DataError("not_implemented") on all methods', async () => {
    const liveAuth = new LiveAuth();
    expect(() => liveAuth.isSignedIn()).toThrow(DataError);
    expect(() => liveAuth.getAccount()).toThrow(DataError);
    await expect(liveAuth.signIn('password')).rejects.toThrow(DataError);
    expect(() => liveAuth.signOut()).toThrow(DataError);
  });
});

describe('createAuth factory', () => {
  it('creates MockAuth for "mock" and LiveAuth for "live"', () => {
    const mockAuth = createAuth('mock');
    expect(mockAuth).toBeInstanceOf(MockAuth);

    const liveAuth = createAuth('live');
    expect(liveAuth).toBeInstanceOf(LiveAuth);
  });
});
