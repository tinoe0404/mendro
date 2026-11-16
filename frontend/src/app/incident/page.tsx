'use client';

import React, { useEffect, Suspense } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { useIncident, useDevScenario } from '@/hooks';
import { useDataSource } from '@/data/provider';
import { FAULT_TYPE_NAMES } from '@/lib/names';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { OutcomeCard } from '@/components/incident/OutcomeCard';
import { Timeline } from '@/components/incident/Timeline';
import { PlanCard } from '@/components/incident/PlanCard';
import { VerifierSlot } from '@/components/incident/VerifierSlot';
import { ResultCard } from '@/components/incident/ResultCard';
import { NotificationsCard } from '@/components/incident/NotificationsCard';
import { AuditCard } from '@/components/incident/AuditCard';

function IncidentDetailSkeleton() {
  return (
    <div className="animate-pulse space-y-8 max-w-[1040px] mx-auto py-8 px-4 sm:px-8" aria-label="Loading incident details">
      <div className="space-y-2">
        <div className="h-4 w-32 bg-hover rounded" />
        <div className="h-8 w-64 bg-hover rounded" />
      </div>
      <div className="h-40 bg-hover rounded-card" />
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        <div className="h-64 bg-hover rounded-card" />
        <div className="h-64 bg-hover rounded-card" />
      </div>
      <div className="h-28 bg-hover rounded-card" />
      <div className="h-44 bg-hover rounded-card" />
      <div className="h-32 bg-hover rounded-card" />
      <div className="h-20 bg-hover rounded-card" />
    </div>
  );
}

function IncidentNotFound() {
  return (
    <main className="max-w-[1040px] mx-auto py-12 px-4 sm:px-8">
      <Card className="text-center py-12">
        <h2 className="text-section font-semibold text-fg tracking-[-0.01em] mb-2">
          We could not find that incident.
        </h2>
        <p className="text-body text-muted mb-6">
          The incident may have been cleared, removed, or the link is incorrect.
        </p>
        <Link
          href="/incidents/"
          className="inline-flex items-center justify-center h-10 px-4 rounded-button font-medium text-body bg-fg text-bg hover:opacity-90 transition-opacity"
        >
          Back to all incidents
        </Link>
      </Card>
    </main>
  );
}

function IncidentContent() {
  const searchParams = useSearchParams();
  const id = searchParams.get('id');
  const source = useDataSource();

  useDevScenario(source);

  const isValidId = Boolean(id && /^INC-\d{4,}$/.test(id));
  const { data: incident, error, isLoading, mutate } = useIncident(isValidId ? id : null);

  useEffect(() => {
    if (isValidId && id) {
      document.title = `${id} · Mendro`;
    }
  }, [isValidId, id]);

  if (!isValidId) {
    return <IncidentNotFound />;
  }

  if (isLoading) {
    return <IncidentDetailSkeleton />;
  }

  if (error) {
    return (
      <main className="max-w-[1040px] mx-auto py-12 px-4 sm:px-8">
        <Card className="text-center py-12">
          <h2 className="text-section font-semibold text-fg tracking-[-0.01em] mb-2">
            Mendro could not load the latest readings.
          </h2>
          <p className="text-body text-muted mb-6">
            Something went wrong while connecting to the system.
          </p>
          <Button onClick={() => mutate()}>Retry</Button>
        </Card>
      </main>
    );
  }

  if (!incident) {
    return <IncidentNotFound />;
  }

  const nowSec =
    (source as any)?.clock?.now?.() ?? Math.floor(Date.now() / 1000);
  const faultName =
    FAULT_TYPE_NAMES[incident.fault_type]?.name ?? incident.fault_type;

  const latestPlan =
    incident.plans && incident.plans.length > 0
      ? incident.plans[incident.plans.length - 1]
      : null;

  const hasEarlierPlan =
    (incident.plans && incident.plans.length > 1) ||
    incident.plans?.some((p) => p.attempt > 1);

  const policyVersion =
    incident.decisions?.[incident.decisions.length - 1]?.policy_version ?? '1';

  return (
    <main className="max-w-[1040px] mx-auto py-8 px-4 sm:px-8">
      {/* Breadcrumb */}
      <nav aria-label="Breadcrumb" className="mb-3">
        <ol className="flex items-center gap-2 text-caption">
          <li>
            <Link
              href="/incidents/"
              className="text-muted hover:text-fg transition-colors"
            >
              Incidents
            </Link>
          </li>
          <li className="text-border" aria-hidden="true">
            /
          </li>
          <li className="text-fg font-mono font-medium" aria-current="page">
            {incident.id}
          </li>
        </ol>
      </nav>

      {/* Page Title */}
      <h1 className="text-page font-semibold text-fg tracking-[-0.01em] mb-8">
        {faultName}
      </h1>

      {/* Content Stack */}
      <div className="space-y-8">
        <OutcomeCard incident={incident} />

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8 items-start">
          <Card>
            <Timeline incident={incident} nowSec={nowSec} />
          </Card>
          {latestPlan ? (
            <PlanCard
              plan={latestPlan}
              attempt={latestPlan.attempt}
              faultType={incident.fault_type}
              policyVersion={policyVersion}
              hasEarlierPlan={hasEarlierPlan}
            />
          ) : (
            <Card>
              <h3 className="text-section font-semibold text-fg tracking-[-0.01em] mb-2">
                Repair plan
              </h3>
              <p className="text-body text-muted">
                No repair plan was needed for this incident.
              </p>
            </Card>
          )}
        </div>

        <VerifierSlot />

        <ResultCard incident={incident} />

        <NotificationsCard
          notifications={incident.notifications}
          nowSec={nowSec}
        />

        <AuditCard audit={incident.audit} />
      </div>
    </main>
  );
}

export default function IncidentDetailPage() {
  return (
    <Suspense fallback={<IncidentDetailSkeleton />}>
      <IncidentContent />
    </Suspense>
  );
}
