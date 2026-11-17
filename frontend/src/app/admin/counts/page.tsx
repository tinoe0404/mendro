'use client';

import React, { Suspense } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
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
import { RoleGuard } from '@/components/remote/RoleGuard';
import { PageHeader } from '@/components/ui/PageHeader';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Skeleton } from '@/components/ui/Skeleton';
import { Select } from '@/components/ui/Select';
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
  windowTotalFor,
  mostCommonFor,
  adminCountsToCsv,
} from '@/lib/admin';
import {
  COUNTS_HEADER_SENTENCE,
  FILTER_ALL_CUSTOMERS,
  CSV_FILE_NAME,
  ADMIN_PRIVACY_LINE,
} from '@/lib/adminText';
import { totalsByWeek, windowTotal } from '@/lib/counts';
import { downloadText } from '@/lib/download';
import { FAULT_TYPE_NAMES } from '@/lib/names';
import { AlertTriangle, Download } from 'lucide-react';
import type { FaultType, IncidentCount } from '@/lib/types';

function AdminCountsSkeleton() {
  return (
    <div className="space-y-8 py-4">
      <h1 className="sr-only">Loading incident counts</h1>
      <div className="pb-6 border-b border-border">
        <Skeleton className="h-9 w-48 mb-2" />
        <Skeleton className="h-5 w-80" />
      </div>

      <div className="flex gap-4">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-10 w-32" />
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-6">
        {[1, 2, 3].map((i) => (
          <Card key={i} className="p-6 space-y-2 border-border shadow-none">
            <Skeleton className="h-4 w-28" />
            <Skeleton className="h-8 w-20" />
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

function AdminCountsContent() {
  useDocumentTitle('Incident counts · Mendro');
  const router = useRouter();
  const searchParams = useSearchParams();
  const selectedCustomerId = searchParams.get('customer') || '';

  const { data: machinesData, error: machinesError, isLoading: machinesLoading, mutate: mutateMachines } = useMachines();
  const { data: countsData, error: countsError, isLoading: countsLoading, mutate: mutateCounts } = useIncidentCounts();

  if ((machinesLoading || countsLoading) && !machinesData && !machinesError) {
    return <AdminCountsSkeleton />;
  }

  if ((machinesError || countsError) && !machinesData) {
    return (
      <div className="space-y-8 py-4">
        <PageHeader title="Incident counts" />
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
                  Mendro could not load incident counts.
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
  const customerGroups = groupByCustomer(machines);

  // Customer map for names
  const customerMap = new Map<string, string>();
  for (const g of customerGroups) {
    customerMap.set(g.customer_id, g.customer_name);
  }

  const faultNameMap: Record<FaultType, string> = {
    disk_temp_files: FAULT_TYPE_NAMES.disk_temp_files.name,
    disk_logs: FAULT_TYPE_NAMES.disk_logs.name,
    memory_leak: FAULT_TYPE_NAMES.memory_leak.name,
    service_down: FAULT_TYPE_NAMES.service_down.name,
    config_error: FAULT_TYPE_NAMES.config_error.name,
    unknown: FAULT_TYPE_NAMES.unknown.name,
  };

  // Filter counts by selection
  const selectedCounts = selectedCustomerId
    ? allCounts.filter((c) => c.customer_id === selectedCustomerId)
    : allCounts;

  const weeklyTotals = totalsByWeek(selectedCounts);
  const thisWeekTotal = windowTotal(selectedCounts, 1);
  const fourWeekTotal = windowTotal(selectedCounts, 4);
  const twelveWeekTotal = windowTotal(selectedCounts, 12);

  const selectedCustomerName = selectedCustomerId
    ? customerMap.get(selectedCustomerId) || selectedCustomerId
    : FILTER_ALL_CUSTOMERS;

  const chartAriaLabel = `Bar chart showing incident counts for ${selectedCustomerName} over ${weeklyTotals.length} weeks, total ${twelveWeekTotal} incidents.`;

  const handleFilterChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const val = e.target.value;
    const params = new URLSearchParams(searchParams.toString());
    if (val) {
      params.set('customer', val);
    } else {
      params.delete('customer');
    }
    const q = params.toString();
    router.push(q ? `/admin/counts/?${q}` : '/admin/counts/');
  };

  const handleDownloadCsv = () => {
    const csvContent = adminCountsToCsv(selectedCounts, customerMap, faultNameMap);
    downloadText(CSV_FILE_NAME, csvContent);
  };

  const filterOptions = [
    { value: '', label: FILTER_ALL_CUSTOMERS },
    ...customerGroups.map((g) => ({
      value: g.customer_id,
      label: g.customer_name,
    })),
  ];

  return (
    <div className="space-y-8 py-4">
      <title>Incident counts · Mendro</title>
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4 pb-6 border-b border-border">
        <PageHeader
          title="Incident counts"
          description={COUNTS_HEADER_SENTENCE}
        />
        <div className="flex items-center gap-3 shrink-0">
          <Button
            variant="secondary"
            size="sm"
            onClick={handleDownloadCsv}
            className="flex items-center gap-2"
          >
            <Download className="w-4 h-4" strokeWidth={1.5} />
            <span>Download CSV</span>
          </Button>
        </div>
      </div>

      {/* Filter and controls */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div className="w-full sm:w-72">
          <label htmlFor="customer-filter" className="block text-caption text-muted mb-1 font-medium">
            Filter by customer
          </label>
          <Select
            id="customer-filter"
            aria-label="Filter by customer"
            value={selectedCustomerId}
            onChange={handleFilterChange}
            options={filterOptions}
          />
        </div>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-6">
        <Card className="p-6 border-border shadow-none">
          <h2 className="text-caption text-muted font-normal">This week</h2>
          <p className="text-3xl font-semibold text-fg tracking-tight mt-1">
            {thisWeekTotal}
          </p>
        </Card>

        <Card className="p-6 border-border shadow-none">
          <h2 className="text-caption text-muted font-normal">Last 4 weeks</h2>
          <p className="text-3xl font-semibold text-fg tracking-tight mt-1">
            {fourWeekTotal}
          </p>
        </Card>

        <Card className="p-6 border-border shadow-none">
          <h2 className="text-caption text-muted font-normal">Last 12 weeks</h2>
          <p className="text-3xl font-semibold text-fg tracking-tight mt-1">
            {twelveWeekTotal}
          </p>
        </Card>
      </div>

      {/* Weekly Bar Chart */}
      <Card className="p-6 border-border shadow-none space-y-4">
        <h2 className="text-section font-semibold tracking-[-0.01em] text-fg">
          Incidents by week
        </h2>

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

      {/* Table by Customer */}
      <div className="space-y-4">
        <h2 className="text-section font-semibold tracking-[-0.01em] text-fg">
          Counts by customer
        </h2>

        {/* Desktop Table (hidden below 640px) */}
        <Card className="hidden sm:block border-border shadow-none overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Customer</TableHead>
                <TableHead className="text-right">This week</TableHead>
                <TableHead className="text-right">Last 4 weeks</TableHead>
                <TableHead className="text-right">Last 12 weeks</TableHead>
                <TableHead>Most common problem</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {customerGroups.map((group) => {
                const c1 = windowTotalFor(allCounts, group.customer_id, 1);
                const c4 = windowTotalFor(allCounts, group.customer_id, 4);
                const c12 = windowTotalFor(allCounts, group.customer_id, 12);
                const top = mostCommonFor(allCounts, group.customer_id, 12);
                const topText = top
                  ? `${FAULT_TYPE_NAMES[top.fault]?.name || top.fault} (${top.count})`
                  : 'None';

                return (
                  <TableRow key={group.customer_id}>
                    <TableCell className="font-medium text-fg">
                      {group.customer_name}
                    </TableCell>
                    <TableCell className="text-right">{c1}</TableCell>
                    <TableCell className="text-right">{c4}</TableCell>
                    <TableCell className="text-right">{c12}</TableCell>
                    <TableCell className="text-muted">{topText}</TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </Card>

        {/* Mobile Stacked Cards (below 640px) */}
        <div className="sm:hidden space-y-4">
          {customerGroups.map((group) => {
            const c1 = windowTotalFor(allCounts, group.customer_id, 1);
            const c4 = windowTotalFor(allCounts, group.customer_id, 4);
            const c12 = windowTotalFor(allCounts, group.customer_id, 12);
            const top = mostCommonFor(allCounts, group.customer_id, 12);
            const topText = top
              ? `${FAULT_TYPE_NAMES[top.fault]?.name || top.fault} (${top.count})`
              : 'None';

            return (
              <Card
                key={group.customer_id}
                className="p-4 border-border shadow-none space-y-3"
              >
                <h3 className="font-semibold text-fg">
                  {group.customer_name}
                </h3>
                <div className="grid grid-cols-3 gap-2 text-caption">
                  <div className="bg-surface p-2 rounded border border-border">
                    <p className="text-muted">This week</p>
                    <p className="font-semibold text-fg text-base mt-0.5">{c1}</p>
                  </div>
                  <div className="bg-surface p-2 rounded border border-border">
                    <p className="text-muted">4 weeks</p>
                    <p className="font-semibold text-fg text-base mt-0.5">{c4}</p>
                  </div>
                  <div className="bg-surface p-2 rounded border border-border">
                    <p className="text-muted">12 weeks</p>
                    <p className="font-semibold text-fg text-base mt-0.5">{c12}</p>
                  </div>
                </div>
                <div className="pt-2 border-t border-border text-caption text-muted">
                  <span className="font-medium text-fg">Most common:</span> {topText}
                </div>
              </Card>
            );
          })}
        </div>
      </div>

      <PrivacyFooter text={ADMIN_PRIVACY_LINE} />
    </div>
  );
}

export default function AdminCountsPage() {
  return (
    <RoleGuard>
      <Suspense fallback={<AdminCountsSkeleton />}>
        <AdminCountsContent />
      </Suspense>
    </RoleGuard>
  );
}
