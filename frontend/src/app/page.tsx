'use client';

import React from 'react';
import { getViewMode } from '@/lib/viewMode';
import { useOverview, useSettings, useDevScenario } from '@/hooks';
import { useDataSource } from '@/data/provider';
import { PageHeader } from '@/components/ui/PageHeader';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Skeleton } from '@/components/ui/Skeleton';
import { StatusBanner } from '@/components/overview/StatusBanner';
import { Gauge } from '@/components/overview/Gauge';
import { StatusStrip } from '@/components/overview/StatusStrip';
import { formatRelative } from '@/lib/format';
import { AlertTriangle } from 'lucide-react';

function OverviewSkeleton() {
  return (
    <div className="space-y-8" aria-label="Loading overview">
      {/* PageHeader Skeleton */}
      <div className="pb-6 border-b border-border">
        <Skeleton className="h-9 w-40 mb-2" />
        <Skeleton className="h-5 w-48" />
      </div>

      {/* Banner Skeleton */}
      <Skeleton className="h-24 w-full rounded-card" />

      {/* Gauges Skeleton */}
      <Card>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-6">
          <div className="space-y-3">
            <Skeleton className="h-4 w-20" />
            <Skeleton className="h-10 w-24" />
            <Skeleton className="h-2 w-full rounded-full" />
          </div>
          <div className="space-y-3">
            <Skeleton className="h-4 w-24" />
            <Skeleton className="h-10 w-24" />
            <Skeleton className="h-2 w-full rounded-full" />
          </div>
          <div className="space-y-3">
            <Skeleton className="h-4 w-20" />
            <Skeleton className="h-10 w-24" />
            <Skeleton className="h-2 w-full rounded-full" />
          </div>
        </div>
      </Card>

      {/* Strip Skeleton */}
      <Card className="p-4">
        <Skeleton className="h-6 w-full" />
      </Card>

      {/* Muted line Skeleton */}
      <Skeleton className="h-4 w-96" />
    </div>
  );
}

export default function RootPage() {
  const view = getViewMode();
  const source = useDataSource();

  useDevScenario(source);

  const {
    data: overview,
    error: overviewError,
    isLoading: overviewLoading,
    mutate: mutateOverview,
  } = useOverview();

  const {
    data: settings,
    mutate: mutateSettings,
  } = useSettings();

  if (view === 'remote') {
    return (
      <main className="py-8">
        <h1 className="text-2xl font-bold mb-2">Fleet Overview</h1>
        <p className="text-sm">This page is built in Task 14.</p>
      </main>
    );
  }

  const handleRetry = () => {
    mutateOverview();
    mutateSettings();
  };

  // Loading state (no earlier data)
  if (overviewLoading && !overview && !overviewError) {
    return <OverviewSkeleton />;
  }

  // Error state without prior data
  if (overviewError && !overview) {
    return (
      <div className="space-y-8 py-4">
        <PageHeader title="Overview" />
        <Card className="border-border">
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
            <div className="flex items-start gap-3">
              <AlertTriangle
                className="w-5 h-5 text-fg shrink-0 mt-0.5"
                strokeWidth={1.5}
                aria-hidden="true"
              />
              <div>
                <p className="text-base font-medium text-fg">
                  Mendro could not load the latest readings.
                </p>
                <p className="text-body text-muted mt-1">
                  Please check your connection and try again.
                </p>
              </div>
            </div>
            <Button variant="secondary" size="sm" onClick={handleRetry}>
              Retry
            </Button>
          </div>
        </Card>
      </div>
    );
  }

  if (!overview) {
    return <OverviewSkeleton />;
  }

  const cpuLimit = settings?.thresholds.cpu_pct ?? 90;
  const ramLimit = settings?.thresholds.ram_pct ?? 90;
  const diskLimit = settings?.thresholds.disk_pct ?? 90;

  return (
    <div className="space-y-8">
      {/* Page Header */}
      <PageHeader
        title="Overview"
        description={overview.machine_name}
      />

      {/* Error banner when earlier data exists */}
      {overviewError && (
        <Card className="border-border bg-hover">
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
            <div>
              <p className="text-base font-medium text-fg">
                Mendro could not load the latest readings.
              </p>
              <p className="text-body text-muted mt-1">
                Showing the last known readings from{' '}
                {formatRelative(overview.latest.timestamp)}.
              </p>
            </div>
            <Button variant="secondary" size="sm" onClick={handleRetry}>
              Retry
            </Button>
          </div>
        </Card>
      )}

      {/* Status Banner */}
      <StatusBanner
        health={overview.health}
        openIncidentId={overview.open_incident_id}
      />

      {/* Gauges */}
      <Card>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-6">
          <Gauge
            label="CPU use"
            ariaLabel="CPU use"
            value={overview.latest.cpu_pct}
            limit={cpuLimit}
          />
          <Gauge
            label="Memory use"
            ariaLabel="Memory use"
            value={overview.latest.ram_pct}
            limit={ramLimit}
          />
          <Gauge
            label="Disk use"
            ariaLabel="Disk use"
            value={overview.latest.disk_pct}
            limit={diskLimit}
          />
        </div>
      </Card>

      {/* Status Strip */}
      <StatusStrip
        connectivity={overview.connectivity}
        queuedAlerts={overview.queued_alerts}
        lastUpdated={overview.latest.timestamp}
        policyVersion={overview.policy_version}
      />

      {/* Upcoming features note */}
      <p className="text-body text-muted">
        The score chart, progress tracker and recent incidents arrive in the next task.
      </p>
    </div>
  );
}
