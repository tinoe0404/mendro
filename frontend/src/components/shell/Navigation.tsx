import React from 'react';
import Link from 'next/link';
import { routesFor, type ViewMode } from '@/lib/routes';

interface NavigationProps {
  view: ViewMode;
  currentPath?: string;
}

export const Navigation: React.FC<NavigationProps> = ({ view, currentPath }) => {
  const routes = routesFor(view);

  return (
    <nav aria-label="Main Navigation" className="flex flex-col space-y-1">
      {routes.map((route) => {
        const isActive = currentPath === route.path;
        return (
          <Link
            key={route.path}
            href={route.path}
            className={`px-3 py-2 rounded text-sm transition-colors ${
              isActive
                ? 'bg-black text-white font-semibold'
                : 'text-black hover:bg-black hover:text-white'
            }`}
          >
            {route.label}
          </Link>
        );
      })}
    </nav>
  );
};

