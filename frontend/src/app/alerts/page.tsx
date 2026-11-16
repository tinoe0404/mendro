'use client';

import React, { useState, useRef, Suspense } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { AlertTriangle } from 'lucide-react';
import { useAlerts, useOverview, useIncidents, useDevScenario } from '@/hooks';
import { useDataSource } from '@/data/provider';
import { incidentIdFor } from '@/lib/alerts';
import {
  getAlertStatusText,
  getAlertStatusPill,
  getChannelInfo,
} from '@/lib/alertText';
import {
  parseAlertFilters,
  serializeAlertFilters,
  type AlertStatusFilter,
} from '@/lib/alertFilters';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill } from '@/components/ui/StatusPill';
import { EmptyState } from '@/components/ui/EmptyState';
import { Skeleton } from '@/components/ui/Skeleton';
import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
} from '@/components/ui/Table';
import { OfflineBanner } from '@/components/alerts/OfflineBanner';
import { DevControls } from '@/components/dev/DevControls';
import type { Notification } from '@/lib/types';

const PAGE_SIZE = 20;

const FILTER_TABS: { id: AlertStatusFilter; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'waiting', label: 'Waiting' },
  { id: 'sent', label: 'Sent' },
  { id: 'failed', label: 'Failed' },
];

function AlertsPageSkeleton() {
  return (
    <div
      className="space-y-8 max-w-[1040px] mx-auto py-8 px-4 sm:px-8"
      aria-label="Loading alerts"
    >
      <div className="space-y-2">
        <Skeleton className="h-8 w-40" />
        <Skeleton className="h-4 w-72" />
      </div>
      <div className="flex gap-4 border-b border-border pb-2">
        <Skeleton className="h-8 w-20" />
        <Skeleton className="h-8 w-24" />
        <Skeleton className="h-8 w-20" />
      </div>
      <Card className="p-0 overflow-hidden">
        <div className="divide-y divide-border">
          {[1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="p-4 flex items-center justify-between gap-4">
              <Skeleton className="h-4 w-28" />
              <Skeleton className="h-4 w-1/3" />
              <Skeleton className="h-6 w-20 rounded-full" />
              <Skeleton className="h-4 w-20" />
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

function AlertsContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const source = useDataSource();

  useDevScenario(source);

  const {
    data: alertsData,
    error: alertsError,
    isLoading: alertsLoading,
    mutate: mutateAlerts,
  } = useAlerts();

  const {
    data: overview,
    mutate: mutateOverview,
  } = useOverview();

  const {
    data: incidents,
  } = useIncidents();

  const filters = parseAlertFilters(searchParams);
  const [expandedIds, setExpandedIds] = useState<Set<string>>(new Set());
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const isOffline = overview?.connectivity === 'offline';
  const queuedCount = overview?.queued_alerts ?? 0;
  const nowSec =
    (source as any)?.clock?.now?.() ??
    overview?.latest?.timestamp ??
    Math.floor(Date.now() / 1000);

  const updateFilters = (patch: Partial<typeof filters>) => {
    const next = { ...filters, ...patch };
    if (patch.status && patch.status !== filters.status) {
      next.page = 1;
    }
    const query = serializeAlertFilters(next);
    router.replace(query ? `/alerts?${query}` : '/alerts', { scroll: false });
  };

  const handleTabKeyDown = (e: React.KeyboardEvent, index: number) => {
    let nextIdx = -1;
    if (e.key === 'ArrowRight') {
      e.preventDefault();
      nextIdx = (index + 1) % FILTER_TABS.length;
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      nextIdx = (index - 1 + FILTER_TABS.length) % FILTER_TABS.length;
    } else if (e.key === 'Home') {
      e.preventDefault();
      nextIdx = 0;
    } else if (e.key === 'End') {
      e.preventDefault();
      nextIdx = FILTER_TABS.length - 1;
    }

    if (nextIdx !== -1) {
      const nextTab = FILTER_TABS[nextIdx];
      updateFilters({ status: nextTab.id });
      tabRefs.current[nextIdx]?.focus();
    }
  };

  const toggleExpand = (id: string) => {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  if (alertsLoading && !alertsData) {
    return <AlertsPageSkeleton />;
  }

  if (alertsError && (!alertsData || alertsData.length === 0)) {
    return (
      <main className="max-w-[1040px] mx-auto py-8 px-4 sm:px-8 space-y-8">
        <PageHeader
          title="Alerts"
          description="Messages Mendro sends you about incidents."
        />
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
                  Mendro could not load the alerts.
                </p>
                <p className="text-body text-muted mt-1">
                  Please check your connection and try again.
                </p>
              </div>
            </div>
            <Button variant="secondary" size="sm" onClick={() => mutateAlerts()}>
              Retry
            </Button>
          </div>
        </Card>
      </main>
    );
  }

  const allAlerts: Notification[] = alertsData ?? [];

  // Live count per tab
  const counts: Record<AlertStatusFilter, number> = {
    all: allAlerts.length,
    waiting: allAlerts.filter((a) => a.status === 'queued').length,
    sent: allAlerts.filter((a) => a.status === 'sent').length,
    failed: allAlerts.filter((a) => a.status === 'failed').length,
  };

  // Filter alerts by status
  const filteredAlerts = allAlerts.filter((alert) => {
    if (filters.status === 'waiting') return alert.status === 'queued';
    if (filters.status === 'sent') return alert.status === 'sent';
    if (filters.status === 'failed') return alert.status === 'failed';
    return true;
  });

  // Sort newest first by created_at
  const sortedAlerts = [...filteredAlerts].sort(
    (a, b) => (b.created_at || 0) - (a.created_at || 0)
  );

  // Pagination
  const totalItems = sortedAlerts.length;
  const totalPages = Math.max(1, Math.ceil(totalItems / PAGE_SIZE));
  const currentPage = Math.min(Math.max(1, filters.page), totalPages);
  const startIndex = (currentPage - 1) * PAGE_SIZE;
  const pageItems = sortedAlerts.slice(startIndex, startIndex + PAGE_SIZE);

  return (
    <main className="max-w-[1040px] mx-auto py-8 px-4 sm:px-8 space-y-8">
      {/* Page Header */}
      <PageHeader
        title="Alerts"
        description="Messages Mendro sends you about incidents."
      />

      {/* Offline Banner */}
      <OfflineBanner connectivity={overview?.connectivity || 'online'} queuedCount={queuedCount} />

      {/* Empty State when 0 alerts in system */}
      {allAlerts.length === 0 ? (
        <EmptyState
          title="No alerts yet"
          description="When Mendro has something to tell you, it will appear here."
        />
      ) : (
        <div className="space-y-6">
          {/* Status Filter Tabs */}
          <div
            role="tablist"
            aria-label="Filter alerts by status"
            className="flex items-center gap-1 sm:gap-2 overflow-x-auto border-b border-border pb-px"
          >
            {FILTER_TABS.map((tab, idx) => {
              const isSelected = filters.status === tab.id;
              const count = counts[tab.id];

              return (
                <button
                  key={tab.id}
                  ref={(el) => {
                    tabRefs.current[idx] = el;
                  }}
                  role="tab"
                  id={`alert-tab-${tab.id}`}
                  aria-selected={isSelected}
                  tabIndex={isSelected ? 0 : -1}
                  onClick={() => updateFilters({ status: tab.id })}
                  onKeyDown={(e) => handleTabKeyDown(e, idx)}
                  className={`px-3 sm:px-4 py-2.5 text-body font-medium transition-colors duration-150 ease-out border-b-2 -mb-px whitespace-nowrap focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 focus-visible:ring-offset-2 focus-visible:ring-offset-bg ${
                    isSelected
                      ? 'border-fg text-fg'
                      : 'border-transparent text-muted hover:text-fg hover:border-border'
                  }`}
                >
                  {tab.label} ({count})
                </button>
              );
            })}
          </div>

          {/* Results Summary with aria-live */}
          <div aria-live="polite" className="text-caption text-muted">
            {totalItems > 0 && (
              <span>
                Showing {pageItems.length} of {totalItems} alerts
              </span>
            )}
          </div>

          {/* No Match State for current filter */}
          {pageItems.length === 0 ? (
            <Card className="py-12 flex flex-col items-center justify-center text-center">
              <p className="text-body font-medium text-fg">
                No alerts match this filter.
              </p>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => updateFilters({ status: 'all' })}
                className="mt-4"
              >
                Show all
              </Button>
            </Card>
          ) : (
            <>
              {/* Desktop Table View (>= 640px) */}
              <Card className="p-0 overflow-hidden hidden sm:block">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Channel</TableHead>
                      <TableHead className="w-1/2">Message</TableHead>
                      <TableHead>Status</TableHead>
                      <TableHead>Incident</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {pageItems.map((alert) => {
                      const channelInfo = getChannelInfo(alert.channel);
                      const ChannelIcon = channelInfo.icon;
                      const pillConfig = getAlertStatusPill(alert.status);
                      const statusText = getAlertStatusText(alert, { isOffline, nowSec });
                      const incidentId = incidentIdFor(alert.id, incidents || []);
                      const isExpanded = expandedIds.has(alert.id);

                      return (
                        <TableRow key={alert.id}>
                          {/* Channel */}
                          <TableCell className="whitespace-nowrap">
                            <div className="flex items-center gap-2 font-medium text-fg">
                              <ChannelIcon
                                className="w-4 h-4 text-muted shrink-0"
                                strokeWidth={1.5}
                                aria-hidden="true"
                              />
                              <span>{channelInfo.name}</span>
                            </div>
                          </TableCell>

                          {/* Message */}
                          <TableCell>
                            <div className="space-y-1">
                              <p
                                className={`text-body text-muted leading-relaxed ${
                                  isExpanded ? '' : 'line-clamp-2'
                                }`}
                              >
                                {alert.message}
                              </p>
                              <button
                                type="button"
                                aria-expanded={isExpanded}
                                onClick={() => toggleExpand(alert.id)}
                                className="text-caption font-medium text-fg hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 rounded"
                              >
                                {isExpanded ? 'Show less' : 'Show full message'}
                              </button>
                            </div>
                          </TableCell>

                          {/* Status */}
                          <TableCell>
                            <div className="space-y-1">
                              <div>
                                <StatusPill
                                  state={pillConfig.state}
                                  label={pillConfig.label}
                                  role="presentation"
                                />
                              </div>
                              <p className="text-caption text-muted">{statusText}</p>
                            </div>
                          </TableCell>

                          {/* Incident */}
                          <TableCell className="whitespace-nowrap">
                            {incidentId ? (
                              <Link
                                href={`/incident/?id=${incidentId}`}
                                className="font-mono text-body text-fg hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 rounded"
                              >
                                {incidentId}
                              </Link>
                            ) : (
                              <span className="text-caption text-muted">None</span>
                            )}
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              </Card>

              {/* Mobile Card Layout (< 640px) */}
              <div
                className="space-y-4 sm:hidden"
                role="feed"
                aria-label="Alerts list"
              >
                {pageItems.map((alert) => {
                  const channelInfo = getChannelInfo(alert.channel);
                  const ChannelIcon = channelInfo.icon;
                  const pillConfig = getAlertStatusPill(alert.status);
                  const statusText = getAlertStatusText(alert, { isOffline, nowSec });
                  const incidentId = incidentIdFor(alert.id, incidents || []);
                  const isExpanded = expandedIds.has(alert.id);

                  return (
                    <Card key={alert.id} className="p-4 space-y-3">
                      <div className="flex items-center justify-between gap-2 flex-wrap">
                        <div className="flex items-center gap-2 font-medium text-fg text-body">
                          <ChannelIcon
                            className="w-4 h-4 text-muted shrink-0"
                            strokeWidth={1.5}
                            aria-hidden="true"
                          />
                          <span>{channelInfo.name}</span>
                        </div>
                        <StatusPill
                          state={pillConfig.state}
                          label={pillConfig.label}
                          role="presentation"
                        />
                      </div>

                      <div className="space-y-1">
                        <p
                          className={`text-body text-muted leading-relaxed ${
                            isExpanded ? '' : 'line-clamp-2'
                          }`}
                        >
                          {alert.message}
                        </p>
                        <button
                          type="button"
                          aria-expanded={isExpanded}
                          onClick={() => toggleExpand(alert.id)}
                          className="text-caption font-medium text-fg hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 rounded"
                        >
                          {isExpanded ? 'Show less' : 'Show full message'}
                        </button>
                      </div>

                      <div className="pt-2 border-t border-border flex items-center justify-between gap-2 text-caption text-muted">
                        <span>{statusText}</span>
                        {incidentId ? (
                          <Link
                            href={`/incident/?id=${incidentId}`}
                            className="font-mono text-fg hover:underline"
                          >
                            {incidentId}
                          </Link>
                        ) : (
                          <span>None</span>
                        )}
                      </div>
                    </Card>
                  );
                })}
              </div>

              {/* Pagination Controls */}
              {totalPages > 1 && (
                <div className="flex items-center justify-between pt-4 border-t border-border">
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={currentPage <= 1}
                    onClick={() => updateFilters({ page: currentPage - 1 })}
                  >
                    Previous
                  </Button>
                  <span className="text-body text-muted">
                    Page {currentPage} of {totalPages}
                  </span>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={currentPage >= totalPages}
                    onClick={() => updateFilters({ page: currentPage + 1 })}
                  >
                    Next
                  </Button>
                </div>
              )}
            </>
          )}
        </div>
      )}

      {/* Dev Controls */}
      <DevControls
        source={source}
        isOffline={isOffline}
        onToggleOffline={() => {
          mutateAlerts();
          mutateOverview();
        }}
      />
    </main>
  );
}

export default function AlertsPage() {
  return (
    <Suspense fallback={<AlertsPageSkeleton />}>
      <AlertsContent />
    </Suspense>
  );
}
