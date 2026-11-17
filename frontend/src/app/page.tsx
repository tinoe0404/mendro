'use client';

import React from 'react';
import { getViewMode } from '@/lib/viewMode';
import { useOverview, useSettings, useIncidents, useDevScenario, useDocumentTitle } from '@/hooks';
import { useDataSource } from '@/data/provider';
import { PageHeader } from '@/components/ui/PageHeader';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Skeleton } from '@/components/ui/Skeleton';
import { StatusBanner } from '@/components/overview/StatusBanner';
import { IncidentStepper } from '@/components/overview/IncidentStepper';
import { Gauge } from '@/components/overview/Gauge';
import { ScoreChart } from '@/components/overview/ScoreChart';
import { RecentIncidents } from '@/components/overview/RecentIncidents';
import { StatusStrip } from '@/components/overview/StatusStrip';
import { formatRelative } from '@/lib/format';
import { AlertTriangle } from 'lucide-react';
import type { Incident } from '@/lib/types';
import { RemoteFleetView } from '@/components/remote/RemoteFleetView';
import { RoleGuard } from '@/components/remote/RoleGuard';

function OverviewSkeleton() {
  return (
    <div className="space-y-8">
      <h1 className="sr-only">Loading overview</h1>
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

      {/* Chart Skeleton */}
      <Card className="p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <Skeleton className="h-6 w-36 mb-2" />
            <Skeleton className="h-4 w-72" />
          </div>
          <Skeleton className="h-8 w-28" />
        </div>
        <Skeleton className="h-[220px] sm:h-[280px] w-full" />
      </Card>

      {/* Recent Incidents Skeleton */}
      <Card className="p-6">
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

      {/* Strip Skeleton */}
      <Card className="p-4">
        <Skeleton className="h-6 w-full" />
      </Card>
    </div>
  );
}

export default function RootPage() {
  const view = getViewMode();
  const source = useDataSource();

  const pageTitle = view === 'remote' ? 'Your machines · Mendro' : 'Overview · Mendro';
  useDocumentTitle(pageTitle);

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

  const {
    data: incidents,
    mutate: mutateIncidents,
  } = useIncidents();

  if (view === 'remote') {
    return (
      <RoleGuard>
        <title>{pageTitle}</title>
        <RemoteFleetView />
      </RoleGuard>
    );
  }

  const handleRetry = () => {
    mutateOverview();
    mutateSettings();
    mutateIncidents();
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

  // Active / just-closed incident for stepper
  let activeIncident: Incident | null = null;
  if (overview.open_incident_id) {
    activeIncident =
      incidents?.find((i) => i.id === overview.open_incident_id) ?? null;
  } else if (incidents && incidents.length > 0) {
    const newest = incidents[0];
    const currentSec =
      overview.latest?.timestamp ?? Math.floor(Date.now() / 1000);
    if (
      newest.closed_at !== null &&
      currentSec - newest.closed_at <= 60 &&
      newest.status !== 'cleared'
    ) {
      activeIncident = newest;
    }
  }

  return (
    <div className="space-y-8">
      <title>{pageTitle}</title>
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

      {/* Status Banner & Stepper */}
      <div className="space-y-3">
        <StatusBanner
          health={overview.health}
          openIncidentId={overview.open_incident_id}
        />
        {activeIncident && <IncidentStepper incident={activeIncident} />}
      </div>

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

      {/* Score Chart */}
      <ScoreChart
        series={overview.series}
        thresholds={overview.thresholds}
        incidents={incidents ?? []}
      />

      {/* Recent Incidents */}
      <RecentIncidents />

      {/* Status Strip */}
      <StatusStrip
        connectivity={overview.connectivity}
        queuedAlerts={overview.queued_alerts}
        lastUpdated={overview.latest.timestamp}
        policyVersion={overview.policy_version}
      />
    </div>
  );
}
