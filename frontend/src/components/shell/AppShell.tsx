'use client';

import React from 'react';
import { Navigation } from './Navigation';
import { getViewMode } from '@/lib/viewMode';
import { ViewMode } from '@/lib/routes';

interface AppShellProps {
  children: React.ReactNode;
  view?: ViewMode;
}

export const AppShell: React.FC<AppShellProps> = ({ children, view }) => {
  const activeView = view || getViewMode();

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-white text-black">
      {/* Sidebar Navigation */}
      <aside className="w-full md:w-60 border-b md:border-b-0 md:border-r border-black p-4 shrink-0">
        <div className="mb-6">
          <span className="text-xl font-bold tracking-tight">Mendro</span>
          <span className="block text-xs uppercase tracking-wider text-black opacity-60">
            {activeView === 'remote' ? 'Remote Fleet' : 'Local Node'}
          </span>
        </div>
        <Navigation view={activeView} />
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 max-w-[1040px] p-6 md:p-8">
        {children}
      </div>
    </div>
  );
};

