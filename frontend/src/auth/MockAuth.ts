import type { Auth, SignInCredentials, Account } from './types';
import { type Clock, SystemClock } from '@/lib/clock';

export interface MockAuthOptions {
  clock?: Clock;
}

const STORAGE_KEY = 'mendro.signedIn';
const ACCOUNT_STORAGE_KEY = 'mendro.account';

export class MockAuth implements Auth {
  readonly clock: Clock;
  private consecutiveFailures = 0;
  private lockedUntil: number | null = null;
  private inMemorySignedIn = false;
  private inMemoryAccount: Account | null = null;

  constructor(options?: MockAuthOptions) {
    this.clock = options?.clock ?? new SystemClock();
  }

  isSignedIn(): boolean {
    try {
      if (typeof window !== 'undefined' && window.sessionStorage) {
        return window.sessionStorage.getItem(STORAGE_KEY) === 'true';
      }
    } catch {
      // Fallback to in-memory state
    }
    return this.inMemorySignedIn;
  }

  getAccount(): Account | null {
    try {
      if (typeof window !== 'undefined' && window.sessionStorage) {
        const stored = window.sessionStorage.getItem(ACCOUNT_STORAGE_KEY);
        if (stored) {
          return JSON.parse(stored) as Account;
        }
      }
    } catch {
      // Fallback
    }

    if (this.inMemoryAccount) {
      return this.inMemoryAccount;
    }

    const requireLogin = process.env.NEXT_PUBLIC_REQUIRE_LOGIN === 'true';
    if (!requireLogin) {
      const view = process.env.NEXT_PUBLIC_MENDRO_VIEW || 'local';
      const mockRole = process.env.NEXT_PUBLIC_MOCK_ROLE || 'owner';
      if (view === 'remote') {
        if (mockRole === 'admin') {
          return { id: 'a-1', name: 'Provider admin', role: 'admin', customer_id: null };
        }
        return { id: 'o-1', name: 'Ndlovu Pharmacy', role: 'owner', customer_id: 'c-ndlovu' };
      }
      return { id: 'local', name: 'This computer', role: 'owner', customer_id: null };
    }

    return null;
  }

  async signIn(credentials: SignInCredentials | string): Promise<
    | { ok: true; account: Account }
    | { ok: false; reason: 'wrong' | 'locked'; retryInSeconds?: number }
  > {
    const now = this.clock.now();

    // Check lock-out state
    if (this.lockedUntil !== null) {
      if (now < this.lockedUntil) {
        const retryInSeconds = Math.max(1, Math.ceil(this.lockedUntil - now));
        return { ok: false, reason: 'locked', retryInSeconds };
      }
      // Lock has expired
      this.lockedUntil = null;
      this.consecutiveFailures = 0;
    }

    const identifier =
      typeof credentials === 'string' ? undefined : credentials.identifier;
    const password =
      typeof credentials === 'string' ? credentials : credentials.password;

    // Fail if identifier is provided but does not contain both '@' and '.'
    const identifierValid =
      identifier === undefined || (identifier.includes('@') && identifier.includes('.'));

    // Fail if empty, "wrong", or invalid identifier
    if (!password || password === 'wrong' || !identifierValid) {
      this.consecutiveFailures++;
      if (this.consecutiveFailures >= 5) {
        this.lockedUntil = now + 30;
        return { ok: false, reason: 'locked', retryInSeconds: 30 };
      }
      return { ok: false, reason: 'wrong' };
    }

    // Successful sign in
    this.consecutiveFailures = 0;
    this.lockedUntil = null;

    const view = process.env.NEXT_PUBLIC_MENDRO_VIEW || 'local';
    let account: Account;

    if (view === 'local') {
      account = { id: 'local', name: 'This computer', role: 'owner', customer_id: null };
    } else {
      const email = (identifier || '').trim();
      const localPart = (email.split('@')[0] || '').toLowerCase();
      if (localPart.startsWith('admin')) {
        account = { id: 'a-1', name: 'Provider admin', role: 'admin', customer_id: null };
      } else {
        account = { id: 'o-1', name: 'Ndlovu Pharmacy', role: 'owner', customer_id: 'c-ndlovu' };
      }
    }

    try {
      if (typeof window !== 'undefined' && window.sessionStorage) {
        window.sessionStorage.setItem(STORAGE_KEY, 'true');
        window.sessionStorage.setItem(ACCOUNT_STORAGE_KEY, JSON.stringify(account));
      }
    } catch {
      // Fallback
    }
    this.inMemorySignedIn = true;
    this.inMemoryAccount = account;

    return { ok: true, account };
  }

  signOut(): void {
    try {
      if (typeof window !== 'undefined' && window.sessionStorage) {
        window.sessionStorage.removeItem(STORAGE_KEY);
        window.sessionStorage.removeItem(ACCOUNT_STORAGE_KEY);
      }
    } catch {
      // Fallback
    }
    this.inMemorySignedIn = false;
    this.inMemoryAccount = null;
  }
}
