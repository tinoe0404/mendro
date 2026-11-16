import React from 'react';
import { Card } from '@/components/ui/Card';

export const VerifierSlot: React.FC<{ className?: string }> = ({
  className = '',
}) => {
  return (
    <Card className={className}>
      <h3 className="text-section font-semibold text-fg tracking-[-0.01em] mb-2">
        Safety checks
      </h3>
      <p className="text-body text-muted">
        The six safety checks and the verdict for each attempt arrive in the next task.
      </p>
    </Card>
  );
};
