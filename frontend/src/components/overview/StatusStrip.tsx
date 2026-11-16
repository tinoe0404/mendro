'use client';

import React from 'react';
import { Wifi, WifiOff } from 'lucide-react';
import { formatRelative, formatExact } from '@/lib/format';

export interface StatusStripProps {
  connectivity: 'online' | 'offline';
  queuedAlerts: number;
  lastUpdated: number;
  policyVersion: string;
  now?: number;
}

export const StatusStrip: React.FC<StatusStripProps> = ({
  connectivity,
  queuedAlerts,
  lastUpdated,
  policyVersion,
  now,
}) => {
  const isOffline = connectivity === 'offline';
  const relativeTime = formatRelative(lastUpdated, now);
  const exactTime = formatExact(lastUpdated);

  const alertText =
    queuedAlerts === 0
      ? 'No alerts waiting'
      : queuedAlerts === 1
        ? '1 alert waiting to send'
        : `${queuedAlerts} alerts waiting to send`;

  return (
    <div className="border border-border rounded-card p-4 space-y-3">
      {/* Offline message */}
      {isOffline && (
        <div className="flex items-start gap-2">
          <WifiOff
            className="w-4 h-4 text-fg shrink-0 mt-0.5"
            strokeWidth={1.5}
            aria-hidden="true"
          />
          <p className="text-body text-fg">
            Offline. Mendro keeps working, and alerts will be sent when the
            connection returns.
          </p>
        </div>
      )}

      {/* Status line */}
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-caption text-muted">
        {/* Connectivity */}
        <span className="inline-flex items-center gap-1.5">
          {isOffline ? (
            <WifiOff className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
          ) : (
            <Wifi className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
          )}
          {isOffline ? 'Offline' : 'Online'}
        </span>

        {/* Queued alerts */}
        <span>{alertText}</span>

        {/* Last updated */}
        <span title={exactTime}>
          Updated {relativeTime}
        </span>

        {/* Policy version */}
        <span className="font-mono text-caption text-muted">
          Policy v{policyVersion}
        </span>
      </div>
    </div>
  );
};
