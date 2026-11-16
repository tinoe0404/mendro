'use client';

import React, { createContext, useContext, useMemo, useState, useCallback, useEffect } from 'react';
import type { Auth, SignInCredentials } from './types';
import { MockAuth } from './MockAuth';
import { LiveAuth } from './LiveAuth';

export * from './types';
export * from './MockAuth';
export * from './LiveAuth';

export function createAuth(dataSourceEnv?: string): Auth {
  const dataSource =
    dataSourceEnv || process.env.NEXT_PUBLIC_DATA_SOURCE || 'mock';

  if (dataSource === 'mock') {
    return new MockAuth();
  }

  if (dataSource === 'live') {
    return new LiveAuth();
  }

  throw new Error(`Unknown NEXT_PUBLIC_DATA_SOURCE for auth: "${dataSource}"`);
}

export interface AuthContextValue {
  auth: Auth;
  signedIn: boolean;
  signIn: (credentials: SignInCredentials | string) => Promise<
    | { ok: true }
    | { ok: false; reason: 'wrong' | 'locked'; retryInSeconds?: number }
  >;
  signOut: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export interface AuthProviderProps {
  auth?: Auth;
  children: React.ReactNode;
}

export const AuthProvider: React.FC<AuthProviderProps> = ({ auth, children }) => {
  const activeAuth = useMemo(() => auth ?? createAuth(), [auth]);
  const [signedIn, setSignedIn] = useState<boolean>(() => activeAuth.isSignedIn());

  // Sync state if activeAuth changes
  useEffect(() => {
    setSignedIn(activeAuth.isSignedIn());
  }, [activeAuth]);

  const signIn = useCallback(
    async (credentials: SignInCredentials | string) => {
      const res = await activeAuth.signIn(credentials);
      if (res.ok) {
        setSignedIn(true);
      }
      return res;
    },
    [activeAuth]
  );

  const signOut = useCallback(() => {
    activeAuth.signOut();
    setSignedIn(false);
  }, [activeAuth]);

  const value = useMemo(
    () => ({
      auth: activeAuth,
      signedIn,
      signIn,
      signOut,
    }),
    [activeAuth, signedIn, signIn, signOut]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    const defaultAuth = createAuth();
    return {
      auth: defaultAuth,
      signedIn: defaultAuth.isSignedIn(),
      signIn: (p) => defaultAuth.signIn(p),
      signOut: () => defaultAuth.signOut(),
    };
  }
  return context;
}
