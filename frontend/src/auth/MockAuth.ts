import type { Auth, SignInCredentials } from './types';
import { type Clock, SystemClock } from '@/lib/clock';

export interface MockAuthOptions {
  clock?: Clock;
}

const STORAGE_KEY = 'mendro.signedIn';

export class MockAuth implements Auth {
  readonly clock: Clock;
  private consecutiveFailures = 0;
  private lockedUntil: number | null = null;
  private inMemorySignedIn = false;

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

  async signIn(credentials: SignInCredentials | string): Promise<
    | { ok: true }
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

    try {
      if (typeof window !== 'undefined' && window.sessionStorage) {
        window.sessionStorage.setItem(STORAGE_KEY, 'true');
      }
    } catch {
      // Fallback
    }
    this.inMemorySignedIn = true;

    return { ok: true };
  }

  signOut(): void {
    try {
      if (typeof window !== 'undefined' && window.sessionStorage) {
        window.sessionStorage.removeItem(STORAGE_KEY);
      }
    } catch {
      // Fallback
    }
    this.inMemorySignedIn = false;
  }
}
