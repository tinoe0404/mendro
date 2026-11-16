import React from 'react';
import { Card } from '@/components/ui/Card';
import { Disclosure } from '@/components/ui/Disclosure';
import { OPERATION_NAMES, FAULT_TYPE_NAMES } from '@/lib/names';
import type { FixPlan, FaultType } from '@/lib/types';

export interface PlanCardProps {
  plan: FixPlan;
  attempt: number;
  faultType: FaultType;
  policyVersion?: string;
  hasEarlierPlan?: boolean;
  className?: string;
}

function planDescription(plan: FixPlan, faultType: FaultType): string {
  const opName = OPERATION_NAMES[plan.operation] ?? plan.operation;
  const faultDesc =
    FAULT_TYPE_NAMES[faultType]?.description ??
    FAULT_TYPE_NAMES[faultType]?.name ??
    faultType;
  return `${opName} to address the issue: ${faultDesc.charAt(0).toLowerCase()}${faultDesc.slice(1)}`;
}

function plainTarget(plan: FixPlan): string {
  const t = plan.target;
  if (t.includes('/tmp')) return 'The temporary files folder';
  if (t.includes('/logs')) return 'The log files folder';
  if (t.includes('/config')) return 'The application configuration';
  if (t.endsWith('.service')) {
    const svcName = t.replace('.service', '');
    return `The ${svcName} service`;
  }
  return t;
}

export const PlanCard: React.FC<PlanCardProps> = ({
  plan,
  attempt,
  faultType,
  policyVersion,
  hasEarlierPlan = false,
  className = '',
}) => {
  const heading = OPERATION_NAMES[plan.operation] ?? plan.operation;
  const description = planDescription(plan, faultType);
  const target = plainTarget(plan);
  const sourceLabel = plan.source === 'llm' ? 'Local model' : plan.source === 'rule' ? 'Rule' : plan.source;

  return (
    <Card className={className}>
      <h3 className="text-section font-semibold text-fg tracking-[-0.01em] mb-2">
        {heading}
      </h3>

      <p className="text-body text-fg mb-2">{description}</p>

      <p className="text-caption text-muted mb-4">
        Target: {target}
      </p>

      {hasEarlierPlan && (
        <p className="text-caption text-muted mb-4">
          An earlier plan was stopped. The checks for each attempt appear in the next task.
        </p>
      )}

      <Disclosure title="Technical details">
        <dl className="space-y-2 text-caption font-mono text-fg">
          <div className="flex gap-2">
            <dt className="text-muted shrink-0">Operation</dt>
            <dd>{plan.operation}</dd>
          </div>
          <div className="flex gap-2">
            <dt className="text-muted shrink-0">Target</dt>
            <dd className="break-all">{plan.target}</dd>
          </div>
          {Object.entries(plan.parameters).length > 0 && (
            <div className="flex gap-2">
              <dt className="text-muted shrink-0">Parameters</dt>
              <dd className="break-all">
                {Object.entries(plan.parameters)
                  .map(([k, v]) => `${k}: ${v}`)
                  .join(', ')}
              </dd>
            </div>
          )}
          <div className="flex gap-2">
            <dt className="text-muted shrink-0">Fault type</dt>
            <dd>{plan.fault_type}</dd>
          </div>
          <div className="flex gap-2">
            <dt className="text-muted shrink-0">Source</dt>
            <dd>{sourceLabel}</dd>
          </div>
          <div className="flex gap-2">
            <dt className="text-muted shrink-0">Attempt</dt>
            <dd>{attempt}</dd>
          </div>
          {policyVersion && (
            <div className="flex gap-2">
              <dt className="text-muted shrink-0">Policy version</dt>
              <dd>{policyVersion}</dd>
            </div>
          )}
        </dl>
      </Disclosure>
    </Card>
  );
};
