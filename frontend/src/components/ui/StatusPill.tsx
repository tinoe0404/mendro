import React from 'react';
import {
  Check,
  X,
  Clock,
  Minus,
  Loader2,
  Undo2,
  type LucideIcon,
} from 'lucide-react';

export type StatusPillState =
  | 'approve'
  | 'block'
  | 'defer'
  | 'not-run'
  | 'in-progress'
  | 'rolled-back';

export interface StatusPillProps extends React.HTMLAttributes<HTMLSpanElement> {
  state: StatusPillState;
  label?: string;
}

const STATE_CONFIG: Record<
  StatusPillState,
  {
    defaultLabel: string;
    icon: LucideIcon;
    className: string;
  }
> = {
  approve: {
    defaultLabel: 'Approved',
    icon: Check,
    // Light-blue filled pill, black text, check icon
    className: 'bg-blue-300 text-black',
  },
  block: {
    defaultLabel: 'Blocked',
    icon: X,
    // Black filled pill, white text, X icon. Strongest element on any page
    className: 'bg-black text-white',
  },
  defer: {
    defaultLabel: 'Deferred',
    icon: Clock,
    // White pill with a 1.5px black border, clock icon
    className: 'bg-white text-black border-[1.5px] border-black',
  },
  'not-run': {
    defaultLabel: 'Not run',
    icon: Minus,
    // Dashed grey outline, muted text, minus icon
    className: 'bg-transparent text-muted border border-dashed border-border',
  },
  'in-progress': {
    defaultLabel: 'In progress',
    icon: Loader2,
    // Light-blue outline with a slow pulse. No pulse under prefers-reduced-motion
    className:
      'bg-transparent text-fg border border-blue-300 motion-safe:animate-pulse',
  },
  'rolled-back': {
    defaultLabel: 'Rolled back',
    icon: Undo2,
    // Black outline, black text, undo icon
    className: 'bg-transparent text-fg border border-fg',
  },
};

export const StatusPill: React.FC<StatusPillProps> = ({
  state,
  label,
  className = '',
  ...props
}) => {
  const config = STATE_CONFIG[state] || STATE_CONFIG['not-run'];
  const Icon = config.icon;
  const displayLabel = label || config.defaultLabel;

  return (
    <span
      role="status"
      className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-caption font-medium select-none ${config.className} ${className}`}
      {...props}
    >
      <Icon
        className={`w-3.5 h-3.5 shrink-0 ${state === 'in-progress' ? 'motion-safe:animate-spin' : ''}`}
        strokeWidth={1.5}
        size={14}
      />
      <span>{displayLabel}</span>
    </span>
  );
};
