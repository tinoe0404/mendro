'use client';

import React, { useState, useEffect, useRef } from 'react';
import Link from 'next/link';
import { PageHeader } from '@/components/ui/PageHeader';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Switch } from '@/components/ui/Switch';
import { Disclosure } from '@/components/ui/Disclosure';
import { Skeleton } from '@/components/ui/Skeleton';
import { useSettings } from '@/hooks/useSettings';
import { useOverview } from '@/hooks/useOverview';
import { useIncident } from '@/hooks/useIncident';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { useDataSource, useIsMock } from '@/data/provider';
import { getViewMode } from '@/lib/viewMode';
import {
  SCENARIO_ITEMS,
  PRESENTER_STEPS,
  type ScenarioItem,
} from '@/lib/scenarios';
import type { ScenarioId, IncidentStatus } from '@/lib/types';
import { INCIDENT_STAGE_TEXT } from '@/lib/bannerText';

function getStageSentence(status?: IncidentStatus): string {
  if (status && INCIDENT_STAGE_TEXT[status]) {
    return INCIDENT_STAGE_TEXT[status]!;
  }
  switch (status) {
    case 'open':
      return 'Problem detected';
    case 'resolved':
      return 'Problem fixed';
    case 'rolled_back':
      return 'Fix undone';
    case 'deferred':
      return 'Fix held';
    case 'cleared':
      return 'Cleared';
    default:
      return 'Working on the problem';
  }
}

export default function DemoPage() {
  useDocumentTitle('Demonstration · Mendro');
  const view = getViewMode();
  const source = useDataSource();
  const isMock = useIsMock();

  const { data: settings, isLoading: settingsLoading } = useSettings(
    view === 'local'
  );
  const { data: overview, mutate: mutateOverview } = useOverview();

  // Active scenario tracking for NowPlaying bar
  const [activeScenarioId, setActiveScenarioId] = useState<ScenarioId | null>(null);
  const [closedAtTime, setClosedAtTime] = useState<number | null>(null);
  const [nowTimestamp, setNowTimestamp] = useState<number>(() => Date.now());

  const openIncidentId = overview?.open_incident_id ?? null;
  const { data: currentIncident } = useIncident(openIncidentId);

  // Offline switch state
  const isOffline = overview?.connectivity === 'offline';
  const [offlineInFlight, setOfflineInFlight] = useState(false);

  // Reset demo confirmation
  const [isConfirmingReset, setIsConfirmingReset] = useState(false);
  const [resetAnnounced, setResetAnnounced] = useState(false);
  const resetTimerRef = useRef<NodeJS.Timeout | null>(null);
  const resetBtnRef = useRef<HTMLButtonElement>(null);
  const confirmBtnRef = useRef<HTMLButtonElement>(null);

  // Presenter checklist state
  const [checkedSteps, setCheckedSteps] = useState<Record<number, boolean>>({});

  // Monitor open_incident_id transitions to keep NowPlaying visible for 20s after close
  const prevIncidentIdRef = useRef<string | null>(null);
  useEffect(() => {
    if (prevIncidentIdRef.current && !openIncidentId) {
      // Just closed
      setClosedAtTime(Date.now());
    } else if (openIncidentId) {
      setClosedAtTime(null);
    }
    prevIncidentIdRef.current = openIncidentId;
  }, [openIncidentId]);

  // Tick for 20-second post-close window
  useEffect(() => {
    if (!closedAtTime) return;

    const timer = setInterval(() => {
      const now = Date.now();
      setNowTimestamp(now);
      if (now - closedAtTime > 20000) {
        setClosedAtTime(null);
        setActiveScenarioId(null);
      }
    }, 1000);

    return () => clearInterval(timer);
  }, [closedAtTime]);

  // Keyboard Escape listener for reset confirmation
  useEffect(() => {
    if (!isConfirmingReset) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setIsConfirmingReset(false);
        resetBtnRef.current?.focus();
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isConfirmingReset]);

  // Focus management for reset flow
  useEffect(() => {
    if (isConfirmingReset) {
      confirmBtnRef.current?.focus();
    }
  }, [isConfirmingReset]);

  if (view === 'remote') {
    return (
      <div className="py-8">
        <title>Demonstration · Mendro</title>
        <h1 className="text-2xl font-bold mb-2">Demo</h1>
        <p className="text-sm">Demo control is only available in local view.</p>
      </div>
    );
  }

  // 1. Loading Skeleton
  if (settingsLoading && !settings) {
    return (
      <div className="space-y-8 max-w-[1040px] mx-auto py-8">
        <h1 className="sr-only">Loading demo</h1>
        <title>Demonstration · Mendro</title>
        <div className="pb-6 border-b border-border">
          <Skeleton className="h-9 w-32 mb-2" />
          <Skeleton className="h-5 w-96" />
        </div>
        <Card className="p-6">
          <Skeleton className="h-24 w-full" />
        </Card>
      </div>
    );
  }

  // 2. DemoGuard: when demo_mode is false
  if (!settings?.demo_mode) {
    return (
      <div className="space-y-8 max-w-[1040px] mx-auto py-8">
        <title>Demonstration · Mendro</title>
        <PageHeader
          title="Demo"
          description="Interactive fault injection and verifier demo."
        />
        <Card className="p-8 text-center space-y-4 border-border">
          <div className="max-w-md mx-auto space-y-2">
            <h2 className="text-section font-semibold text-fg">
              Demonstration mode is off
            </h2>
            <p className="text-body text-muted">
              Turn it on in Settings to run pretend incidents.
            </p>
          </div>
          <div className="pt-2">
            <Link href="/settings">
              <Button variant="primary">Settings</Button>
            </Link>
          </div>
        </Card>
      </div>
    );
  }

  // Header description based on isMock
  const headerDescription = isMock
    ? 'For presentations. Starts pretend incidents so you can show how Mendro responds. Nothing here changes this computer.'
    : 'For presentations. Starts test faults on the demonstration computer.';

  // Handlers
  const handleStartScenario = async (id: ScenarioId) => {
    setActiveScenarioId(id);
    setClosedAtTime(null);
    await source.injectScenario(id);
    await mutateOverview();
  };

  const handleToggleOffline = async (newOffline: boolean) => {
    setOfflineInFlight(true);
    try {
      await source.setOffline(newOffline);
      await mutateOverview();
    } finally {
      setTimeout(() => setOfflineInFlight(false), 1000);
    }
  };

  const handleConfirmReset = async () => {
    setIsConfirmingReset(false);
    await source.resetDemo();
    await mutateOverview();
    setActiveScenarioId(null);
    setClosedAtTime(null);

    setResetAnnounced(true);
    if (resetTimerRef.current) clearTimeout(resetTimerRef.current);
    resetTimerRef.current = setTimeout(() => {
      setResetAnnounced(false);
    }, 4000);

    resetBtnRef.current?.focus();
  };

  // Determine NowPlaying visibility and content
  const isNowPlayingVisible =
    Boolean(openIncidentId) ||
    (closedAtTime !== null && nowTimestamp - closedAtTime <= 20000);

  const activeScenario = SCENARIO_ITEMS.find((s) => s.id === activeScenarioId);
  const nowPlayingTitle = activeScenario?.title ?? 'Incident in progress';
  const stageSentence = getStageSentence(currentIncident?.status);

  return (
    <div className="space-y-8 max-w-[1040px] mx-auto py-8">
      <title>Demonstration · Mendro</title>
      {/* Header */}
      <PageHeader title="Demo" description={headerDescription} />

      {/* Offline and Reset Controls */}
      <Card className="p-6 space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-6">
          <Switch
            checked={isOffline}
            onCheckedChange={handleToggleOffline}
            disabled={offlineInFlight}
            label="Pretend the internet is off"
            description="Alerts wait until you switch it back on."
          />

          <div className="flex items-center gap-3 shrink-0">
            {!isConfirmingReset ? (
              <Button
                ref={resetBtnRef}
                variant="secondary"
                onClick={() => setIsConfirmingReset(true)}
              >
                Reset demo
              </Button>
            ) : (
              <div className="flex flex-wrap items-center gap-3 p-2 bg-hover rounded-btn border border-border">
                <span className="text-body text-fg">
                  Reset the demo? This removes the incidents you started.
                </span>
                <div className="flex items-center gap-2">
                  <Button
                    ref={confirmBtnRef}
                    variant="primary"
                    size="sm"
                    onClick={handleConfirmReset}
                  >
                    Reset
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      setIsConfirmingReset(false);
                      resetBtnRef.current?.focus();
                    }}
                  >
                    Cancel
                  </Button>
                </div>
              </div>
            )}
          </div>
        </div>

        <div aria-live="polite" className="min-h-[20px]">
          {resetAnnounced && (
            <p className="text-caption text-fg font-medium">Demo reset</p>
          )}
        </div>
      </Card>

      {/* NowPlaying Bar */}
      {isNowPlayingVisible && (
        <div
          role="status"
          aria-live="polite"
          className="bg-blue-100 border border-blue-300 rounded-card p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
        >
          <div className="space-y-1">
            <span className="text-body font-semibold text-fg">
              {nowPlayingTitle}
            </span>
            <p className="text-caption text-muted">{stageSentence}</p>
          </div>

          <Link
            href={
              openIncidentId
                ? `/incident/?id=${openIncidentId}`
                : '/incidents'
            }
          >
            <Button variant="secondary" size="sm" className="bg-surface">
              Watch it live
            </Button>
          </Link>
        </div>
      )}

      {/* Scenario Cards Grid */}
      <div className="space-y-4">
        <div>
          <h2 className="text-section font-semibold text-fg tracking-[-0.01em]">
            Pretend incidents
          </h2>
          <p className="text-body text-muted mt-1">
            Starting another scenario while one is running finishes the earlier
            one immediately.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {SCENARIO_ITEMS.map((item) => (
            <Card
              key={item.id}
              className="p-5 flex flex-col justify-between space-y-4 bg-surface border-border"
            >
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <h3 className="text-body font-semibold text-fg">
                    {item.title}
                  </h3>
                  {item.isCentrepiece && (
                    <span className="border border-border text-fg text-caption px-2 py-0.5 rounded-full inline-flex items-center font-normal shrink-0">
                      Centrepiece
                    </span>
                  )}
                </div>
                <p className="text-caption text-muted">{item.sentence}</p>
              </div>

              <div className="flex items-center justify-between pt-2 border-t border-border">
                <div className="flex flex-col text-caption text-muted">
                  <span>Outcome: {item.expectedOutcome}</span>
                  <span className="text-[12px] opacity-80">{item.duration}</span>
                </div>
                <Button
                  variant="primary"
                  size="sm"
                  aria-label={`Start: ${item.title}`}
                  onClick={() => handleStartScenario(item.id)}
                >
                  Start
                </Button>
              </div>
            </Card>
          ))}
        </div>
      </div>

      {/* Presenter Run Section */}
      <Card className="p-6">
        <Disclosure title="Suggested 8-minute run">
          <div className="space-y-4 pt-3">
            <div className="divide-y divide-border">
              {PRESENTER_STEPS.map((step) => {
                const isChecked = Boolean(checkedSteps[step.id]);

                return (
                  <div
                    key={step.id}
                    className="py-3 first:pt-0 last:pb-0 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-caption"
                  >
                    <label className="flex items-start gap-3 cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={isChecked}
                        onChange={(e) =>
                          setCheckedSteps((prev) => ({
                            ...prev,
                            [step.id]: e.target.checked,
                          }))
                        }
                        className="mt-0.5 w-4 h-4 rounded border-border text-fg focus:ring-blue-300 focus:ring-2"
                      />
                      <div className="space-y-0.5">
                        <span
                          className={`font-medium ${
                            isChecked ? 'line-through text-muted' : 'text-fg'
                          }`}
                        >
                          {step.label}
                        </span>
                        {step.description && (
                          <p className="text-muted text-[12px]">
                            {step.description}
                          </p>
                        )}
                      </div>
                    </label>

                    <div className="shrink-0 pl-7 sm:pl-0">
                      {step.actionType === 'link' && step.linkHref && (
                        <Link href={step.linkHref}>
                          <Button variant="ghost" size="sm">
                            Open
                          </Button>
                        </Link>
                      )}
                      {step.actionType === 'offline' && (
                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={offlineInFlight}
                          onClick={() => handleToggleOffline(true)}
                        >
                          Turn off
                        </Button>
                      )}
                      {step.actionType === 'online' && (
                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={offlineInFlight}
                          onClick={() => handleToggleOffline(false)}
                        >
                          Turn on
                        </Button>
                      )}
                      {step.actionType === 'scenario' && step.scenarioId && (
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => handleStartScenario(step.scenarioId!)}
                        >
                          Start
                        </Button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="pt-2 border-t border-border flex justify-end">
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setCheckedSteps({})}
              >
                Reset checklist
              </Button>
            </div>
          </div>
        </Disclosure>
      </Card>
    </div>
  );
}
