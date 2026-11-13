import React from 'react';

export interface SkeletonProps extends React.HTMLAttributes<HTMLDivElement> {}

export const Skeleton: React.FC<SkeletonProps> = ({
  className = '',
  ...props
}) => {
  return (
    <div
      aria-hidden="true"
      className={`bg-hover rounded animate-pulse ${className}`}
      {...props}
    />
  );
};

