import type { Auth, SignInCredentials, Account } from './types';
import { DataError } from '@/data/source';

export class LiveAuth implements Auth {
  isSignedIn(): boolean {
    throw new DataError('not_implemented', 'LiveAuth.isSignedIn is not implemented yet.');
  }

  getAccount(): Account | null {
    throw new DataError('not_implemented', 'LiveAuth.getAccount is not implemented yet.');
  }

  async signIn(_credentials: SignInCredentials | string): Promise<
    | { ok: true; account: Account }
    | { ok: false; reason: 'wrong' | 'locked'; retryInSeconds?: number }
  > {
    throw new DataError('not_implemented', 'LiveAuth.signIn is not implemented yet.');
  }

  signOut(): void {
    throw new DataError('not_implemented', 'LiveAuth.signOut is not implemented yet.');
  }
}
