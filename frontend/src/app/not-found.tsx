'use client';

import React, { useEffect, useRef } from 'react';
import Link from 'next/link';
import { Card } from '@/components/ui/Card';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';

export default function NotFound() {
  useDocumentTitle('Page not found · Mendro');
  const headingRef = useRef<HTMLHeadingElement>(null);
  const isRemote = process.env.NEXT_PUBLIC_MENDRO_VIEW === 'remote';
  const homeLabel = isRemote ? 'Go to your machines' : 'Go to the overview';

  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  return (
    <div className="max-w-2xl mx-auto py-12">
      <title>Page not found · Mendro</title>
      <Card className="p-8 text-center space-y-4">
        <h1
          ref={headingRef}
          tabIndex={-1}
          className="text-2xl font-bold tracking-tight text-fg outline-none focus-visible:ring-2 focus-visible:ring-blue-300 rounded"
        >
          We could not find that page.
        </h1>
        <p className="text-body text-fg-muted">
          It may have moved, or the address may be wrong.
        </p>
        <div className="pt-2">
          <Link
            href="/"
            className="inline-flex items-center justify-center font-medium rounded-btn transition-colors duration-150 ease-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 focus-visible:ring-offset-2 focus-visible:ring-offset-bg bg-fg text-bg hover:opacity-90 active:opacity-95 h-10 px-4 text-body pointer-coarse:min-h-[44px]"
          >
            {homeLabel}
          </Link>
        </div>
      </Card>
    </div>
  );
}
