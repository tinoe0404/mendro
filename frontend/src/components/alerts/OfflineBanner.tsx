import React from 'react';
import { WifiOff } from 'lucide-react';
import { Card } from '@/components/ui/Card';

export interface OfflineBannerProps {
  connectivity: 'online' | 'offline';
  queuedCount: number;
  className?: string;
}

export const OfflineBanner: React.FC<OfflineBannerProps> = ({
  connectivity,
  queuedCount,
  className = '',
}) => {
  if (connectivity !== 'offline' && queuedCount === 0) {
    return null;
  }

  const alertSentence =
    queuedCount === 0
      ? 'no alerts are waiting.'
      : queuedCount === 1
      ? '1 alert will be sent when it returns.'
      : `${queuedCount} alerts will be sent when it returns.`;

  return (
    <div
      role="status"
      aria-live="polite"
      className={`rounded-card p-4 sm:p-5 bg-blue-100 text-fg border border-blue-300 flex items-start gap-3.5 ${className}`}
    >
      <WifiOff
        className="w-5 h-5 text-fg shrink-0 mt-0.5"
        strokeWidth={1.5}
        aria-hidden="true"
      />
      <div>
        <p className="text-body font-medium text-fg">
          No internet connection. Mendro keeps working, and {alertSentence}
        </p>
      </div>
    </div>
  );
};
