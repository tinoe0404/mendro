'use client';

import React, { useState, Suspense } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { useMachine } from '@/hooks/useMachine';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { useDataSource } from '@/data/provider';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Skeleton } from '@/components/ui/Skeleton';
import { StatusPill } from '@/components/ui/StatusPill';
import { PrivacyFooter } from '@/components/ui/PrivacyFooter';
import { RoleGuard } from '@/components/remote/RoleGuard';
import { machineState } from '@/lib/fleet';
import {
  machineStatePill,
  silenceText,
  lastKnownText,
  openProblemsText,
  outcomePill,
  safetyCheckWord,
} from '@/lib/remoteText';
import { FAULT_TYPE_NAMES, OPERATION_NAMES } from '@/lib/names';
import { formatRelative, formatExact } from '@/lib/format';
import { AlertTriangle, ChevronLeft } from 'lucide-react';
import type { RemoteIncidentSummary } from '@/lib/types';

const PAGE_SIZE = 10;

function MachineDetailSkeleton() {
  return (
    <div className="space-y-8 py-4">
      <h1 className="sr-only">Loading machine detail</h1>
      <div className="pb-6 border-b border-border flex justify-between items-center">
        <Skeleton className="h-9 w-64" />
        <Skeleton className="h-6 w-24 rounded-full" />
      </div>
      <Card className="p-6 space-y-4 border-border shadow-none">
        <Skeleton className="h-6 w-48" />
        <Skeleton className="h-4 w-72" />
      </Card>
      <Card className="p-6 space-y-4 border-border shadow-none">
        <Skeleton className="h-6 w-40" />
        <div className="space-y-2">
          {[1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </div>
      </Card>
    </div>
  );
}

function MachineNotFound() {
  return (
    <div className="space-y-8 py-12 max-w-[600px] mx-auto text-center">
      <Card className="p-8 space-y-4 border-border shadow-none">
        <h2 className="text-section font-semibold tracking-[-0.01em] text-fg">
          Machine not found
        </h2>
        <p className="text-body text-muted">
          The requested machine does not exist, has been removed, or the link is invalid.
        </p>
        <div className="pt-2 flex justify-center">
          <Link
            href="/"
            className="inline-flex items-center justify-center font-medium rounded-btn transition-colors duration-150 ease-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 focus-visible:ring-offset-2 focus-visible:ring-offset-bg bg-fg text-bg hover:opacity-90 h-10 px-4 text-body select-none"
          >
            Back to machines
          </Link>
        </div>
      </Card>
    </div>
  );
}

function MachineDetailContent() {
  const searchParams = useSearchParams();
  const id = searchParams.get('id');
  const source = useDataSource();
  const now = (source as any).clock ? (source as any).clock.now() : Math.floor(Date.now() / 1000);

  const { data, isLoading, error } = useMachine(id);
  const [currentPage, setCurrentPage] = useState(1);

  const machineName = data?.machine?.name;
  const pageTitle = machineName ? `${machineName} · Mendro` : 'Machine detail · Mendro';
  useDocumentTitle(pageTitle);

  if (isLoading && !data && !error) {
    return (
      <>
        <title>{pageTitle}</title>
        <MachineDetailSkeleton />
      </>
    );
  }

  if (!id || error || !data || !data.machine) {
    return (
      <>
        <title>{pageTitle}</title>
        <MachineNotFound />
      </>
    );
  }

  const { machine, recent } = data;
  const stateResult = machineState(machine, now);
  const pillConfig = machineStatePill(stateResult.state);

  const totalPages = Math.max(1, Math.ceil(recent.length / PAGE_SIZE));
  const startIndex = (currentPage - 1) * PAGE_SIZE;
  const currentIncidents: RemoteIncidentSummary[] = recent.slice(
    startIndex,
    startIndex + PAGE_SIZE
  );

  return (
    <div className="space-y-8 py-4">
      <title>{pageTitle}</title>
      {/* Navigation back link */}
      <div>
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-caption text-muted hover:text-fg transition-colors mb-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 rounded"
        >
          <ChevronLeft className="w-4 h-4" strokeWidth={1.5} />
          Back to machines
        </Link>
      </div>

      {/* Unreachable Warning Notice */}
      {stateResult.state === 'unreachable' && (
        <Card className="p-4 bg-surface border-border flex items-start gap-3 shadow-none">
          <AlertTriangle
            className="w-5 h-5 text-fg shrink-0 mt-0.5"
            strokeWidth={1.5}
            aria-hidden="true"
          />
          <div className="space-y-1">
            <p className="text-body font-medium text-fg">
              {silenceText(stateResult.silentFor)}
            </p>
            <p className="text-body text-muted">
              {lastKnownText(machine.open_incidents)}
            </p>
          </div>
        </Card>
      )}

      {/* Status Card */}
      <Card className="p-6 space-y-4 border-border shadow-none">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-border pb-4">
          <div>
            <h1 className="text-section font-semibold tracking-[-0.01em] text-fg">
              {machine.name}
            </h1>
            <p className="text-caption text-muted mt-0.5">
              Machine ID: <span className="font-mono">{machine.id}</span>
            </p>
          </div>
          <div className="shrink-0">
            <StatusPill state={pillConfig.state} label={pillConfig.label} />
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-body">
          <div>
            <span className="text-muted block text-caption">Last seen</span>
            <span
              className="text-fg font-medium cursor-help"
              title={formatExact(machine.last_seen)}
            >
              {formatRelative(machine.last_seen, now)}
            </span>
          </div>
          <div>
            <span className="text-muted block text-caption">Open problems</span>
            <span className="text-fg font-medium">
              {openProblemsText(machine.open_incidents)}
            </span>
          </div>
        </div>
      </Card>

      {/* Recent Incidents Table */}
      <div className="space-y-4">
        <h2 className="text-section font-semibold tracking-[-0.01em] text-fg">
          Recent incidents
        </h2>

        {recent.length === 0 ? (
          <Card className="p-8 text-center border-border shadow-none">
            <p className="text-body text-muted">
              No recent incidents recorded for this machine.
            </p>
          </Card>
        ) : (
          <Card className="p-0 overflow-hidden border-border shadow-none">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-body">
                <thead>
                  <tr className="border-b border-border bg-hover/50 text-muted text-caption">
                    <th scope="col" className="py-3 px-4 font-medium">
                      Time
                    </th>
                    <th scope="col" className="py-3 px-4 font-medium">
                      Problem
                    </th>
                    <th scope="col" className="py-3 px-4 font-medium">
                      Fix taken
                    </th>
                    <th scope="col" className="py-3 px-4 font-medium">
                      Outcome
                    </th>
                    <th scope="col" className="py-3 px-4 font-medium">
                      Safety checks
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {currentIncidents.map((inc) => {
                    const outcome = outcomePill(inc.outcome);
                    const faultName =
                      FAULT_TYPE_NAMES[inc.fault_type]?.name || inc.fault_type;
                    const fixName = inc.operation
                      ? OPERATION_NAMES[inc.operation] || inc.operation
                      : 'None';
                    const safetyWord = safetyCheckWord(inc.verdict);

                    return (
                      <tr
                        key={inc.id}
                        className="border-b border-border last:border-b-0 hover:bg-hover transition-colors h-12"
                      >
                        <td
                          className="py-3 px-4 cursor-help whitespace-nowrap text-caption"
                          title={formatExact(inc.opened_at)}
                        >
                          {formatRelative(inc.opened_at, now)}
                        </td>
                        <td className="py-3 px-4 font-medium text-fg">
                          {faultName}
                        </td>
                        <td className="py-3 px-4 text-muted">
                          {fixName}
                        </td>
                        <td className="py-3 px-4 whitespace-nowrap">
                          <StatusPill state={outcome.state} label={outcome.label} />
                        </td>
                        <td className="py-3 px-4 whitespace-nowrap text-muted">
                          {safetyWord}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Pagination controls when > 10 incidents */}
            {totalPages > 1 && (
              <div className="flex items-center justify-between p-4 border-t border-border">
                <span className="text-caption text-muted">
                  Showing {startIndex + 1}–
                  {Math.min(startIndex + PAGE_SIZE, recent.length)} of{' '}
                  {recent.length}
                </span>
                <div className="flex gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={currentPage <= 1}
                    onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                  >
                    Previous
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={currentPage >= totalPages}
                    onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                  >
                    Next
                  </Button>
                </div>
              </div>
            )}
          </Card>
        )}
      </div>

      <PrivacyFooter />
    </div>
  );
}

export default function MachineDetailPage() {
  return (
    <RoleGuard>
      <Suspense fallback={<MachineDetailSkeleton />}>
        <MachineDetailContent />
      </Suspense>
    </RoleGuard>
  );
}
