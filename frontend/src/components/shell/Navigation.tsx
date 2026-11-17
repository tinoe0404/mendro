'use client';

import React from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  LayoutDashboard,
  AlertTriangle,
  FileSearch,
  Bell,
  Settings,
  Play,
  LogIn,
  Globe,
  Monitor,
  BarChart3,
  Users,
  type LucideIcon,
} from 'lucide-react';
import { routesFor, type ViewMode } from '@/lib/routes';
import { useSettings } from '@/hooks/useSettings';
import { useAuth } from '@/auth';

interface NavigationProps {
  view: ViewMode;
  currentPath?: string;
  onNavigate?: () => void;
}

function getRouteIcon(path: string, view: ViewMode): LucideIcon {
  if (view === 'remote' && path === '/') {
    return Globe;
  }
  const iconMap: Record<string, LucideIcon> = {
    '/': LayoutDashboard,
    '/incidents': AlertTriangle,
    '/incident': FileSearch,
    '/alerts': Bell,
    '/settings': Settings,
    '/demo': Play,
    '/login': LogIn,
    '/machine': Monitor,
    '/counts': BarChart3,
    '/admin/': Users,
    '/admin': Users,
    '/admin/customer': Users,
    '/admin/counts/': BarChart3,
    '/admin/counts': BarChart3,
  };
  return iconMap[path] || LayoutDashboard;
}

export const Navigation: React.FC<NavigationProps> = ({
  view,
  currentPath,
  onNavigate,
}) => {
  let pathname = currentPath;
  try {
    // eslint-disable-next-line react-hooks/rules-of-hooks
    const hookPath = usePathname();
    if (pathname === undefined) {
      pathname = hookPath;
    }
  } catch {
    // In tests or outside Next Router context
    if (pathname === undefined) {
      pathname = '/';
    }
  }

  const isLocal = view === 'local';
  const { data: settings } = useSettings(isLocal);
  const { account } = useAuth();

  const rawRoutes = routesFor(view, account?.role);
  const routes = rawRoutes
    .filter((r) => r.nav)
    .filter((r) => {
      if (r.path === '/demo') {
        return settings?.demo_mode === true;
      }
      return true;
    });

  return (
    <nav aria-label="Main Navigation" className="flex flex-col space-y-1">
      {routes.map((route) => {
        const isActive = pathname === route.path;
        const Icon = getRouteIcon(route.path, view);

        return (
          <Link
            key={route.path}
            href={route.path}
            onClick={onNavigate}
            aria-current={isActive ? 'page' : undefined}
            className={`flex items-center gap-3 px-3 py-2 rounded-btn text-body transition-colors duration-150 ease-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 focus-visible:ring-offset-2 focus-visible:ring-offset-bg ${
              isActive
                ? 'bg-blue-100 text-fg font-medium'
                : 'text-muted hover:text-fg hover:bg-hover'
            }`}
          >
            <Icon
              className="w-4 h-4 shrink-0"
              strokeWidth={1.5}
              size={16}
            />
            <span>{route.label}</span>
          </Link>
        );
      })}
    </nav>
  );
};
