import React from 'react';
import { Check, Clock, Undo2 } from 'lucide-react';
import { stepState, StepInfo } from '@/lib/stepper';
import type { Incident } from '@/lib/types';

export interface IncidentStepperProps {
  incident: Incident | null | undefined;
  className?: string;
}

export const IncidentStepper: React.FC<IncidentStepperProps> = ({
  incident,
  className = '',
}) => {
  const steps = stepState(incident);

  if (!steps) {
    return null;
  }

  return (
    <div
      className={`border border-border rounded-card bg-surface p-4 sm:p-5 ${className}`}
      aria-label="Fix progress"
    >
      <ol className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 sm:gap-2">
        {steps.map((step, index) => {
          const isCurrent = step.status === 'current';
          const isDone = step.status === 'done';
          const isHeld = step.status === 'held';
          const isUndone = step.status === 'undone';

          // Circle treatment per FRONTEND_DESIGN.md
          let circleClasses = 'border border-border text-muted bg-surface';
          let icon = <span className="text-caption font-medium">{index + 1}</span>;

          if (isDone) {
            circleClasses = 'border border-fg bg-fg text-bg';
            icon = <Check className="w-3.5 h-3.5" strokeWidth={2} aria-hidden="true" />;
          } else if (isCurrent) {
            circleClasses =
              'border border-blue-300 bg-blue-300 text-fg motion-safe:animate-pulse';
            icon = <span className="w-2 h-2 rounded-full bg-fg" aria-hidden="true" />;
          } else if (isHeld) {
            circleClasses = 'border-[1.5px] border-fg text-fg bg-surface';
            icon = <Clock className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" />;
          } else if (isUndone) {
            circleClasses = 'border-[1.5px] border-fg text-fg bg-surface';
            icon = <Undo2 className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" />;
          }

          return (
            <React.Fragment key={step.id}>
              <li
                className="flex items-center gap-3 sm:flex-col sm:items-center sm:text-center flex-1 relative"
                aria-current={isCurrent ? 'step' : undefined}
              >
                <div
                  className={`w-7 h-7 rounded-full flex items-center justify-center shrink-0 ${circleClasses}`}
                  aria-hidden="true"
                >
                  {icon}
                </div>

                <div className="flex flex-col sm:items-center">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <span
                      className={`text-body font-medium ${
                        isCurrent || isDone ? 'text-fg' : 'text-muted'
                      }`}
                    >
                      {step.label}
                    </span>
                    {isHeld && (
                      <span className="text-caption font-medium px-1.5 py-0.5 rounded-full border border-fg text-fg">
                        Held
                      </span>
                    )}
                    {isUndone && (
                      <span className="text-caption font-medium px-1.5 py-0.5 rounded-full border border-fg text-fg">
                        Undone
                      </span>
                    )}
                  </div>

                  {step.sublabel && (
                    <span className="text-caption text-muted mt-0.5">
                      {step.sublabel}
                    </span>
                  )}
                  {step.caption && (
                    <span className="text-caption text-muted mt-0.5">
                      {step.caption}
                    </span>
                  )}
                </div>
              </li>

              {index < steps.length - 1 && (
                <div
                  className="hidden sm:block flex-1 h-[1px] bg-border mx-1 self-center"
                  aria-hidden="true"
                />
              )}
            </React.Fragment>
          );
        })}
      </ol>
    </div>
  );
};
