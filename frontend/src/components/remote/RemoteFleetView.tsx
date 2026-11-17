'use client';

import React from 'react';
import { useMachines } from '@/hooks/useMachines';
import { useDataSource, useIsMock } from '@/data/provider';
import { PageHeader } from '@/components/ui/PageHeader';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Skeleton } from '@/components/ui/Skeleton';
import { MachineCard } from '@/components/remote/MachineCard';
import { PrivacyFooter } from '@/components/ui/PrivacyFooter';
import { sortMachines, fleetSummary } from '@/lib/fleet';
import { AlertTriangle } from 'lucide-react';

function FleetSkeleton() {
  return (
    <div className="space-y-8 py-4">
      <h1 className="sr-only">Loading machines</h1>
      <div className="pb-6 border-b border-border">
        <Skeleton className="h-9 w-40 mb-2" />
        <Skeleton className="h-5 w-72" />
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {[1, 2, 3].map((i) => (
          <Card key={i} className="p-6 space-y-4 border-border shadow-none">
            <div className="flex justify-between items-center">
              <Skeleton className="h-6 w-36" />
              <Skeleton className="h-6 w-20 rounded-full" />
            </div>
            <Skeleton className="h-4 w-48" />
            <div className="pt-2 flex justify-end">
              <Skeleton className="h-9 w-28 rounded-btn" />
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}

export const RemoteFleetView: React.FC = () => {
  const source = useDataSource();
  const isMock = useIsMock();
  const { data: machines, error, isLoading, mutate } = useMachines();

  const now = (source as any).clock ? (source as any).clock.now() : Math.floor(Date.now() / 1000);

  if (isLoading && !machines && !error) {
    return <FleetSkeleton />;
  }

  if (error && !machines) {
    return (
      <div className="space-y-8 py-4">
        <PageHeader title="Machines" />
        <Card className="border-border shadow-none">
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
            <div className="flex items-start gap-3">
              <AlertTriangle
                className="w-5 h-5 text-fg shrink-0 mt-0.5"
                strokeWidth={1.5}
                aria-hidden="true"
              />
              <div>
                <p className="text-base font-medium text-fg">
                  Mendro could not load the fleet status.
                </p>
                <p className="text-body text-muted mt-1">
                  Please check your connection and try again.
                </p>
              </div>
            </div>
            <Button variant="secondary" size="sm" onClick={() => mutate()}>
              Retry
            </Button>
          </div>
        </Card>
      </div>
    );
  }

  const machineList = machines || [];
  const summary = fleetSummary(machineList, now);
  const sorted = sortMachines(machineList, now);

  return (
    <div className="space-y-8 py-4">
      <div>
        <PageHeader title="Machines" description={summary.sentence} />
        {isMock && (
          <p className="text-caption text-muted -mt-4 mb-6">
            Showing demonstration fleet.
          </p>
        )}
      </div>

      {sorted.length === 0 ? (
        <Card className="p-8 text-center border-border shadow-none">
          <p className="text-body text-muted">No machines found.</p>
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {sorted.map((m) => (
            <MachineCard key={m.id} machine={m} now={now} />
          ))}
        </div>
      )}

      <PrivacyFooter />
    </div>
  );
};
