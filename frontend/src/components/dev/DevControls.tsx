import React from 'react';
import { Button } from '@/components/ui/Button';
import type { DataSource } from '@/data/source';

export interface DevControlsProps {
  source: DataSource;
  isOffline: boolean;
  onToggleOffline?: () => void;
  className?: string;
}

export const DevControls: React.FC<DevControlsProps> = ({
  source,
  isOffline,
  onToggleOffline,
  className = '',
}) => {
  if (process.env.NODE_ENV === 'production') {
    return null;
  }

  const setOfflineFn = (source as any)?.setOffline;
  if (typeof setOfflineFn !== 'function') {
    return null;
  }

  const handleToggle = async () => {
    await setOfflineFn.call(source, !isOffline);
    onToggleOffline?.();
  };

  return (
    <div
      data-testid="dev-controls"
      className={`border-t border-border pt-4 mt-8 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-caption text-muted ${className}`}
    >
      <div className="flex items-center gap-2">
        <span className="font-mono text-caption uppercase tracking-wider text-muted font-medium">
          Dev control:
        </span>
        <span>
          Current state: <strong className="text-fg font-medium">{isOffline ? 'Offline' : 'Online'}</strong>
        </span>
      </div>
      <Button variant="secondary" size="sm" onClick={handleToggle}>
        {isOffline ? 'Go online' : 'Go offline'}
      </Button>
    </div>
  );
};
