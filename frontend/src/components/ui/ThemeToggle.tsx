'use client';

import React, { useEffect, useState } from 'react';
import { Sun, Moon, Laptop } from 'lucide-react';
import {
  Theme,
  getStoredTheme,
  setTheme,
} from '@/lib/theme';

export interface ThemeToggleProps {
  className?: string;
}

export const ThemeToggle: React.FC<ThemeToggleProps> = ({ className = '' }) => {
  const [currentTheme, setCurrentThemeState] = useState<Theme>('system');
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
    setCurrentThemeState(getStoredTheme());
  }, []);

  const cycleTheme = () => {
    const nextTheme: Record<Theme, Theme> = {
      system: 'light',
      light: 'dark',
      dark: 'system',
    };
    const next = nextTheme[currentTheme] || 'light';
    setCurrentThemeState(next);
    setTheme(next);
  };

  const getLabel = () => {
    switch (currentTheme) {
      case 'light':
        return 'Theme: Light (click for dark)';
      case 'dark':
        return 'Theme: Dark (click for system)';
      default:
        return 'Theme: System (click for light)';
    }
  };

  return (
    <button
      type="button"
      aria-label={getLabel()}
      title={getLabel()}
      onClick={cycleTheme}
      className={`inline-flex items-center justify-center w-9 h-9 rounded-btn border border-border bg-surface text-fg hover:bg-hover transition-colors duration-150 ease-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 focus-visible:ring-offset-2 focus-visible:ring-offset-bg ${className}`}
    >
      {!mounted ? (
        <Laptop className="w-4 h-4" strokeWidth={1.5} size={16} />
      ) : currentTheme === 'light' ? (
        <Sun className="w-4 h-4" strokeWidth={1.5} size={16} />
      ) : currentTheme === 'dark' ? (
        <Moon className="w-4 h-4" strokeWidth={1.5} size={16} />
      ) : (
        <Laptop className="w-4 h-4" strokeWidth={1.5} size={16} />
      )}
      <span className="sr-only">Toggle theme</span>
    </button>
  );
};

