'use client';

import React from 'react';
import { AlertTriangle } from 'lucide-react';

export interface GaugeProps {
  label: string;
  value: number;
  limit: number;
  ariaLabel?: string;
}

/**
 * Gauge component: label, 40px value, thin bar with fill, tick at limit.
 * Above limit: striped fill pattern and "Above the normal limit" text.
 * Uses CSS and inline SVG only — no npm charting.
 */
export const Gauge: React.FC<GaugeProps> = ({
  label,
  value,
  limit,
  ariaLabel,
}) => {
  const pct = Math.max(0, Math.min(100, value));
  const limitPct = Math.max(0, Math.min(100, limit));
  const isAbove = value >= limit;

  return (
    <div
      role="meter"
      aria-valuenow={Math.round(value)}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={ariaLabel ?? label}
      className="flex flex-col gap-2"
    >
      <span className="text-body text-muted">{label}</span>
      <span
        className="text-status font-semibold text-fg transition-opacity duration-200 ease-out"
        style={{ fontSize: '40px', lineHeight: '48px' }}
      >
        {Math.round(value)}%
      </span>

      {/* Bar */}
      <div className="relative h-2 rounded-full bg-border overflow-visible">
        {/* Fill */}
        <div
          className="absolute top-0 left-0 h-full rounded-full transition-opacity duration-200 ease-out"
          style={{ width: `${pct}%` }}
        >
          {isAbove ? (
            <svg
              className="w-full h-full rounded-full"
              aria-hidden="true"
              preserveAspectRatio="none"
              data-testid="gauge-pattern"
            >
              <defs>
                <pattern
                  id={`gauge-stripe-${label.replace(/\s+/g, '-')}`}
                  width="6"
                  height="8"
                  patternUnits="userSpaceOnUse"
                  patternTransform="rotate(45)"
                >
                  <rect
                    width="3"
                    height="8"
                    fill="var(--fg)"
                  />
                  <rect
                    x="3"
                    width="3"
                    height="8"
                    fill="var(--border)"
                  />
                </pattern>
              </defs>
              <rect
                width="100%"
                height="100%"
                fill={`url(#gauge-stripe-${label.replace(/\s+/g, '-')})`}
                rx="4"
              />
            </svg>
          ) : (
            <div className="w-full h-full rounded-full bg-fg" />
          )}
        </div>

        {/* Limit tick */}
        <div
          data-testid="limit-tick"
          className="absolute top-[-3px] w-px h-[14px] bg-fg opacity-60"
          style={{ left: `${limitPct}%` }}
          aria-hidden="true"
        />
      </div>

      {/* Above limit indicator */}
      {isAbove && (
        <div className="flex items-center gap-1.5 mt-1">
          <AlertTriangle
            className="w-4 h-4 text-fg"
            strokeWidth={1.5}
            aria-hidden="true"
          />
          <span className="text-caption text-fg">
            Above the normal limit
          </span>
        </div>
      )}
    </div>
  );
};
