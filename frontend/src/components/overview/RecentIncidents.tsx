'use client';

import React from 'react';
import Link from 'next/link';
import { Card } from '@/components/ui/Card';
import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
} from '@/components/ui/Table';
import { StatusPill, StatusPillState } from '@/components/ui/StatusPill';
import { EmptyState } from '@/components/ui/EmptyState';
import { Skeleton } from '@/components/ui/Skeleton';
import { useIncidents } from '@/hooks';
import { FAULT_TYPE_NAMES } from '@/lib/names';
import { formatRelative, formatExact } from '@/lib/format';
import { outcomeFor, actionLabel } from '@/lib/outcome';
import type { Incident } from '@/lib/types';

export interface RecentIncidentsProps {
  className?: string;
}

export const RecentIncidents: React.FC<RecentIncidentsProps> = ({
  className = '',
}) => {
  const { data: incidents, isLoading, error } = useIncidents();

  if (isLoading && !incidents) {
    return (
      <Card className={`p-6 ${className}`}>
        <div className="flex items-center justify-between mb-4">
          <Skeleton className="h-6 w-36" />
          <Skeleton className="h-4 w-28" />
        </div>
        <div className="space-y-3">
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
        </div>
      </Card>
    );
  }

  // Pick the 5 newest incidents
  const recent = incidents ? incidents.slice(0, 5) : [];

  return (
    <Card className={`p-6 ${className}`}>
      <div className="flex items-center justify-between gap-4 mb-4">
        <h2 className="text-section font-semibold text-fg tracking-[-0.01em]">
          Recent incidents
        </h2>
        {recent.length > 0 && (
          <Link
            href="/incidents/"
            className="text-body font-medium text-fg hover:underline"
          >
            View all incidents &rarr;
          </Link>
        )}
      </div>

      {recent.length === 0 ? (
        <EmptyState
          title="No incidents yet"
          description="When Mendro fixes something, it will appear here."
        />
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Time</TableHead>
              <TableHead>Problem</TableHead>
              <TableHead>Action taken</TableHead>
              <TableHead>Outcome</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {recent.map((inc) => {
              const faultName = FAULT_TYPE_NAMES[inc.fault_type]?.name ?? inc.fault_type;
              const action = actionLabel(inc);
              const outcome = outcomeFor(inc);

              return (
                <TableRow key={inc.id}>
                  <TableCell className="whitespace-nowrap">
                    <span
                      title={formatExact(inc.opened_at)}
                      className="text-muted cursor-help"
                    >
                      {formatRelative(inc.opened_at)}
                    </span>
                  </TableCell>
                  <TableCell>
                    <Link
                      href={`/incident/?id=${inc.id}`}
                      className="font-medium text-fg hover:underline"
                    >
                      {faultName}
                      <span className="sr-only"> ({inc.id})</span>
                    </Link>
                  </TableCell>
                  <TableCell className="text-muted">{action}</TableCell>
                  <TableCell>
                    <div className="flex items-center gap-2 flex-wrap">
                      <StatusPill state={outcome.pill} label={outcome.label} />
                      {outcome.note && (
                        <span className="text-caption text-muted">
                          {outcome.note}
                        </span>
                      )}
                    </div>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      )}
    </Card>
  );
};
