import React from 'react';
import { StatusPill } from '@/components/ui/StatusPill';
import { outcomeFor } from '@/lib/outcome';
import { outcomeHeadline, outcomeSubtext } from '@/lib/outcomeText';
import { formatExact, formatDuration } from '@/lib/format';
import type { Incident } from '@/lib/types';

export interface OutcomeCardProps {
  incident: Incident;
  className?: string;
}

export const OutcomeCard: React.FC<OutcomeCardProps> = ({
  incident,
  className = '',
}) => {
  const outcome = outcomeFor(incident);
  const headline = outcomeHeadline(incident);
  const subtext = outcomeSubtext(incident);

  // Duration
  const durationText =
    incident.closed_at !== null
      ? formatDuration(incident.closed_at - incident.opened_at)
      : 'Still open';

  // Card treatment per FRONTEND_DESIGN.md section 2
  let cardStyle = 'bg-surface text-fg border border-border';
  let mutedTextStyle = 'text-muted';
  let factSepStyle = 'text-border';

  switch (outcome.kind) {
    case 'fixed':
      cardStyle = 'bg-blue-100 text-fg border border-blue-300';
      mutedTextStyle = 'text-fg/70';
      factSepStyle = 'text-fg/20';
      break;

    case 'held':
      cardStyle = 'bg-surface text-fg border-[1.5px] border-fg';
      break;

    case 'undone':
      cardStyle = 'bg-surface text-fg border border-fg';
      break;

    case 'blocked':
      cardStyle = 'bg-black text-white border border-black';
      mutedTextStyle = 'text-white/70';
      factSepStyle = 'text-white/20';
      break;

    case 'cleared':
      cardStyle = 'bg-surface text-fg border border-dashed border-border';
      break;

    case 'in_progress':
      cardStyle = 'bg-surface text-fg border border-blue-300 motion-safe:animate-pulse';
      break;
  }

  return (
    <div
      role="status"
      aria-live="polite"
      className={`rounded-card p-5 sm:p-6 space-y-4 ${cardStyle} ${className}`}
    >
      {/* Pill and Subnote */}
      <div className="flex items-center gap-2 flex-wrap">
        <StatusPill state={outcome.pill} label={outcome.label} role="presentation" />
        {outcome.note && (
          <span className={`text-caption font-medium ${mutedTextStyle}`}>
            {outcome.note}
          </span>
        )}
      </div>

      {/* Plain Headline */}
      <h2
        className={`text-section font-semibold tracking-[-0.01em] ${
          outcome.kind === 'blocked' ? 'text-white' : 'text-fg'
        }`}
      >
        {headline}
      </h2>

      {/* Explanation text in 16px */}
      {(incident.explanation || subtext) && (
        <p
          className={`text-base leading-relaxed ${
            outcome.kind === 'blocked' ? 'text-white/90' : 'text-fg'
          }`}
        >
          {incident.explanation ?? subtext}
        </p>
      )}

      {/* Three Muted Facts */}
      <div
        className={`flex items-center flex-wrap gap-2 text-caption pt-2 border-t ${
          outcome.kind === 'blocked'
            ? 'border-white/10'
            : outcome.kind === 'fixed'
            ? 'border-blue-300/40'
            : 'border-border'
        } ${mutedTextStyle}`}
      >
        <span>Opened {formatExact(incident.opened_at)}</span>
        <span aria-hidden="true" className={factSepStyle}>
          ·
        </span>
        <span>{durationText}</span>
        <span aria-hidden="true" className={factSepStyle}>
          ·
        </span>
        <span className="font-mono">{incident.id}</span>
      </div>
    </div>
  );
};
