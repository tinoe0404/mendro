import React from 'react';

export interface EmptyStateProps {
  title: string;
  description: string;
  action?: React.ReactNode;
  className?: string;
}

export const EmptyState: React.FC<EmptyStateProps> = ({
  title,
  description,
  action,
  className = '',
}) => {
  return (
    <div
      className={`flex flex-col items-center justify-center text-center p-8 border border-dashed border-border rounded-card bg-surface ${className}`}
    >
      <h3 className="text-section font-semibold text-fg tracking-[-0.01em]">
        {title}
      </h3>
      <p className="mt-1 text-body text-muted max-w-md">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
};

