import React from 'react';
import { Card } from '@/components/ui/Card';
import { Disclosure } from '@/components/ui/Disclosure';
import { formatExact } from '@/lib/format';
import type { AuditEntry } from '@/lib/types';

export interface AuditCardProps {
  audit: AuditEntry[];
  className?: string;
}

export const AuditCard: React.FC<AuditCardProps> = ({
  audit,
  className = '',
}) => {
  const sortedAudit = [...(audit || [])].sort((a, b) => a.at - b.at);

  return (
    <Card className={className}>
      <Disclosure title="Audit trail">
        {sortedAudit.length === 0 ? (
          <p className="text-caption font-mono text-muted py-2">
            No audit events recorded.
          </p>
        ) : (
          <div className="overflow-x-auto pt-2">
            <table
              className="w-full text-caption font-mono text-fg"
              aria-label="Audit trail"
            >
              <thead>
                <tr className="text-left text-muted border-b border-border">
                  <th className="pb-2 font-medium w-44">Time</th>
                  <th className="pb-2 font-medium w-32">Event</th>
                  <th className="pb-2 font-medium">Detail</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {sortedAudit.map((entry, idx) => (
                  <tr key={`${entry.at}-${entry.event}-${idx}`}>
                    <td className="py-2 text-muted whitespace-nowrap">
                      {formatExact(entry.at)}
                    </td>
                    <td className="py-2 whitespace-nowrap">{entry.event}</td>
                    <td className="py-2 break-all text-muted">{entry.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Disclosure>
    </Card>
  );
};
