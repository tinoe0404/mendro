'use client';

import React, { useState, useEffect } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { Menu, X } from 'lucide-react';
import { Navigation } from './Navigation';
import { ThemeToggle } from '@/components/ui/ThemeToggle';
import { Button } from '@/components/ui/Button';
import { useAuth } from '@/auth';
import { getViewMode } from '@/lib/viewMode';
import { type ViewMode } from '@/lib/routes';
import { roleLabel } from '@/lib/adminText';

export interface AppShellProps {
  children: React.ReactNode;
  view?: ViewMode;
  currentPath?: string;
}

export const AppShell: React.FC<AppShellProps> = ({
  children,
  view,
  currentPath,
}) => {
  const activeView = view || getViewMode();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  let pathname = currentPath;
  try {
    // eslint-disable-next-line react-hooks/rules-of-hooks
    const hookPath = usePathname();
    if (pathname === undefined) {
      pathname = hookPath;
    }
  } catch {
    if (pathname === undefined) {
      pathname = '/';
    }
  }

  const isLoginPage = pathname === '/login' || pathname === '/login/';
  const requireLogin = process.env.NEXT_PUBLIC_REQUIRE_LOGIN === 'true';
  const { signedIn, signOut, account } = useAuth();
  const showSignOut = requireLogin && signedIn;

  useEffect(() => {
    // Focus moves sensibly on route change (to the h1)
    const timer = setTimeout(() => {
      const h1 = document.querySelector('h1');
      if (h1 && document.activeElement !== h1) {
        if (!h1.hasAttribute('tabindex')) {
          h1.setAttribute('tabindex', '-1');
        }
        h1.focus();
      }
    }, 50);
    return () => clearTimeout(timer);
  }, [pathname]);

  if (isLoginPage) {
    return (
      <div className="min-h-screen bg-bg text-fg flex flex-col justify-center items-center">
        {/* Skip to content link */}
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-50 focus:px-4 focus:py-2 focus:bg-fg focus:text-bg focus:rounded-btn focus:outline-none focus:ring-2 focus:ring-blue-300"
        >
          Skip to content
        </a>
        <main
          id="main-content"
          className="w-full flex justify-center items-center"
        >
          {children}
        </main>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-bg text-fg flex flex-col lg:flex-row">
      {/* Skip to content link */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-50 focus:px-4 focus:py-2 focus:bg-fg focus:text-bg focus:rounded-btn focus:outline-none focus:ring-2 focus:ring-blue-300"
      >
        Skip to content
      </a>

      {/* Mobile Top Bar (< 1024px) */}
      <header className="lg:hidden flex items-center justify-between h-14 px-4 border-b border-border bg-surface shrink-0">
        <div className="flex items-center gap-3">
          <button
            type="button"
            aria-label={mobileMenuOpen ? 'Close menu' : 'Open menu'}
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            className="p-2 -ml-2 rounded-btn text-fg hover:bg-hover transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300"
          >
            {mobileMenuOpen ? (
              <X className="w-5 h-5" strokeWidth={1.5} size={20} />
            ) : (
              <Menu className="w-5 h-5" strokeWidth={1.5} size={20} />
            )}
          </button>
          <Link
            href="/"
            className="text-section font-semibold tracking-[-0.01em] text-fg select-none"
          >
            Mendro
          </Link>
          {activeView === 'remote' && (
            <span className="text-caption text-muted border border-border px-2 py-0.5 rounded-full">
              Remote view
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          {activeView === 'remote' && account && (
            <div className="hidden sm:flex flex-col text-right mr-1">
              <span className="text-caption font-medium text-fg truncate max-w-[120px]">{account.name}</span>
              <span className="text-[11px] text-muted">{roleLabel(account.role)}</span>
            </div>
          )}
          {showSignOut && (
            <Button
              variant="ghost"
              size="sm"
              onClick={signOut}
              className="text-muted hover:text-fg text-caption px-2"
            >
              Sign out
            </Button>
          )}
          <ThemeToggle />
        </div>
      </header>

      {/* Mobile Slide-in Panel */}
      {mobileMenuOpen && (
        <div className="lg:hidden fixed inset-0 z-40 flex">
          <div
            className="fixed inset-0 bg-black/40 backdrop-blur-sm"
            onClick={() => setMobileMenuOpen(false)}
            aria-hidden="true"
          />
          <div className="relative w-64 max-w-[80%] bg-surface border-r border-border h-full p-4 flex flex-col z-50">
            <div className="flex items-center justify-between pb-4 border-b border-border mb-4">
              <span className="text-section font-semibold tracking-[-0.01em]">
                Mendro
              </span>
              <button
                type="button"
                aria-label="Close navigation"
                onClick={() => setMobileMenuOpen(false)}
                className="p-1 rounded-btn text-muted hover:text-fg hover:bg-hover"
              >
                <X className="w-5 h-5" strokeWidth={1.5} size={20} />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto">
              <Navigation
                view={activeView}
                currentPath={currentPath}
                onNavigate={() => setMobileMenuOpen(false)}
              />
            </div>
            <div className="pt-4 border-t border-border mt-auto space-y-2">
              {activeView === 'remote' && account && (
                <div className="px-1">
                  <p className="text-body font-medium text-fg truncate">{account.name}</p>
                  <p className="text-caption text-muted">{roleLabel(account.role)}</p>
                </div>
              )}
              {showSignOut && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    signOut();
                    setMobileMenuOpen(false);
                  }}
                  className="w-full justify-start text-muted hover:text-fg"
                >
                  Sign out
                </Button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Desktop Sidebar (>= 1024px, 240px width) */}
      <aside className="hidden lg:flex lg:flex-col lg:w-[240px] border-r border-border bg-surface shrink-0 p-4 min-h-screen">
        <div className="flex items-center justify-between pb-6 mb-2">
          <div className="flex items-center gap-2">
            <span className="text-section font-semibold tracking-[-0.01em] text-fg select-none">
              Mendro
            </span>
            {activeView === 'remote' && (
              <span className="text-caption text-muted border border-border px-1.5 py-0.5 rounded-full text-[11px]">
                Remote view
              </span>
            )}
          </div>
          <ThemeToggle />
        </div>

        <div className="flex-1">
          <Navigation view={activeView} currentPath={currentPath} />
        </div>

        <div className="pt-4 border-t border-border mt-auto space-y-2">
          {activeView === 'remote' && account && (
            <div className="px-1">
              <p className="text-body font-medium text-fg truncate">{account.name}</p>
              <p className="text-caption text-muted">{roleLabel(account.role)}</p>
            </div>
          )}
          {showSignOut && (
            <Button
              variant="ghost"
              size="sm"
              onClick={signOut}
              className="w-full justify-start text-muted hover:text-fg"
            >
              Sign out
            </Button>
          )}
        </div>
      </aside>

      {/* Main Content Area */}
      <main
        id="main-content"
        className="flex-1 w-full max-w-[1040px] mx-auto px-4 sm:px-6 lg:px-8 py-8"
      >
        {children}
      </main>
    </div>
  );
};
