'use client';

import React, { useState } from 'react';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  ReferenceArea,
  ResponsiveContainer,
} from 'recharts';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
} from '@/components/ui/Table';
import { formatExact, formatScore } from '@/lib/format';
import type { ScoredSample, Incident } from '@/lib/types';

export interface ScoreChartProps {
  series: ScoredSample[];
  thresholds: { lower: number; upper: number };
  incidents?: Incident[];
  className?: string;
}

export function getScoreStateWord(
  score: number,
  thresholds: { lower: number; upper: number }
): 'Normal' | 'Unusual' | 'Acting' {
  if (score >= thresholds.upper) {
    return 'Acting';
  }
  if (score >= thresholds.lower) {
    return 'Unusual';
  }
  return 'Normal';
}

function formatHourMinute(timestamp: number): string {
  const date = new Date(timestamp * 1000);
  const hours = String(date.getHours()).padStart(2, '0');
  const minutes = String(date.getMinutes()).padStart(2, '0');
  return `${hours}:${minutes}`;
}

let rememberedViewAsTable = false;

interface TooltipPayloadItem {
  payload: ScoredSample;
}

interface CustomTooltipProps {
  active?: boolean;
  payload?: TooltipPayloadItem[];
  thresholds: { lower: number; upper: number };
}

const CustomTooltip: React.FC<CustomTooltipProps> = ({
  active,
  payload,
  thresholds,
}) => {
  if (active && payload && payload.length) {
    const data = payload[0].payload;
    const score = data.anomaly_score;
    const stateWord = getScoreStateWord(score, thresholds);

    return (
      <div className="bg-surface border border-border rounded-card p-3 shadow-sm text-body">
        <p className="text-caption text-muted">{formatExact(data.timestamp)}</p>
        <p className="font-semibold text-fg mt-1">
          Score: {formatScore(score)}{' '}
          <span className="font-normal text-muted">({stateWord})</span>
        </p>
      </div>
    );
  }
  return null;
};

export const ScoreChart: React.FC<ScoreChartProps> = ({
  series,
  thresholds,
  incidents = [],
  className = '',
}) => {
  const [viewAsTable, setViewAsTable] = useState(() => {
    if (typeof window !== 'undefined') {
      try {
        const stored = sessionStorage.getItem('mendro_score_table_view');
        if (stored !== null) {
          return stored === 'true';
        }
      } catch {
        // Ignore storage access errors
      }
    }
    return rememberedViewAsTable;
  });

  const handleToggle = () => {
    setViewAsTable((prev) => {
      const next = !prev;
      rememberedViewAsTable = next;
      if (typeof window !== 'undefined') {
        try {
          sessionStorage.setItem('mendro_score_table_view', String(next));
        } catch {
          // Ignore
        }
      }
      return next;
    });
  };

  const latestSample = series[series.length - 1];
  const latestScore = latestSample?.anomaly_score ?? 0;
  const latestState = getScoreStateWord(latestScore, thresholds);
  const chartAriaLabel = `Anomaly score chart. Latest score is ${formatScore(
    latestScore
  )} (${latestState}).`;

  // Compute visible incident ranges for ReferenceAreas
  const incidentAreas: { id: string; start: number; end: number }[] = [];
  if (series.length > 0 && incidents.length > 0) {
    const minTimestamp = series[0].timestamp;
    const maxTimestamp = series[series.length - 1].timestamp;

    for (const inc of incidents) {
      if (inc.status === 'cleared') continue;
      const openTime = inc.opened_at;
      const closeTime = inc.closed_at ?? maxTimestamp;

      if (openTime <= maxTimestamp && closeTime >= minTimestamp) {
        // Find matching series timestamps to anchor the category axis
        const startSample =
          series.find((s) => s.timestamp >= openTime) ?? series[0];
        const endSample =
          series.slice().reverse().find((s) => s.timestamp <= closeTime) ??
          series[series.length - 1];

        incidentAreas.push({
          id: inc.id,
          start: startSample.timestamp,
          end: endSample.timestamp,
        });
      }
    }
  }

  // Last 20 readings for the table
  const tableReadings = series.slice(-20).reverse();

  return (
    <Card className={`p-6 ${className}`}>
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 mb-4">
        <div>
          <h2 className="text-section font-semibold text-fg tracking-[-0.01em]">
            Anomaly score
          </h2>
          <p className="text-body text-muted mt-0.5">
            A higher score means the readings look less normal.
          </p>
        </div>

        <Button
          variant="ghost"
          size="sm"
          onClick={handleToggle}
          aria-label={viewAsTable ? 'View as chart' : 'View as table'}
        >
          {viewAsTable ? 'View as chart' : 'View as table'}
        </Button>
      </div>

      {viewAsTable ? (
        <div className="mt-2">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Time</TableHead>
                <TableHead>Score</TableHead>
                <TableHead>State</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {tableReadings.map((sample) => (
                <TableRow key={sample.timestamp}>
                  <TableCell className="font-mono text-caption text-muted">
                    {formatExact(sample.timestamp)}
                  </TableCell>
                  <TableCell className="font-mono text-body font-medium">
                    {formatScore(sample.anomaly_score)}
                  </TableCell>
                  <TableCell className="text-body">
                    {getScoreStateWord(sample.anomaly_score, thresholds)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      ) : (
        <div
          className="w-full h-[220px] sm:h-[280px]"
          role="img"
          aria-label={chartAriaLabel}
        >
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={series}
              margin={{ top: 16, right: 16, bottom: 8, left: -20 }}
            >
              <CartesianGrid
                stroke="var(--border)"
                strokeDasharray="3 3"
                vertical={false}
              />
              <XAxis
                dataKey="timestamp"
                tickFormatter={formatHourMinute}
                stroke="var(--fg-muted)"
                fontSize={12}
                tickLine={false}
                axisLine={{ stroke: 'var(--border)' }}
              />
              <YAxis
                domain={[0, 1]}
                ticks={[0, 0.25, 0.5, 0.75, 1.0]}
                stroke="var(--fg-muted)"
                fontSize={12}
                tickLine={false}
                axisLine={{ stroke: 'var(--border)' }}
              />
              <Tooltip
                content={<CustomTooltip thresholds={thresholds} />}
                isAnimationActive={false}
              />

              {/* Lower threshold */}
              <ReferenceLine
                y={thresholds.lower}
                stroke="var(--fg)"
                strokeDasharray="4 4"
                label={{
                  value: 'Mendro starts watching',
                  position: 'insideTopLeft',
                  fill: 'var(--fg-muted)',
                  fontSize: 12,
                }}
              />

              {/* Upper threshold */}
              <ReferenceLine
                y={thresholds.upper}
                stroke="var(--fg)"
                strokeDasharray="8 3"
                label={{
                  value: 'Mendro acts',
                  position: 'insideTopLeft',
                  fill: 'var(--fg-muted)',
                  fontSize: 12,
                }}
              />

              {/* Incident periods */}
              {incidentAreas.map((area) => (
                <ReferenceArea
                  key={area.id}
                  x1={area.start}
                  x2={area.end}
                  fill="var(--blue-300)"
                  fillOpacity={0.25}
                />
              ))}

              {/* Score line */}
              <Line
                type="monotone"
                dataKey="anomaly_score"
                stroke="var(--fg)"
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  );
};
