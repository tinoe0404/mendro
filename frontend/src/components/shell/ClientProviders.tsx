'use client';

import React, { useMemo } from 'react';
import { DataProvider, createDataSource } from '@/data/provider';
import type { DataSource } from '@/data/source';
import { useDemoTones } from '@/hooks/useDemoTones';

function DemoTonesListener() {
  useDemoTones();
  return null;
}

export interface ClientProvidersProps {
  children: React.ReactNode;
  source?: DataSource;
}

export const ClientProviders: React.FC<ClientProvidersProps> = ({
  children,
  source,
}) => {
  const activeSource = useMemo(() => source ?? createDataSource(), [source]);
  return (
    <DataProvider source={activeSource}>
      <DemoTonesListener />
      {children}
    </DataProvider>
  );
};
