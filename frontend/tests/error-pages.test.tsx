import React from 'react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import NotFound from '@/app/not-found';
import GlobalError from '@/app/error';
import { AppShell } from '@/components/shell/AppShell';

describe('Error and Not Found pages', () => {
  const originalEnv = process.env.NEXT_PUBLIC_MENDRO_VIEW;

  afterEach(() => {
    process.env.NEXT_PUBLIC_MENDRO_VIEW = originalEnv;
    vi.restoreAllMocks();
  });

  describe('NotFound page (app/not-found.tsx)', () => {
    it('renders plain, calm wording in local view', () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'local';
      render(<NotFound />);

      // Heading and explanatory sentence
      const heading = screen.getByRole('heading', { level: 1, name: 'We could not find that page.' });
      expect(heading).toBeInTheDocument();
      expect(screen.getByText('It may have moved, or the address may be wrong.')).toBeInTheDocument();

      // Primary link button in local view
      const link = screen.getByRole('link', { name: 'Go to the overview' });
      expect(link).toBeInTheDocument();
      expect(link).toHaveAttribute('href', '/');
    });

    it('renders primary link button "Go to your machines" in remote view', () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'remote';
      render(<NotFound />);

      const link = screen.getByRole('link', { name: 'Go to your machines' });
      expect(link).toBeInTheDocument();
      expect(link).toHaveAttribute('href', '/');
    });

    it('moves keyboard focus to the h1 heading on mount', () => {
      render(<NotFound />);
      const heading = screen.getByRole('heading', { level: 1, name: 'We could not find that page.' });
      expect(document.activeElement).toBe(heading);
    });

    it('integrates seamlessly with the normal AppShell', () => {
      render(
        <AppShell view="local">
          <NotFound />
        </AppShell>
      );

      expect(screen.getByRole('navigation')).toBeInTheDocument();
      expect(screen.getByRole('main')).toBeInTheDocument();
      expect(screen.getByRole('heading', { level: 1, name: 'We could not find that page.' })).toBeInTheDocument();
    });
  });

  describe('GlobalError page (app/error.tsx)', () => {
    it('renders plain, calm wording and handles retry in local view', () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'local';
      const reset = vi.fn();
      render(<GlobalError error={new Error('Database crashed at line 42: SIGSEGV')} reset={reset} />);

      // Heading
      const heading = screen.getByRole('heading', { level: 1, name: 'Something went wrong on this page.' });
      expect(heading).toBeInTheDocument();

      // Primary link button in local view
      const link = screen.getByRole('link', { name: 'Go to the overview' });
      expect(link).toBeInTheDocument();
      expect(link).toHaveAttribute('href', '/');

      // Try again button calling reset
      const tryAgain = screen.getByRole('button', { name: 'Try again' });
      expect(tryAgain).toBeInTheDocument();
      fireEvent.click(tryAgain);
      expect(reset).toHaveBeenCalledTimes(1);
    });

    it('renders primary link button "Go to your machines" in remote view', () => {
      process.env.NEXT_PUBLIC_MENDRO_VIEW = 'remote';
      render(<GlobalError error={new Error('Unexpected failure')} reset={vi.fn()} />);

      const link = screen.getByRole('link', { name: 'Go to your machines' });
      expect(link).toBeInTheDocument();
      expect(link).toHaveAttribute('href', '/');
    });

    it('moves keyboard focus to the h1 heading on mount', () => {
      render(<GlobalError error={new Error('Test error')} reset={vi.fn()} />);
      const heading = screen.getByRole('heading', { level: 1, name: 'Something went wrong on this page.' });
      expect(document.activeElement).toBe(heading);
    });

    it('does not leak error messages, stack traces, or raw error text on screen', () => {
      const sensitiveErrorMessage = 'SECRET_KEY_EXPOSED_FATAL_LEAK_IN_SQL_QUERY';
      const errorWithStack = new Error(sensitiveErrorMessage);
      errorWithStack.stack = `Error: ${sensitiveErrorMessage}\n    at queryInternal (/var/secret/db.ts:99:12)`;

      const { container } = render(<GlobalError error={errorWithStack} reset={vi.fn()} />);

      expect(screen.queryByText(new RegExp(sensitiveErrorMessage, 'i'))).not.toBeInTheDocument();
      expect(container.textContent).not.toContain('SECRET_KEY_EXPOSED');
      expect(container.textContent).not.toContain('queryInternal');
      expect(container.textContent).not.toContain('/var/secret');
    });

    it('integrates seamlessly with the normal AppShell', () => {
      render(
        <AppShell view="local">
          <GlobalError error={new Error('Test error')} reset={vi.fn()} />
        </AppShell>
      );

      expect(screen.getByRole('navigation')).toBeInTheDocument();
      expect(screen.getByRole('main')).toBeInTheDocument();
      expect(screen.getByRole('heading', { level: 1, name: 'Something went wrong on this page.' })).toBeInTheDocument();
    });
  });
});
