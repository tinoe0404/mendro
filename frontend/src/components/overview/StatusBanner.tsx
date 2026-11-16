'use client';

import React from 'react';
import { Check, AlertTriangle } from 'lucide-react';
import type { Overview, Incident, IncidentStatus } from '@/lib/types';
import {
  HEALTHY_HEADLINE,
  HEALTHY_SUBTITLE,
  INCIDENT_HEADLINE,
  INCIDENT_STAGE_TEXT,
  ATTENTION_HEADLINE,
  ATTENTION_CAUSE_TEXT,
  ATTENTION_CTA,
} from '@/lib/bannerText';
import { FAULT_TYPE_NAMES } from '@/lib/names';
import { useIncident } from '@/hooks/useIncident';
import { useIncidents } from '@/hooks/useIncidents';

export interface StatusBannerProps {
  health: Overview['health'];
  openIncidentId?: string | null;
  incident?: Incident | null;
}

function getAnnouncementKey(
  health: Overview['health'],
  status?: IncidentStatus
): string {
  if (health === 'healthy') return 'healthy';
  if (health === 'incident') return `incident:${status ?? 'open'}`;
  return `attention:${status ?? 'unknown'}`;
}

export const StatusBanner: React.FC<StatusBannerProps> = ({
  health,
  openIncidentId,
  incident: propIncident,
}) => {
  const { data: fetchedIncident } = useIncident(
    propIncident === undefined ? (openIncidentId ?? null) : null
  );
  const { data: recentIncidents } = useIncidents();

  const incident =
    propIncident !== undefined
      ? propIncident
      : (fetchedIncident ?? (health === 'attention' ? recentIncidents?.[0] : null));

  if (health === 'healthy') {
    return (
      <div
        role="status"
        aria-live="polite"
        className="bg-blue-100 border border-border rounded-card p-6"
      >
        <div className="flex items-start gap-3">
          <Check
            className="w-5 h-5 text-fg shrink-0 mt-0.5"
            strokeWidth={1.5}
            aria-hidden="true"
          />
          <div>
            <p className="text-base font-medium text-fg">{HEALTHY_HEADLINE}</p>
            <p className="text-body text-muted mt-1">{HEALTHY_SUBTITLE}</p>
          </div>
        </div>
      </div>
    );
  }

  if (health === 'incident') {
    const faultName = incident
      ? FAULT_TYPE_NAMES[incident.fault_type]?.name
      : undefined;
    const stageSentence = incident
      ? INCIDENT_STAGE_TEXT[incident.status]
      : undefined;

    return (
      <div
        role="status"
        aria-live="polite"
        className="border-2 border-blue-300 rounded-card p-6 bg-surface banner-pulse"
      >
        <div className="flex items-start gap-3">
          <span
            className="w-5 h-5 shrink-0 mt-0.5 rounded-full border-2 border-blue-300 banner-dot"
            aria-hidden="true"
          />
          <div>
            <p className="text-base font-medium text-fg">
              {INCIDENT_HEADLINE}
            </p>
            {faultName && (
              <p className="text-body text-fg mt-1">{faultName}</p>
            )}
            {stageSentence && (
              <p className="text-body text-muted mt-1">{stageSentence}</p>
            )}
          </div>
        </div>
      </div>
    );
  }

  // attention state
  const cause =
    incident?.status === 'rolled_back' ? 'rolled_back' : 'deferred';
  const causeText = ATTENTION_CAUSE_TEXT[cause];

  return (
    <div
      role="status"
      aria-live="polite"
      className="bg-fg text-bg rounded-card p-6"
    >
      <div className="flex items-start gap-3">
        <AlertTriangle
          className="w-5 h-5 shrink-0 mt-0.5"
          strokeWidth={1.5}
          aria-hidden="true"
        />
        <div>
          <p className="text-base font-medium">{ATTENTION_HEADLINE}</p>
          <p className="text-body mt-1 opacity-80">{causeText}</p>
          <p className="text-body mt-1 opacity-80">{ATTENTION_CTA}</p>
        </div>
      </div>
    </div>
  );
};
