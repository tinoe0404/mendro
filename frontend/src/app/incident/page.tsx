'use client';

import React, { useEffect, useState, useRef, Suspense } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { useIncident, useDevScenario } from '@/hooks';
import { useDataSource } from '@/data/provider';
import { FAULT_TYPE_NAMES } from '@/lib/names';
import { attemptsOf } from '@/lib/attempts';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Tabs } from '@/components/ui/Tabs';
import { OutcomeCard } from '@/components/incident/OutcomeCard';
import { Timeline } from '@/components/incident/Timeline';
import { PlanCard } from '@/components/incident/PlanCard';
import { VerifierPanel } from '@/components/incident/VerifierPanel';
import { ResultCard } from '@/components/incident/ResultCard';
import { NotificationsCard } from '@/components/incident/NotificationsCard';
import { AuditCard } from '@/components/incident/AuditCard';

function IncidentDetailSkeleton() {
  return (
    <div className="animate-pulse space-y-8 max-w-[1040px] mx-auto py-8 px-4 sm:px-8">
      <h1 className="sr-only">Loading incident</h1>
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
    <div className="max-w-[1040px] mx-auto py-12 px-4 sm:px-8">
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
    </div>
  );
}

function IncidentContent() {
  const searchParams = useSearchParams();
  const id = searchParams.get('id');
  const source = useDataSource();

  useDevScenario(source);

  const isValidId = Boolean(id && /^INC-\d{4,}$/.test(id));
  const { data: incident, error, isLoading, mutate } = useIncident(isValidId ? id : null);

  const [selectedAttempt, setSelectedAttempt] = useState<number | null>(null);
  const userSelectedRef = useRef(false);

  const pageTitle = isValidId && id ? `${id} · Mendro` : 'Incident detail · Mendro';

  useEffect(() => {
    document.title = pageTitle;
  }, [pageTitle]);

  if (!isValidId) {
    return (
      <>
        <title>{pageTitle}</title>
        <IncidentNotFound />
      </>
    );
  }

  if (isLoading) {
    return <IncidentDetailSkeleton />;
  }

  if (error) {
    return (
      <div className="max-w-[1040px] mx-auto py-12 px-4 sm:px-8">
        <title>{pageTitle}</title>
        <Card className="text-center py-12">
          <h2 className="text-section font-semibold text-fg tracking-[-0.01em] mb-2">
            Mendro could not load the latest readings.
          </h2>
          <p className="text-body text-muted mb-6">
            Something went wrong while connecting to the system.
          </p>
          <Button onClick={() => mutate()}>Retry</Button>
        </Card>
      </div>
    );
  }

  if (!incident) {
    return <IncidentNotFound />;
  }

  const nowSec =
    (source as any)?.clock?.now?.() ?? Math.floor(Date.now() / 1000);
  const faultName =
    FAULT_TYPE_NAMES[incident.fault_type]?.name ?? incident.fault_type;

  const attempts = attemptsOf(incident);
  const latestAttempt = attempts.length > 0 ? attempts[attempts.length - 1].attempt : 1;
  const activeAttempt =
    userSelectedRef.current && selectedAttempt !== null ? selectedAttempt : latestAttempt;

  const handleTabChange = (id: string) => {
    userSelectedRef.current = true;
    const num = parseInt(id.replace('attempt-', ''), 10);
    setSelectedAttempt(num);
  };

  const policyVersion =
    incident.decisions?.[incident.decisions.length - 1]?.policy_version ?? '1';

  return (
    <div className="max-w-[1040px] mx-auto py-8 px-4 sm:px-8">
      <title>{pageTitle}</title>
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

        <Card>
          <Timeline incident={incident} nowSec={nowSec} />
        </Card>

        {/* Plan and safety checks */}
        {attempts.length === 0 ? (
          <div className="space-y-8">
            <Card>
              <h3 className="text-section font-semibold text-fg tracking-[-0.01em] mb-2">
                Repair plan
              </h3>
              <p className="text-body text-muted">
                No repair plan was needed for this incident.
              </p>
            </Card>
            <VerifierPanel incident={incident} />
          </div>
        ) : attempts.length === 1 ? (
          <div className="space-y-8">
            <PlanCard
              plan={attempts[0].plan}
              attempt={attempts[0].attempt}
              faultType={incident.fault_type}
              policyVersion={attempts[0].decision?.policy_version || policyVersion}
              hasEarlierPlan={false}
            />
            <VerifierPanel incident={incident} attempt={attempts[0].attempt} />
          </div>
        ) : (
          <section aria-label="Plan and safety checks" className="space-y-4">
            <Tabs
              items={attempts.map((item) => {
                const verdictLabel =
                  item.decision?.verdict === 'BLOCK'
                    ? 'Stopped'
                    : item.decision?.verdict === 'APPROVE'
                    ? 'Approved'
                    : item.decision?.verdict === 'DEFER'
                    ? 'Held'
                    : 'In progress';
                return {
                  id: `attempt-${item.attempt}`,
                  label: `Attempt ${item.attempt} · ${verdictLabel}`,
                  content: (
                    <div className="space-y-8 pt-4">
                      <PlanCard
                        plan={item.plan}
                        attempt={item.attempt}
                        faultType={incident.fault_type}
                        policyVersion={item.decision?.policy_version || policyVersion}
                        hasEarlierPlan={item.attempt > 1}
                      />
                      <VerifierPanel incident={incident} attempt={item.attempt} />
                    </div>
                  ),
                };
              })}
              activeTab={`attempt-${activeAttempt}`}
              onChange={handleTabChange}
            />
          </section>
        )}

        <ResultCard incident={incident} />

        <NotificationsCard
          notifications={incident.notifications}
          nowSec={nowSec}
        />

        <AuditCard audit={incident.audit} />
      </div>
    </div>
  );
}

export default function IncidentDetailPage() {
  return (
    <Suspense fallback={<IncidentDetailSkeleton />}>
      <IncidentContent />
    </Suspense>
  );
}
