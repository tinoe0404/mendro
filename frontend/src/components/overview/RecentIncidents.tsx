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
import { FAULT_TYPE_NAMES, OPERATION_NAMES } from '@/lib/names';
import { formatRelative, formatExact } from '@/lib/format';
import type { Incident } from '@/lib/types';

export interface RecentIncidentsProps {
  className?: string;
}

export function getIncidentActionTaken(incident: Incident): string {
  if (incident.status === 'cleared') {
    return 'None';
  }
  if (incident.plans && incident.plans.length > 0) {
    const lastPlan = incident.plans[incident.plans.length - 1];
    return OPERATION_NAMES[lastPlan.operation] ?? lastPlan.operation;
  }
  return 'None';
}

export function getIncidentPillConfig(incident: Incident): {
  state: StatusPillState;
  subnote?: string;
} {
  const isBlockedThenResolved =
    incident.status === 'resolved' &&
    (incident.plans.some((p) => p.attempt === 2) ||
      incident.decisions.some((d) => d.verdict === 'BLOCK'));

  switch (incident.status) {
    case 'resolved':
      return {
        state: 'approve',
        subnote: isBlockedThenResolved ? 'Second attempt' : undefined,
      };
    case 'deferred':
      return { state: 'defer' };
    case 'rolled_back':
      return { state: 'rolled-back' };
    case 'cleared':
      return { state: 'not-run' };
    case 'open':
    case 'planning':
    case 'verifying':
    case 'executing':
      return { state: 'in-progress' };
    case 'blocked':
      return { state: 'block' };
    default:
      return { state: 'not-run' };
  }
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
              const actionTaken = getIncidentActionTaken(inc);
              const pillConfig = getIncidentPillConfig(inc);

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
                  <TableCell className="text-muted">{actionTaken}</TableCell>
                  <TableCell>
                    <div className="flex items-center gap-2 flex-wrap">
                      <StatusPill state={pillConfig.state} />
                      {pillConfig.subnote && (
                        <span className="text-caption text-muted">
                          {pillConfig.subnote}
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
