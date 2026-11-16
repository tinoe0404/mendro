export interface Auth {
  isSignedIn(): boolean;
  signIn(password: string): Promise<
    | { ok: true }
    | { ok: false; reason: 'wrong' | 'locked'; retryInSeconds?: number }
  >;
  signOut(): void;
}
