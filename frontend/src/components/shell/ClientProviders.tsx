'use client';

import React, { useMemo, useState, useEffect } from 'react';
import { useRouter, usePathname } from 'next/navigation';
import { DataProvider, createDataSource } from '@/data/provider';
import type { DataSource } from '@/data/source';
import { AuthProvider, createAuth, type Auth, useAuth } from '@/auth';
import { useDemoTones } from '@/hooks/useDemoTones';
import { getViewMode } from '@/lib/viewMode';
import { Skeleton } from '@/components/ui/Skeleton';

function DemoTonesListener() {
  useDemoTones();
  return null;
}

function LoginGate({ children }: { children: React.ReactNode }) {
  const requireLogin = process.env.NEXT_PUBLIC_REQUIRE_LOGIN === 'true';
  const view = getViewMode();
  const { signedIn } = useAuth();
  const [mounted, setMounted] = useState(false);

  let router: { replace: (url: string) => void } | null = null;
  try {
    // eslint-disable-next-line react-hooks/rules-of-hooks
    router = useRouter();
  } catch {
    // In test environments without Next.js AppRouterContext
  }

  let pathname = '/';
  try {
    // eslint-disable-next-line react-hooks/rules-of-hooks
    const hookPath = usePathname();
    if (hookPath) pathname = hookPath;
  } catch {
    // Outside router context
  }

  const isLoginPage = pathname === '/login' || pathname === '/login/';

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!requireLogin || view !== 'local' || !mounted || !router) return;

    if (!signedIn && !isLoginPage) {
      router?.replace('/login');
    } else if (signedIn && isLoginPage) {
      router?.replace('/');
    }
  }, [requireLogin, view, mounted, signedIn, isLoginPage, router]);

  if (requireLogin && view === 'local') {
    if (!mounted || (!signedIn && !isLoginPage) || (signedIn && isLoginPage)) {
      // While the signed-in flag is being read or during redirect, render a neutral skeleton, not the page
      return (
        <div
          role="status"
          className="min-h-screen bg-bg text-fg flex items-center justify-center p-8"
          aria-label="Loading"
        >
          <div className="w-full max-w-[1040px] space-y-6">
            <Skeleton className="h-10 w-48" />
            <Skeleton className="h-64 w-full" />
          </div>
        </div>
      );
    }
  }

  return <>{children}</>;
}

export interface ClientProvidersProps {
  children: React.ReactNode;
  source?: DataSource;
  auth?: Auth;
  isMock?: boolean;
}

export const ClientProviders: React.FC<ClientProvidersProps> = ({
  children,
  source,
  auth,
  isMock,
}) => {
  const activeSource = useMemo(() => source ?? createDataSource(), [source]);
  const activeAuth = useMemo(() => auth ?? createAuth(), [auth]);

  return (
    <DataProvider source={activeSource} isMock={isMock}>
      <AuthProvider auth={activeAuth}>
        <LoginGate>
          <DemoTonesListener />
          {children}
        </LoginGate>
      </AuthProvider>
    </DataProvider>
  );
};
