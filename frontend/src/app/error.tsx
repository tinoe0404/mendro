'use client';

import React, { useEffect, useRef } from 'react';
import Link from 'next/link';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';

export interface ErrorProps {
  error: Error & { digest?: string };
  reset: () => void;
}

export default function GlobalError({ reset }: ErrorProps) {
  useDocumentTitle('Error · Mendro');
  const headingRef = useRef<HTMLHeadingElement>(null);
  const isRemote = process.env.NEXT_PUBLIC_MENDRO_VIEW === 'remote';
  const homeLabel = isRemote ? 'Go to your machines' : 'Go to the overview';

  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  return (
    <div className="max-w-2xl mx-auto py-12">
      <title>Error · Mendro</title>
      <Card className="p-8 text-center space-y-4">
        <h1
          ref={headingRef}
          tabIndex={-1}
          className="text-2xl font-bold tracking-tight text-fg outline-none focus-visible:ring-2 focus-visible:ring-blue-300 rounded"
        >
          Something went wrong on this page.
        </h1>
        <div className="pt-2 flex flex-col sm:flex-row items-center justify-center gap-3">
          <Button variant="primary" onClick={reset}>
            Try again
          </Button>
          <Link
            href="/"
            className="inline-flex items-center justify-center font-medium rounded-btn transition-colors duration-150 ease-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 focus-visible:ring-offset-2 focus-visible:ring-offset-bg bg-surface text-fg border border-border hover:bg-hover h-10 px-4 text-body pointer-coarse:min-h-[44px]"
          >
            {homeLabel}
          </Link>
        </div>
      </Card>
    </div>
  );
}
