'use client';

import React from 'react';
import { buildTimeline, type TimelineEvent } from '@/lib/timeline';
import { formatRelative, formatExact } from '@/lib/format';
import type { Incident } from '@/lib/types';

export interface TimelineProps {
  incident: Incident;
  nowSec?: number;
  className?: string;
}

function isLatestInProgress(
  event: TimelineEvent,
  index: number,
  events: TimelineEvent[],
  incident: Incident
): boolean {
  const inProgress = [
    'open',
    'planning',
    'verifying',
    'executing',
  ].includes(incident.status);
  return inProgress && index === events.length - 1;
}

export const Timeline: React.FC<TimelineProps> = ({
  incident,
  nowSec,
  className = '',
}) => {
  const events = buildTimeline(incident);

  return (
    <section className={className} aria-label="Incident timeline">
      <h3 className="text-section font-semibold text-fg tracking-[-0.01em] mb-4">
        Timeline
      </h3>
      <ol className="relative ml-3">
        {events.map((event, idx) => {
          const isLast = idx === events.length - 1;
          const isCurrent = isLatestInProgress(event, idx, events, incident);

          return (
            <li key={`${event.kind}-${idx}`} className="relative pb-6 last:pb-0">
              {/* Vertical line */}
              {!isLast && (
                <div
                  className="absolute left-0 top-3 bottom-0 w-px bg-border -translate-x-1/2"
                  aria-hidden="true"
                />
              )}

              {/* Circle */}
              <div className="flex items-start gap-3">
                <div
                  className={`relative z-10 w-3 h-3 rounded-full border shrink-0 mt-1.5 ${
                    isCurrent
                      ? 'bg-blue-300 border-blue-300 motion-safe:animate-pulse'
                      : 'bg-fg border-fg'
                  }`}
                  aria-hidden="true"
                />

                <div className="flex-1 min-w-0">
                  <div className="flex items-baseline gap-2 flex-wrap">
                    <span className="text-body font-medium text-fg">
                      {event.label}
                    </span>
                    <span
                      className="text-caption text-muted"
                      title={formatExact(event.at)}
                    >
                      {formatRelative(event.at, nowSec)}
                    </span>
                  </div>
                  {event.detail && (
                    <p className="text-caption text-muted mt-0.5 break-words">
                      {event.detail}
                    </p>
                  )}
                </div>
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
};
