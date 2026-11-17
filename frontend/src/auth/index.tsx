'use client';

import React, { createContext, useContext, useMemo, useState, useCallback, useEffect } from 'react';
import type { Auth, SignInCredentials, Account, Role } from './types';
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
  account: Account | null;
  signIn: (credentials: SignInCredentials | string) => Promise<
    | { ok: true; account: Account }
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
  const [signedIn, setSignedIn] = useState<boolean>(() => {
    try {
      return activeAuth.isSignedIn();
    } catch {
      return false;
    }
  });
  const [account, setAccount] = useState<Account | null>(() => {
    try {
      return activeAuth.getAccount();
    } catch {
      if (process.env.NEXT_PUBLIC_REQUIRE_LOGIN !== 'true') {
        const devRole = (process.env.NEXT_PUBLIC_MOCK_ROLE as Role) || 'owner';
        return devRole === 'admin'
          ? { id: 'a-1', name: 'Provider admin', role: 'admin', customer_id: null }
          : { id: 'o-1', name: 'Ndlovu Pharmacy', role: 'owner', customer_id: 'c-ndlovu' };
      }
      return null;
    }
  });

  // Sync state if activeAuth changes
  useEffect(() => {
    try {
      setSignedIn(activeAuth.isSignedIn());
    } catch {
      setSignedIn(process.env.NEXT_PUBLIC_REQUIRE_LOGIN !== 'true');
    }
    try {
      setAccount(activeAuth.getAccount());
    } catch {
      if (process.env.NEXT_PUBLIC_REQUIRE_LOGIN !== 'true') {
        const devRole = (process.env.NEXT_PUBLIC_MOCK_ROLE as Role) || 'owner';
        setAccount(
          devRole === 'admin'
            ? { id: 'a-1', name: 'Provider admin', role: 'admin', customer_id: null }
            : { id: 'o-1', name: 'Ndlovu Pharmacy', role: 'owner', customer_id: 'c-ndlovu' }
        );
      } else {
        setAccount(null);
      }
    }
  }, [activeAuth]);

  const signIn = useCallback(
    async (credentials: SignInCredentials | string) => {
      const res = await activeAuth.signIn(credentials);
      if (res.ok) {
        setSignedIn(true);
        setAccount(res.account);
      }
      return res;
    },
    [activeAuth]
  );

  const signOut = useCallback(() => {
    activeAuth.signOut();
    setSignedIn(false);
    setAccount(null);
  }, [activeAuth]);

  const value = useMemo(
    () => ({
      auth: activeAuth,
      signedIn,
      account,
      signIn,
      signOut,
    }),
    [activeAuth, signedIn, account, signIn, signOut]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    const defaultAuth = createAuth();
    let signedIn = false;
    let account: Account | null = null;
    try {
      signedIn = defaultAuth.isSignedIn();
    } catch {
      signedIn = process.env.NEXT_PUBLIC_REQUIRE_LOGIN !== 'true';
    }
    try {
      account = defaultAuth.getAccount();
    } catch {
      if (process.env.NEXT_PUBLIC_REQUIRE_LOGIN !== 'true') {
        const devRole = (process.env.NEXT_PUBLIC_MOCK_ROLE as Role) || 'owner';
        account =
          devRole === 'admin'
            ? { id: 'a-1', name: 'Provider admin', role: 'admin', customer_id: null }
            : { id: 'o-1', name: 'Ndlovu Pharmacy', role: 'owner', customer_id: 'c-ndlovu' };
      } else {
        account = null;
      }
    }
    return {
      auth: defaultAuth,
      signedIn,
      account,
      signIn: (p) => defaultAuth.signIn(p),
      signOut: () => defaultAuth.signOut(),
    };
  }
  return context;
}
