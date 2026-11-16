export interface SignInCredentials {
  identifier?: string;
  password: string;
}

export interface Auth {
  isSignedIn(): boolean;
  signIn(credentials: SignInCredentials | string): Promise<
    | { ok: true }
    | { ok: false; reason: 'wrong' | 'locked'; retryInSeconds?: number }
  >;
  signOut(): void;
}
