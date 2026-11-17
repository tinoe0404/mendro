'use client';

import React from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import { useIncidentCounts } from '@/hooks/useIncidentCounts';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { PageHeader } from '@/components/ui/PageHeader';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Skeleton } from '@/components/ui/Skeleton';
import { PrivacyFooter } from '@/components/ui/PrivacyFooter';
import { RoleGuard } from '@/components/remote/RoleGuard';
import {
  totalsByWeek,
  windowTotal,
  mostCommon,
  toCsv,
} from '@/lib/counts';
import { downloadText } from '@/lib/download';
import { FAULT_TYPE_NAMES } from '@/lib/names';
import { AlertTriangle, Download } from 'lucide-react';
import type { IncidentCount } from '@/lib/types';

function CountsSkeleton() {
  return (
    <div className="space-y-8 py-4">
      <h1 className="sr-only">Loading incident counts</h1>
      <div className="pb-6 border-b border-border">
        <Skeleton className="h-9 w-48 mb-2" />
        <Skeleton className="h-5 w-80" />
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

      <Card className="p-6 space-y-4 border-border shadow-none">
        <Skeleton className="h-6 w-32" />
        <div className="space-y-2">
          {[1, 2, 3, 4, 5].map((i) => (
            <Skeleton key={i} className="h-10 w-full" />
          ))}
        </div>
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

function CountsContent() {
  useDocumentTitle('Incident counts · Mendro');
  const { data, isLoading, error, mutate } = useIncidentCounts();

  if (isLoading && !data && !error) {
    return <CountsSkeleton />;
  }

  if (error && !data) {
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
            <Button variant="secondary" size="sm" onClick={() => mutate()}>
              Retry
            </Button>
          </div>
        </Card>
      </div>
    );
  }

  const counts: IncidentCount[] = data || [];
  const weeklyTotals = totalsByWeek(counts);
  const total12Weeks = windowTotal(counts, 12);
  const topProblem = mostCommon(counts, 12);
  const activeWeeksCount = weeklyTotals.filter((w) => w.count > 0).length;

  const chartAriaLabel = `Bar chart showing incident counts over ${weeklyTotals.length} weeks, total ${total12Weeks} incidents.`;

  const sortedTableData = [...counts].sort((a, b) => {
    const weekCmp = b.week_start.localeCompare(a.week_start);
    if (weekCmp !== 0) return weekCmp;
    return a.fault_type.localeCompare(b.fault_type);
  });

  const handleExportCsv = () => {
    const csvContent = toCsv(counts);
    downloadText('mendro-incident-counts.csv', csvContent);
  };

  const topProblemText = topProblem
    ? `${FAULT_TYPE_NAMES[topProblem.fault]?.name || topProblem.fault} (${topProblem.count})`
    : 'None';

  return (
    <div className="space-y-8 py-4">
      <title>Incident counts · Mendro</title>
      <PageHeader
        title="Incident counts"
        description="Aggregated counts from the fleet. Used to spot repeated problems."
      />

      {/* Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-6">
        <Card className="p-6 border-border shadow-none">
          <h2 className="text-caption text-muted font-normal">
            Total incidents
          </h2>
          <p className="text-caption text-muted/80">Last 12 weeks</p>
          <p className="text-3xl font-semibold text-fg tracking-tight mt-1">
            {total12Weeks}
          </p>
        </Card>

        <Card className="p-6 border-border shadow-none">
          <h2 className="text-caption text-muted font-normal">
            Most common problem
          </h2>
          <p className="text-caption text-muted/80">Last 12 weeks</p>
          <p className="text-base font-semibold text-fg tracking-tight mt-1 truncate" title={topProblemText}>
            {topProblemText}
          </p>
        </Card>

        <Card className="p-6 border-border shadow-none">
          <h2 className="text-caption text-muted font-normal">
            Active weeks
          </h2>
          <p className="text-caption text-muted/80">Weeks with incidents</p>
          <p className="text-3xl font-semibold text-fg tracking-tight mt-1">
            {activeWeeksCount}
          </p>
        </Card>
      </div>

      {/* Recharts BarChart */}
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

      {/* Detailed Table and Export */}
      <Card className="p-6 border-border shadow-none space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h2 className="text-section font-semibold tracking-[-0.01em] text-fg">
              Weekly breakdown
            </h2>
            <p className="text-caption text-muted mt-0.5">
              Counts are updated when machines check in.
            </p>
          </div>

          <Button
            variant="ghost"
            size="sm"
            onClick={handleExportCsv}
            className="flex items-center gap-1.5 self-start sm:self-auto text-caption"
          >
            <Download className="w-4 h-4" strokeWidth={1.5} />
            Export CSV
          </Button>
        </div>

        {/* Desktop Table View */}
        <div className="hidden sm:block overflow-x-auto">
          <table className="w-full text-left border-collapse text-body">
            <thead>
              <tr className="border-b border-border text-muted text-caption bg-hover/50">
                <th scope="col" className="py-3 px-4 font-medium">
                  Week
                </th>
                <th scope="col" className="py-3 px-4 font-medium">
                  Fault
                </th>
                <th scope="col" className="py-3 px-4 font-medium text-right">
                  Incidents
                </th>
              </tr>
            </thead>
            <tbody>
              {sortedTableData.map((item, idx) => (
                <tr
                  key={`${item.week_start}-${item.fault_type}-${idx}`}
                  className="border-b border-border last:border-b-0 hover:bg-hover transition-colors h-12"
                >
                  <td className="py-3 px-4 font-mono text-caption text-muted">
                    {item.week_start}
                  </td>
                  <td className="py-3 px-4 text-fg font-medium">
                    {FAULT_TYPE_NAMES[item.fault_type]?.name || item.fault_type}
                  </td>
                  <td className="py-3 px-4 text-right font-mono font-medium text-fg">
                    {item.count}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Mobile Cards View (< sm) */}
        <div data-testid="counts-mobile-cards" className="sm:hidden space-y-3">
          {sortedTableData.map((item, idx) => (
            <div
              key={`m-${item.week_start}-${item.fault_type}-${idx}`}
              className="p-3 border border-border rounded-btn bg-surface space-y-1.5"
            >
              <div className="flex justify-between items-center text-caption text-muted">
                <span className="font-mono">{item.week_start}</span>
                <span className="font-semibold text-fg">
                  {item.count} {item.count === 1 ? 'incident' : 'incidents'}
                </span>
              </div>
              <p className="text-body font-medium text-fg">
                {FAULT_TYPE_NAMES[item.fault_type]?.name || item.fault_type}
              </p>
            </div>
          ))}
        </div>
      </Card>

      <PrivacyFooter />
    </div>
  );
}

export default function CountsPage() {
  return (
    <RoleGuard>
      <CountsContent />
    </RoleGuard>
  );
}
