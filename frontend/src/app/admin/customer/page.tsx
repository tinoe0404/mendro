'use client';

import React, { Suspense } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import { useMachines } from '@/hooks/useMachines';
import { useIncidentCounts } from '@/hooks/useIncidentCounts';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { useDataSource } from '@/data/provider';
import { RoleGuard } from '@/components/remote/RoleGuard';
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
} from '@/lib/admin';
import {
  NOT_FOUND_CUSTOMER_TITLE,
  NOT_FOUND_CUSTOMER_BUTTON,
  ADMIN_PRIVACY_LINE,
} from '@/lib/adminText';
import { machineStatePill, silenceText, openProblemsText } from '@/lib/remoteText';
import { machineState } from '@/lib/fleet';
import { formatRelative } from '@/lib/format';
import { totalsByWeek, windowTotal, mostCommon } from '@/lib/counts';
import { FAULT_TYPE_NAMES } from '@/lib/names';
import { AlertTriangle, ChevronRight } from 'lucide-react';
import type { MachineStatus, IncidentCount } from '@/lib/types';

function CustomerDetailSkeleton() {
  return (
    <div className="space-y-8 py-4">
      <h1 className="sr-only">Loading customer</h1>
      <div className="pb-6 border-b border-border">
        <Skeleton className="h-5 w-40 mb-2" />
        <Skeleton className="h-9 w-64 mb-2" />
        <Skeleton className="h-5 w-48" />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {[1, 2, 3].map((i) => (
          <Card key={i} className="p-6 space-y-4 border-border shadow-none">
            <Skeleton className="h-6 w-36" />
            <Skeleton className="h-4 w-28" />
            <Skeleton className="h-4 w-48" />
          </Card>
        ))}
      </div>

      <Card className="p-6 space-y-4 border-border shadow-none">
        <Skeleton className="h-6 w-36" />
        <Skeleton className="h-[240px] w-full" />
      </Card>
    </div>
  );
}

interface CustomTooltipProps {
  active?: boolean;
  payload?: Array<{ value: number }>;
  label?: string;
}

function CountsTooltip({ active, payload, label }: CustomTooltipProps) {
  if (!active || !payload || !payload.length) return null;
  const count = payload[0].value;
  return (
    <div className="bg-surface border border-border p-2 rounded shadow-none text-caption">
      <p className="font-semibold text-fg">Week of {label}</p>
      <p className="text-muted">
        {count} {count === 1 ? 'incident' : 'incidents'}
      </p>
    </div>
  );
}

function AdminCustomerContent() {
  const searchParams = useSearchParams();
  const customerId = searchParams.get('id');

  const source = useDataSource();
  const { data: machinesData, error: machinesError, isLoading: machinesLoading, mutate: mutateMachines } = useMachines();
  const { data: countsData, error: countsError, isLoading: countsLoading, mutate: mutateCounts } = useIncidentCounts();

  const now = (source as any).clock ? (source as any).clock.now() : Math.floor(Date.now() / 1000);

  const customerGroups = groupByCustomer(machinesData || []);
  const currentGroup = customerGroups.find((g) => g.customer_id === customerId);
  const customerName = currentGroup?.customer_name;
  const pageTitle = customerName ? `${customerName} · Mendro` : 'Customer detail · Mendro';
  useDocumentTitle(pageTitle);

  if ((machinesLoading || countsLoading) && !machinesData && !machinesError) {
    return <CustomerDetailSkeleton />;
  }

  if ((machinesError || countsError) && !machinesData) {
    return (
      <div className="space-y-8 py-4">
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
                  Mendro could not load customer details.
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
  const allCounts = countsData || [];

  if (!currentGroup) {
    return (
      <div className="space-y-8 py-4">
        <title>{pageTitle}</title>
        <div className="flex items-center gap-2 text-caption text-muted">
          <Link href="/admin/" className="hover:text-fg hover:underline">
            Customers
          </Link>
          <ChevronRight className="w-4 h-4" strokeWidth={1.5} />
          <span>Not found</span>
        </div>

        <div className="flex flex-col items-center justify-center py-12">
          <Card className="w-full max-w-md p-6 text-center space-y-4 border-border shadow-none">
            <h2 className="text-section font-semibold text-fg">
              {NOT_FOUND_CUSTOMER_TITLE}
            </h2>
            <div>
              <Link href="/admin/">
                <Button variant="primary">{NOT_FOUND_CUSTOMER_BUTTON}</Button>
              </Link>
            </div>
          </Card>
        </div>

        <PrivacyFooter text={ADMIN_PRIVACY_LINE} />
      </div>
    );
  }

  const worstState = customerState(currentGroup.machines, now);
  const pillConfig = machineStatePill(worstState);

  // Scoped incident counts for this customer
  const customerCounts = allCounts.filter((c) => c.customer_id === currentGroup.customer_id);
  const weeklyTotals = totalsByWeek(customerCounts);
  const total12Weeks = windowTotal(customerCounts, 12);
  const topProblem = mostCommon(customerCounts, 12);

  const topProblemText = topProblem
    ? `${FAULT_TYPE_NAMES[topProblem.fault]?.name || topProblem.fault} (${topProblem.count})`
    : 'None';

  const chartAriaLabel = `Bar chart showing incident counts for ${currentGroup.customer_name} over ${weeklyTotals.length} weeks, total ${total12Weeks} incidents.`;

  const sortedTableData = [...customerCounts].sort((a, b) => {
    const weekCmp = b.week_start.localeCompare(a.week_start);
    if (weekCmp !== 0) return weekCmp;
    return a.fault_type.localeCompare(b.fault_type);
  });

  return (
    <div className="space-y-8 py-4">
      <title>{pageTitle}</title>
      {/* Breadcrumb */}
      <div className="flex items-center gap-2 text-caption text-muted">
        <Link href="/admin/" className="hover:text-fg hover:underline">
          Customers
        </Link>
        <ChevronRight className="w-4 h-4" strokeWidth={1.5} />
        <span className="text-fg">{currentGroup.customer_name}</span>
      </div>

      {/* Header with worst-state pill */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-6 border-b border-border">
        <div>
          <h1 className="text-title font-semibold tracking-[-0.02em] text-fg">
            {currentGroup.customer_name}
          </h1>
          <p className="text-body text-muted mt-1">
            {currentGroup.machines.length} {currentGroup.machines.length === 1 ? 'machine' : 'machines'} under management
          </p>
        </div>
        <div>
          <StatusPill state={pillConfig.state} label={pillConfig.label} />
        </div>
      </div>

      {/* Machine Cards Grid (NOT links, NO incident summaries) */}
      <div className="space-y-4">
        <h2 className="text-section font-semibold tracking-[-0.01em] text-fg">
          Machines
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {currentGroup.machines.map((machine) => {
            const stateRes = machineState(machine, now);
            const mPill = machineStatePill(stateRes.state);
            const statusDesc =
              stateRes.state === 'unreachable'
                ? silenceText(stateRes.silentFor)
                : openProblemsText(machine.open_incidents);

            return (
              <Card
                key={machine.id}
                className="flex flex-col justify-between space-y-4 p-6 border-border shadow-none"
              >
                <div className="space-y-3">
                  <div className="flex items-start justify-between gap-3">
                    <h3 className="text-base font-semibold tracking-[-0.01em] text-fg">
                      {machine.name}
                    </h3>
                    <StatusPill state={mPill.state} label={mPill.label} />
                  </div>
                  <p className="text-caption text-muted">
                    Last heard from {formatRelative(machine.last_seen, now)}
                  </p>
                  <p className="text-body text-muted">{statusDesc}</p>
                </div>
              </Card>
            );
          })}
        </div>
      </div>

      {/* Customer Incident Counts */}
      <div className="space-y-6 pt-4 border-t border-border">
        <h2 className="text-section font-semibold tracking-[-0.01em] text-fg">
          Incident counts
        </h2>

        {/* Summary Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
          <Card className="p-6 border-border shadow-none">
            <h3 className="text-caption text-muted font-normal">Total incidents</h3>
            <p className="text-caption text-muted/80">Last 12 weeks</p>
            <p className="text-3xl font-semibold text-fg tracking-tight mt-1">
              {total12Weeks}
            </p>
          </Card>

          <Card className="p-6 border-border shadow-none">
            <h3 className="text-caption text-muted font-normal">Most common problem</h3>
            <p className="text-caption text-muted/80">Last 12 weeks</p>
            <p className="text-base font-semibold text-fg tracking-tight mt-1 truncate" title={topProblemText}>
              {topProblemText}
            </p>
          </Card>
        </div>

        {/* Weekly Bar Chart */}
        <Card className="p-6 border-border shadow-none space-y-4">
          <h3 className="text-base font-semibold tracking-[-0.01em] text-fg">
            Incidents by week
          </h3>

          <div
            className="w-full h-[240px] sm:h-[300px]"
            role="img"
            aria-label={chartAriaLabel}
          >
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={weeklyTotals}
                margin={{ top: 16, right: 16, bottom: 8, left: -20 }}
              >
                <CartesianGrid
                  stroke="var(--border)"
                  strokeDasharray="3 3"
                  vertical={false}
                />
                <XAxis
                  dataKey="week"
                  stroke="var(--fg-muted)"
                  fontSize={12}
                  tickLine={false}
                  axisLine={{ stroke: 'var(--border)' }}
                />
                <YAxis
                  allowDecimals={false}
                  stroke="var(--fg-muted)"
                  fontSize={12}
                  tickLine={false}
                  axisLine={{ stroke: 'var(--border)' }}
                />
                <Tooltip
                  cursor={{ fill: 'var(--hover)' }}
                  content={<CountsTooltip />}
                  isAnimationActive={false}
                />
                <Bar
                  dataKey="count"
                  fill="var(--blue-300)"
                  radius={[4, 4, 0, 0]}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* Weekly Counts Breakdown Table */}
        <Card className="border-border shadow-none overflow-hidden">
          <div className="p-6 border-b border-border">
            <h3 className="text-base font-semibold tracking-[-0.01em] text-fg">
              Weekly breakdown
            </h3>
          </div>
          {sortedTableData.length === 0 ? (
            <div className="p-6 text-center text-muted text-body">
              No incident data recorded.
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Week starting</TableHead>
                  <TableHead>Problem</TableHead>
                  <TableHead className="text-right">Incidents</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {sortedTableData.map((row, idx) => {
                  const faultName =
                    FAULT_TYPE_NAMES[row.fault_type]?.name || row.fault_type;
                  return (
                    <TableRow key={`${row.week_start}-${row.fault_type}-${row.machine_id}-${idx}`}>
                      <TableCell className="font-mono text-caption text-muted">
                        {row.week_start}
                      </TableCell>
                      <TableCell className="font-medium text-fg">
                        {faultName}
                      </TableCell>
                      <TableCell className="text-right font-medium">
                        {row.count}
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          )}
        </Card>
      </div>

      <PrivacyFooter text={ADMIN_PRIVACY_LINE} />
    </div>
  );
}

export default function AdminCustomerPage() {
  return (
    <RoleGuard>
      <Suspense fallback={<CustomerDetailSkeleton />}>
        <AdminCustomerContent />
      </Suspense>
    </RoleGuard>
  );
}
