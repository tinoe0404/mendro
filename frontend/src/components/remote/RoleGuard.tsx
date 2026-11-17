'use client';

import React, { useState, useEffect } from 'react';
import Link from 'next/link';
import { useRouter, usePathname } from 'next/navigation';
import { useAuth } from '@/auth';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Skeleton } from '@/components/ui/Skeleton';
import { ACCESS_DENIED_TITLE, ACCESS_DENIED_BUTTON } from '@/lib/adminText';

// Note: these are screen rules only, and the relay must enforce access.

export interface RoleGuardProps {
  children: React.ReactNode;
}

export const RoleGuard: React.FC<RoleGuardProps> = ({ children }) => {
  const { signedIn, account } = useAuth();
  const [mounted, setMounted] = useState(false);

  let router: { replace: (url: string) => void } | null = null;
  try {
    // eslint-disable-next-line react-hooks/rules-of-hooks
    router = useRouter();
  } catch {
    // In test environments
  }

  let pathname = '/';
  try {
    // eslint-disable-next-line react-hooks/rules-of-hooks
    const hookPath = usePathname();
    if (hookPath) pathname = hookPath;
  } catch {
    // Outside router
  }

  const normalizedPath = pathname.split('?')[0].replace(/\/$/, '') || '/';
  const isAdminRoute = normalizedPath.startsWith('/admin');
  const isOwnerRoute = ['/', '/machine', '/counts'].includes(normalizedPath);
  const requireLogin = process.env.NEXT_PUBLIC_REQUIRE_LOGIN === 'true';

  useEffect(() => {
    setMounted(true);
  }, []);

  const notSignedIn = requireLogin && (!signedIn || !account);
  const isOwnerOnAdmin = account?.role === 'owner' && isAdminRoute;
  const isAdminOnOwner = account?.role === 'admin' && isOwnerRoute;

  useEffect(() => {
    if (!mounted || !router) return;

    if (notSignedIn) {
      router.replace('/login');
    } else if (isAdminOnOwner) {
      router.replace('/admin/');
    }
  }, [mounted, router, notSignedIn, isAdminOnOwner]);

  // Neutral skeleton while mounting or reading account or redirecting
  if (!mounted || notSignedIn || isAdminOnOwner || !account) {
    return (
      <div role="status" className="w-full space-y-6 py-6" aria-label="Loading">
        <h1 className="sr-only">Loading</h1>
        <Skeleton className="h-10 w-48" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  // Calm access denied card for owner opening /admin
  if (isOwnerOnAdmin) {
    return (
      <div className="flex flex-col items-center justify-center py-16">
        <Card className="w-full max-w-md p-6 text-center space-y-4">
          <h1 className="text-section font-semibold text-fg">
            {ACCESS_DENIED_TITLE}
          </h1>
          <div>
            <Link href="/">
              <Button variant="primary">{ACCESS_DENIED_BUTTON}</Button>
            </Link>
          </div>
        </Card>
      </div>
    );
  }

  return <>{children}</>;
};
