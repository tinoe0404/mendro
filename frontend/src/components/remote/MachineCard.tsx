import React from 'react';
import Link from 'next/link';
import { Card } from '@/components/ui/Card';
import { StatusPill } from '@/components/ui/StatusPill';
import { machineState, type MachineStateResult } from '@/lib/fleet';
import { machineStatePill, silenceText, openProblemsText } from '@/lib/remoteText';
import type { MachineStatus } from '@/lib/types';

export interface MachineCardProps {
  machine: MachineStatus;
  now: number;
}

export const MachineCard: React.FC<MachineCardProps> = ({ machine, now }) => {
  const stateResult: MachineStateResult = machineState(machine, now);
  const pillConfig = machineStatePill(stateResult.state);

  const description =
    stateResult.state === 'unreachable'
      ? silenceText(stateResult.silentFor)
      : openProblemsText(machine.open_incidents);

  return (
    <Card className="flex flex-col justify-between space-y-4 p-6 border-border shadow-none">
      <div className="space-y-3">
        <div className="flex items-start justify-between gap-3">
          <h2 className="text-section font-semibold tracking-[-0.01em] text-fg">
            {machine.name}
          </h2>
          <StatusPill state={pillConfig.state} label={pillConfig.label} />
        </div>
        <p className="text-body text-muted">{description}</p>
      </div>

      <div className="pt-2 flex justify-end">
        <Link
          href={`/machine/?id=${machine.id}`}
          className="inline-flex items-center justify-center font-medium rounded-btn transition-colors duration-150 ease-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 focus-visible:ring-offset-2 focus-visible:ring-offset-bg bg-surface text-fg border border-border hover:bg-hover h-9 px-4 text-caption select-none"
        >
          View machine
        </Link>
      </div>
    </Card>
  );
};
