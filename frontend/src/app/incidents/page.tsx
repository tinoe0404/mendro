'use client';

import React, { useState, useEffect, useRef, Suspense } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { getViewMode } from '@/lib/viewMode';
import { useIncidents, useOverview, useDevScenario, useDocumentTitle } from '@/hooks';
import { useDataSource } from '@/data/provider';
import { PageHeader } from '@/components/ui/PageHeader';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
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
import { FAULT_TYPE_NAMES } from '@/lib/names';
import { formatRelative, formatExact } from '@/lib/format';
import { outcomeFor, actionLabel } from '@/lib/outcome';
import {
  parseFilters,
  serializeFilters,
  StatusFilter,
  FaultFilter,
  IncidentFilters,
} from '@/lib/incidentFilters';
import { AlertTriangle, X } from 'lucide-react';
import type { Incident, FaultType } from '@/lib/types';

const PAGE_SIZE = 15;

const OUTCOME_TABS: { id: StatusFilter; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'fixed', label: 'Fixed' },
  { id: 'held', label: 'Held' },
  { id: 'undone', label: 'Undone' },
  { id: 'cleared', label: 'Cleared' },
  { id: 'in_progress', label: 'In progress' },
];

const FAULT_OPTIONS: { value: FaultFilter; label: string }[] = [
  { value: 'all', label: 'All fault types' },
  { value: 'disk_temp_files', label: 'Temporary files filling disk' },
  { value: 'disk_logs', label: 'Log files filling disk' },
  { value: 'memory_leak', label: 'Memory leak' },
  { value: 'service_down', label: 'Service stopped' },
  { value: 'config_error', label: 'Configuration error' },
  { value: 'unknown', label: 'Unclassified issue' },
];

function IncidentsPageSkeleton() {
  return (
    <div className="space-y-8">
      <h1 className="sr-only">Loading incidents</h1>
      <div className="pb-6 border-b border-border">
        <Skeleton className="h-9 w-40 mb-2" />
        <Skeleton className="h-5 w-80" />
      </div>

      <Card className="p-6">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 mb-6">
          <Skeleton className="h-10 w-full sm:w-80" />
          <Skeleton className="h-10 w-48" />
        </div>
        <div className="space-y-3">
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
        </div>
      </Card>
    </div>
  );
}

function IncidentsContent() {
  useDocumentTitle('Incidents · Mendro');
  const router = useRouter();
  const searchParams = useSearchParams();
  const source = useDataSource();

  useDevScenario(source);

  const { data: allIncidents, error, isLoading, mutate } = useIncidents();
  const { data: overview } = useOverview();

  // Read URL filters
  const filters = parseFilters(searchParams);

  // Search input with debounce state
  const [searchInput, setSearchInput] = useState(filters.q);
  const debounceTimerRef = useRef<NodeJS.Timeout | null>(null);
  const resultsHeadingRef = useRef<HTMLHeadingElement | null>(null);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  // Sync search input if URL param changes externally
  useEffect(() => {
    setSearchInput(filters.q);
  }, [filters.q]);

  const updateFilters = (patch: Partial<IncidentFilters>) => {
    const next: IncidentFilters = {
      ...filters,
      ...patch,
    };

    // Any filter change resets page to 1
    if ('status' in patch || 'fault' in patch || 'q' in patch) {
      if (!('page' in patch)) {
        next.page = 1;
      }
    }

    const query = serializeFilters(next);
    router.replace(query ? `/incidents?${query}` : '/incidents', {
      scroll: false,
    });
  };

  const handleSearchChange = (val: string) => {
    setSearchInput(val);

    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
    }

    debounceTimerRef.current = setTimeout(() => {
      updateFilters({ q: val });
    }, 250);
  };

  const handleClearSearch = () => {
    setSearchInput('');
    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
    }
    updateFilters({ q: '' });
  };

  const handleClearAllFilters = () => {
    setSearchInput('');
    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
    }
    router.replace('/incidents', { scroll: false });
  };

  // Keyboard navigation for outcome tabs
  const handleTabKeyDown = (e: React.KeyboardEvent, index: number) => {
    let nextIdx = -1;
    if (e.key === 'ArrowRight') {
      e.preventDefault();
      nextIdx = (index + 1) % OUTCOME_TABS.length;
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      nextIdx = (index - 1 + OUTCOME_TABS.length) % OUTCOME_TABS.length;
    } else if (e.key === 'Home') {
      e.preventDefault();
      nextIdx = 0;
    } else if (e.key === 'End') {
      e.preventDefault();
      nextIdx = OUTCOME_TABS.length - 1;
    }

    if (nextIdx !== -1) {
      const nextTab = OUTCOME_TABS[nextIdx];
      updateFilters({ status: nextTab.id });
      tabRefs.current[nextIdx]?.focus();
    }
  };

  if (isLoading && !allIncidents) {
    return <IncidentsPageSkeleton />;
  }

  if (error && (!allIncidents || allIncidents.length === 0)) {
    return (
      <div className="space-y-8 py-4">
        <PageHeader
          title="Incidents"
          description="Everything Mendro has noticed and what it did about it."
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
                  Mendro could not load the incidents.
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

  const incidents = allIncidents ?? [];

  // Compute live outcome counts across all loaded incidents
  const counts: Record<StatusFilter, number> = {
    all: incidents.length,
    fixed: 0,
    held: 0,
    undone: 0,
    cleared: 0,
    in_progress: 0,
  };

  for (const inc of incidents) {
    const o = outcomeFor(inc);
    if (o.kind === 'fixed') counts.fixed++;
    else if (o.kind === 'held') counts.held++;
    else if (o.kind === 'undone') counts.undone++;
    else if (o.kind === 'cleared') counts.cleared++;
    else if (o.kind === 'in_progress') counts.in_progress++;
  }

  // Filter client-side
  const filtered = incidents.filter((inc) => {
    // 1. Status filter
    if (filters.status !== 'all') {
      const o = outcomeFor(inc);
      if (o.kind !== filters.status) {
        return false;
      }
    }

    // 2. Fault filter
    if (filters.fault !== 'all') {
      if (inc.fault_type !== filters.fault) {
        return false;
      }
    }

    // 3. Search query
    if (filters.q.trim() !== '') {
      const query = filters.q.trim().toLowerCase();
      const idMatch = inc.id.toLowerCase().includes(query);
      const faultName = (
        FAULT_TYPE_NAMES[inc.fault_type]?.name ?? inc.fault_type
      ).toLowerCase();
      const faultMatch = faultName.includes(query);
      const targetMatch = inc.plans?.some((p) =>
        p.target.toLowerCase().includes(query)
      );

      if (!idMatch && !faultMatch && !targetMatch) {
        return false;
      }
    }

    return true;
  });

  // Sort newest first
  const sorted = [...filtered].sort((a, b) => b.opened_at - a.opened_at);

  // Paging
  const totalCount = sorted.length;
  const totalPages = Math.max(1, Math.ceil(totalCount / PAGE_SIZE));
  const currentPage = Math.min(filters.page, totalPages);
  const startIndex = (currentPage - 1) * PAGE_SIZE;
  const pageItems = sorted.slice(startIndex, startIndex + PAGE_SIZE);

  const hasActiveFilter =
    filters.status !== 'all' || filters.fault !== 'all' || filters.q !== '';

  const nowSec =
    (source as any)?.clock?.now?.() ??
    overview?.latest?.timestamp ??
    Math.floor(Date.now() / 1000);

  const handlePageChange = (newPage: number) => {
    updateFilters({ page: newPage });
    resultsHeadingRef.current?.focus();
  };

  return (
    <div className="space-y-8">
      <title>Incidents · Mendro</title>
      {/* Page Header */}
      <PageHeader
        title="Incidents"
        description="Everything Mendro has noticed and what it did about it."
      />

      {/* Empty State (when zero incidents exist in system) */}
      {incidents.length === 0 ? (
        <EmptyState
          title="No incidents yet"
          description="When Mendro fixes something, it will appear here."
        />
      ) : (
        <div className="space-y-6">
          {/* Outcome Filter Tabs */}
          <div
            role="tablist"
            aria-label="Filter by outcome"
            className="flex items-center gap-1 sm:gap-2 overflow-x-auto border-b border-border pb-px"
          >
            {OUTCOME_TABS.map((tab, idx) => {
              const isSelected = filters.status === tab.id;
              const count = counts[tab.id];

              return (
                <button
                  key={tab.id}
                  ref={(el) => {
                    tabRefs.current[idx] = el;
                  }}
                  role="tab"
                  id={`outcome-tab-${tab.id}`}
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

          {/* Secondary Controls: Fault select, Search, Clear filters */}
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-4">
            <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 flex-1">
              {/* Fault Type Select */}
              <div className="w-full sm:w-64">
                <label htmlFor="fault-select" className="sr-only">
                  Fault type
                </label>
                <Select
                  id="fault-select"
                  aria-label="Fault type"
                  value={filters.fault}
                  options={FAULT_OPTIONS}
                  onChange={(e) =>
                    updateFilters({ fault: e.target.value as FaultFilter })
                  }
                />
              </div>

              {/* Search Input */}
              <div className="relative w-full sm:w-72">
                <label htmlFor="incident-search" className="sr-only">
                  Search
                </label>
                <Input
                  id="incident-search"
                  aria-label="Search"
                  type="text"
                  placeholder="Search id, problem, target..."
                  value={searchInput}
                  onChange={(e) => handleSearchChange(e.target.value)}
                  className="pr-8"
                />
                {searchInput && (
                  <button
                    type="button"
                    onClick={handleClearSearch}
                    aria-label="Clear search"
                    className="absolute inset-y-0 right-0 flex items-center pr-2.5 text-muted hover:text-fg focus-visible:outline-none"
                  >
                    <X className="w-4 h-4" />
                  </button>
                )}
              </div>
            </div>

            {/* Clear Filters Button */}
            {hasActiveFilter && totalCount > 0 && (
              <Button
                variant="ghost"
                size="sm"
                onClick={handleClearAllFilters}
                className="self-start sm:self-auto"
              >
                Clear filters
              </Button>
            )}
          </div>

          {/* Results Summary with aria-live */}
          <div className="flex items-center justify-between">
            <div
              aria-live="polite"
              className="text-body text-muted"
              ref={resultsHeadingRef}
              tabIndex={-1}
            >
              Showing {pageItems.length} of {totalCount}{' '}
              {totalCount === 1 ? 'incident' : 'incidents'}
            </div>
          </div>

          {/* No-Match State */}
          {totalCount === 0 ? (
            <Card className="py-12 flex flex-col items-center justify-center text-center">
              <p className="text-body font-medium text-fg">
                No incidents match these filters.
              </p>
              <p className="text-caption text-muted mt-1">
                Try loosening your filters or search keywords.
              </p>
              <Button
                variant="secondary"
                size="sm"
                onClick={handleClearAllFilters}
                className="mt-4"
              >
                Clear filters
              </Button>
            </Card>
          ) : (
            <>
              {/* Desktop Table View (>= 640px) */}
              <Card className="p-0 overflow-hidden hidden sm:block">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Time</TableHead>
                      <TableHead>What happened</TableHead>
                      <TableHead>Action</TableHead>
                      <TableHead>Outcome</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {pageItems.map((inc) => {
                      const faultName =
                        FAULT_TYPE_NAMES[inc.fault_type]?.name ??
                        inc.fault_type;
                      const action = actionLabel(inc);
                      const outcome = outcomeFor(inc);
                      const isNew =
                        inc.opened_at <= nowSec && nowSec - inc.opened_at <= 30;

                      return (
                        <TableRow
                          key={inc.id}
                          tabIndex={0}
                          role="link"
                          onClick={() => router.push(`/incident/?id=${inc.id}`)}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter' || e.key === ' ') {
                              e.preventDefault();
                              router.push(`/incident/?id=${inc.id}`);
                            }
                          }}
                          className="cursor-pointer hover:bg-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 focus-visible:ring-offset-2 focus-visible:ring-offset-bg transition-colors duration-150"
                        >
                          <TableCell className="whitespace-nowrap">
                            <span
                              title={formatExact(inc.opened_at)}
                              className="text-muted cursor-help"
                            >
                              {formatRelative(inc.opened_at, nowSec)}
                            </span>
                          </TableCell>
                          <TableCell>
                            <div className="flex items-center gap-2">
                              <Link
                                href={`/incident/?id=${inc.id}`}
                                className="font-medium text-fg hover:underline focus-visible:outline-none"
                                onClick={(e) => e.stopPropagation()}
                              >
                                {faultName}
                                <span className="sr-only"> ({inc.id})</span>
                              </Link>
                              {isNew && (
                                <span className="px-1.5 py-0.5 rounded text-caption font-medium bg-blue-300 text-black">
                                  New
                                </span>
                              )}
                            </div>
                            <span className="font-mono text-caption text-muted block mt-0.5">
                              {inc.id}
                            </span>
                          </TableCell>
                          <TableCell className="text-muted">{action}</TableCell>
                          <TableCell>
                            <div className="flex items-center gap-2 flex-wrap">
                              <StatusPill
                                state={outcome.pill}
                                label={outcome.label}
                              />
                              {outcome.note && (
                                <span className="text-caption text-muted">
                                  {outcome.note}
                                </span>
                              )}
                            </div>
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              </Card>

              {/* Mobile Card Layout (< 640px) */}
              <div
                className="space-y-3 sm:hidden"
                role="feed"
                aria-label="Incidents list"
              >
                {pageItems.map((inc) => {
                  const faultName =
                    FAULT_TYPE_NAMES[inc.fault_type]?.name ?? inc.fault_type;
                  const action = actionLabel(inc);
                  const outcome = outcomeFor(inc);
                  const isNew =
                    inc.opened_at <= nowSec && nowSec - inc.opened_at <= 30;

                  return (
                    <article key={inc.id}>
                      <Link
                        href={`/incident/?id=${inc.id}`}
                        className="block p-4 rounded-card border border-border bg-surface hover:bg-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 focus-visible:ring-offset-2 transition-colors duration-150 space-y-2"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span
                            title={formatExact(inc.opened_at)}
                            className="text-caption text-muted"
                          >
                            {formatRelative(inc.opened_at, nowSec)}
                          </span>
                          <div className="flex items-center gap-1.5">
                            {isNew && (
                              <span className="px-1.5 py-0.5 rounded text-caption font-medium bg-blue-300 text-black">
                                New
                              </span>
                            )}
                            <StatusPill
                              state={outcome.pill}
                              label={outcome.label}
                            />
                          </div>
                        </div>

                        <div>
                          <div className="font-medium text-fg text-body">
                            {faultName}
                          </div>
                          <div className="font-mono text-caption text-muted">
                            {inc.id}
                          </div>
                        </div>

                        <div className="text-caption text-muted flex items-center justify-between pt-1 border-t border-border">
                          <span>Action: {action}</span>
                          {outcome.note && <span>{outcome.note}</span>}
                        </div>
                      </Link>
                    </article>
                  );
                })}
              </div>

              {/* Paging Controls */}
              {totalPages > 1 && (
                <div className="flex items-center justify-between pt-4 border-t border-border">
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={currentPage <= 1}
                    onClick={() => handlePageChange(currentPage - 1)}
                  >
                    Previous
                  </Button>
                  <span className="text-body font-medium text-fg">
                    Page {currentPage} of {totalPages}
                  </span>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={currentPage >= totalPages}
                    onClick={() => handlePageChange(currentPage + 1)}
                  >
                    Next
                  </Button>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}

export default function IncidentsPage() {
  const view = getViewMode();

  if (view === 'remote') {
    return (
      <div className="py-8">
        <h1 className="text-section font-semibold text-fg mb-2">Incidents</h1>
        <p className="text-body text-muted">This page is only available in local view.</p>
      </div>
    );
  }

  return (
    <Suspense fallback={<IncidentsPageSkeleton />}>
      <IncidentsContent />
    </Suspense>
  );
}
