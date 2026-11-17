import type { Account, Role } from '@/lib/types';

export type { Account, Role };

export interface SignInCredentials {
  identifier?: string;
  password: string;
}

export interface Auth {
  isSignedIn(): boolean;
  getAccount(): Account | null;
  signIn(credentials: SignInCredentials | string): Promise<
    | { ok: true; account: Account }
    | { ok: false; reason: 'wrong' | 'locked'; retryInSeconds?: number }
  >;
  signOut(): void;
}
