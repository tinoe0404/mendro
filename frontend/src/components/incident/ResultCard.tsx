import React from 'react';
import { Card } from '@/components/ui/Card';
import { formatPercent } from '@/lib/format';
import type { Incident, FaultType } from '@/lib/types';

function highlightMetric(faultType: FaultType): string | null {
  switch (faultType) {
    case 'disk_temp_files':
    case 'disk_logs':
      return 'Disk';
    case 'memory_leak':
      return 'RAM';
    default:
      return null;
  }
}

function faultSentence(faultType: FaultType): string | null {
  switch (faultType) {
    case 'service_down':
      return 'The service is running again.';
    case 'config_error':
      return 'The setting is back to its last good value.';
    default:
      return null;
  }
}

export interface ResultCardProps {
  incident: Incident;
  className?: string;
}

export const ResultCard: React.FC<ResultCardProps> = ({
  incident,
  className = '',
}) => {
  const exec = incident.execution;
  const isInProgress = ['open', 'planning', 'verifying', 'executing'].includes(
    incident.status
  );

  // No execution at all or outcome is not_run
  if (!exec || exec.outcome === 'not_run') {
    return (
      <Card className={className}>
        <h3 className="text-section font-semibold text-fg tracking-[-0.01em] mb-2">
          Result
        </h3>
        <p className="text-body text-muted">No fix was run.</p>
      </Card>
    );
  }

  // In-progress with execution started but not finished
  if (isInProgress && exec.finished_at === 0) {
    return (
      <Card className={className}>
        <h3 className="text-section font-semibold text-fg tracking-[-0.01em] mb-2">
          Result
        </h3>
        <p className="text-body text-muted">The fix is being applied.</p>
      </Card>
    );
  }

  const highlight = highlightMetric(incident.fault_type);
  const sentence = faultSentence(incident.fault_type);
  const before = exec.before;
  const after = exec.after;

  const metrics = [
    { name: 'CPU', before: before.cpu_pct, after: after?.cpu_pct ?? null },
    { name: 'RAM', before: before.ram_pct, after: after?.ram_pct ?? null },
    { name: 'Disk', before: before.disk_pct, after: after?.disk_pct ?? null },
  ];

  return (
    <Card className={className}>
      <h3 className="text-section font-semibold text-fg tracking-[-0.01em] mb-2">
        Result
      </h3>

      {sentence && (
        <p className="text-body text-fg mb-3">{sentence}</p>
      )}

      <table
        className="w-full text-body"
        aria-label="Before and after readings"
      >
        <thead>
          <tr className="text-left text-caption text-muted border-b border-border">
            <th className="pb-2 font-medium">Metric</th>
            <th className="pb-2 font-medium">Before</th>
            <th className="pb-2 font-medium">After</th>
          </tr>
        </thead>
        <tbody>
          {metrics.map((m) => {
            const isBold = highlight === m.name;
            return (
              <tr
                key={m.name}
                className={`border-b border-border last:border-0 ${
                  isBold ? 'font-semibold' : ''
                }`}
              >
                <td className="py-2">{m.name}</td>
                <td className="py-2">{formatPercent(m.before)}</td>
                <td className="py-2">
                  {m.after !== null ? formatPercent(m.after) : '—'}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </Card>
  );
};
