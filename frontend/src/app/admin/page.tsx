'use client';

import React from 'react';
import Link from 'next/link';
import { useMachines } from '@/hooks/useMachines';
import { useIncidentCounts } from '@/hooks/useIncidentCounts';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { useDataSource } from '@/data/provider';
import { RoleGuard } from '@/components/remote/RoleGuard';
import { PageHeader } from '@/components/ui/PageHeader';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Skeleton } from '@/components/ui/Skeleton';
import { StatusPill } from '@/components/ui/StatusPill';
import { PrivacyFooter } from '@/components/ui/PrivacyFooter';
import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
} from '@/components/ui/Table';
import {
  groupByCustomer,
  customerState,
  customerSummary,
  windowTotalFor,
  type CustomerGroup,
} from '@/lib/admin';
import {
  CUSTOMERS_HEADER_SENTENCE,
  NO_CUSTOMERS_YET,
  ADMIN_PRIVACY_LINE,
} from '@/lib/adminText';
import { machineStatePill } from '@/lib/remoteText';
import { machineState, type ComputedMachineState } from '@/lib/fleet';
import { AlertTriangle, ChevronRight } from 'lucide-react';

const STATE_SORT_PRIORITY: Record<ComputedMachineState, number> = {
  attention: 0,
  incident: 1,
  unreachable: 2,
  healthy: 3,
};

function AdminOverviewSkeleton() {
  return (
    <div className="space-y-8 py-4">
      <h1 className="sr-only">Loading customers</h1>
      <div className="pb-6 border-b border-border">
        <Skeleton className="h-9 w-44 mb-2" />
        <Skeleton className="h-5 w-80" />
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-6">
        {[1, 2, 3, 4].map((i) => (
          <Card key={i} className="p-6 space-y-2 border-border shadow-none">
            <Skeleton className="h-4 w-28" />
            <Skeleton className="h-8 w-16" />
          </Card>
        ))}
      </div>

      <Card className="p-6 space-y-4 border-border shadow-none">
        <Skeleton className="h-6 w-36" />
        <div className="space-y-2">
          {[1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </div>
      </Card>
    </div>
  );
}

function AdminOverviewContent() {
  useDocumentTitle('Customers · Mendro');
  const source = useDataSource();
  const { data: machinesData, error: machinesError, isLoading: machinesLoading, mutate: mutateMachines } = useMachines();
  const { data: countsData, error: countsError, isLoading: countsLoading, mutate: mutateCounts } = useIncidentCounts();

  const now = (source as any).clock ? (source as any).clock.now() : Math.floor(Date.now() / 1000);

  if ((machinesLoading || countsLoading) && !machinesData && !machinesError) {
    return <AdminOverviewSkeleton />;
  }

  if ((machinesError || countsError) && !machinesData) {
    return (
      <div className="space-y-8 py-4">
        <PageHeader title="Customers" />
        <Card className="border-border shadow-none">
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
            <div className="flex items-start gap-3">
              <AlertTriangle
                className="w-5 h-5 text-fg shrink-0 mt-0.5"
                strokeWidth={1.5}
                aria-hidden="true"
              />
              <div>
                <p className="text-base font-medium text-fg">
                  Mendro could not load customers.
                </p>
                <p className="text-body text-muted mt-1">
                  Please check your connection and try again.
                </p>
              </div>
            </div>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                mutateMachines();
                mutateCounts();
              }}
            >
              Retry
            </Button>
          </div>
        </Card>
      </div>
    );
  }

  const machines = machinesData || [];
  const counts = countsData || [];

  const customerGroups = groupByCustomer(machines);

  // Compute fleet-wide stats
  let totalAttention = 0;
  let totalNotHeardFrom = 0;

  for (const m of machines) {
    const s = machineState(m, now).state;
    if (s === 'attention' || s === 'incident') {
      totalAttention++;
    } else if (s === 'unreachable') {
      totalNotHeardFrom++;
    }
  }

  // Sort customers by worst state first, then name
  const sortedCustomers = [...customerGroups].sort((a, b) => {
    const stateA = customerState(a.machines, now);
    const stateB = customerState(b.machines, now);
    const prioA = STATE_SORT_PRIORITY[stateA];
    const prioB = STATE_SORT_PRIORITY[stateB];
    if (prioA !== prioB) return prioA - prioB;
    return a.customer_name.localeCompare(b.customer_name);
  });

  return (
    <div className="space-y-8 py-4">
      <title>Customers · Mendro</title>
      <PageHeader
        title="Customers"
        description={CUSTOMERS_HEADER_SENTENCE}
      />

      {/* Summary Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-6">
        <Card className="p-6 border-border shadow-none">
          <h2 className="text-caption text-muted font-normal">Customers</h2>
          <p className="text-3xl font-semibold text-fg tracking-tight mt-1">
            {customerGroups.length}
          </p>
        </Card>

        <Card className="p-6 border-border shadow-none">
          <h2 className="text-caption text-muted font-normal">Machines</h2>
          <p className="text-3xl font-semibold text-fg tracking-tight mt-1">
            {machines.length}
          </p>
        </Card>

        <Card className="p-6 border-border shadow-none">
          <h2 className="text-caption text-muted font-normal">Need attention</h2>
          <p className="text-3xl font-semibold text-fg tracking-tight mt-1">
            {totalAttention}
          </p>
        </Card>

        <Card className="p-6 border-border shadow-none">
          <h2 className="text-caption text-muted font-normal">Not heard from</h2>
          <p className="text-3xl font-semibold text-fg tracking-tight mt-1">
            {totalNotHeardFrom}
          </p>
        </Card>
      </div>

      {/* Customers List */}
      {sortedCustomers.length === 0 ? (
        <Card className="p-8 text-center border-border shadow-none">
          <p className="text-body text-muted">{NO_CUSTOMERS_YET}</p>
        </Card>
      ) : (
        <>
          {/* Desktop Table (hidden below 640px) */}
          <Card className="hidden sm:block border-border shadow-none overflow-hidden">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Name</TableHead>
                  <TableHead>Machines</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Incidents in the last 4 weeks</TableHead>
                  <TableHead className="w-10">
                    <span className="sr-only">Actions</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {sortedCustomers.map((group) => {
                  const state = customerState(group.machines, now);
                  const pill = machineStatePill(state);
                  const summary = customerSummary(group.machines, now);
                  const fourWeekIncidents = windowTotalFor(counts, group.customer_id, 4);

                  return (
                    <TableRow
                      key={group.customer_id}
                      className="cursor-pointer"
                    >
                      <TableCell className="font-medium text-fg">
                        <Link
                          href={`/admin/customer/?id=${group.customer_id}`}
                          className="hover:underline flex items-center gap-1"
                        >
                          {group.customer_name}
                        </Link>
                      </TableCell>
                      <TableCell>{group.machines.length}</TableCell>
                      <TableCell>
                        <div className="flex items-center gap-2">
                          <StatusPill state={pill.state} label={pill.label} />
                          <span className="text-caption text-muted truncate max-w-xs" title={summary}>
                            {summary}
                          </span>
                        </div>
                      </TableCell>
                      <TableCell>{fourWeekIncidents}</TableCell>
                      <TableCell>
                        <Link
                          href={`/admin/customer/?id=${group.customer_id}`}
                          aria-label={`View ${group.customer_name}`}
                          className="text-muted hover:text-fg"
                        >
                          <ChevronRight className="w-4 h-4" strokeWidth={1.5} />
                        </Link>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </Card>

          {/* Mobile Stacked Cards (below 640px) */}
          <div className="sm:hidden space-y-4">
            {sortedCustomers.map((group) => {
              const state = customerState(group.machines, now);
              const pill = machineStatePill(state);
              const summary = customerSummary(group.machines, now);
              const fourWeekIncidents = windowTotalFor(counts, group.customer_id, 4);

              return (
                <Link
                  key={group.customer_id}
                  href={`/admin/customer/?id=${group.customer_id}`}
                  className="block"
                >
                  <Card className="p-4 border-border shadow-none space-y-3 hover:bg-hover transition-colors">
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="font-semibold text-fg">
                        {group.customer_name}
                      </h3>
                      <StatusPill state={pill.state} label={pill.label} />
                    </div>
                    <p className="text-caption text-muted">{summary}</p>
                    <div className="flex items-center justify-between pt-2 border-t border-border text-caption text-muted">
                      <span>{group.machines.length} {group.machines.length === 1 ? 'machine' : 'machines'}</span>
                      <span>{fourWeekIncidents} {fourWeekIncidents === 1 ? 'incident' : 'incidents'} (4 wks)</span>
                    </div>
                  </Card>
                </Link>
              );
            })}
          </div>
        </>
      )}

      <PrivacyFooter text={ADMIN_PRIVACY_LINE} />
    </div>
  );
}

export default function AdminOverviewPage() {
  return (
    <RoleGuard>
      <AdminOverviewContent />
    </RoleGuard>
  );
}
