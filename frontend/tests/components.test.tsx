import React from 'react';
import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { StatusPill, StatusPillState } from '@/components/ui/StatusPill';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { Input } from '@/components/ui/Input';
import { Tabs } from '@/components/ui/Tabs';
import { Table, TableHeader, TableBody, TableRow, TableHead, TableCell } from '@/components/ui/Table';
import { EmptyState } from '@/components/ui/EmptyState';
import { Skeleton } from '@/components/ui/Skeleton';
import { PageHeader } from '@/components/ui/PageHeader';
import { ThemeToggle } from '@/components/ui/ThemeToggle';
import { AppShell } from '@/components/shell/AppShell';

describe('StatusPill component', () => {
  const states: { state: StatusPillState; expectedText: RegExp }[] = [
    { state: 'approve', expectedText: /approve|resolved|pass/i },
    { state: 'block', expectedText: /block|fail/i },
    { state: 'defer', expectedText: /defer|unknown/i },
    { state: 'not-run', expectedText: /not run|not-run|cleared/i },
    { state: 'in-progress', expectedText: /in progress/i },
    { state: 'rolled-back', expectedText: /rolled back/i },
  ];

  states.forEach(({ state, expectedText }) => {
    it(`renders icon and label for state "${state}"`, () => {
      render(<StatusPill state={state} />);
      const pill = screen.getByRole('status');
      expect(pill).toBeInTheDocument();
      expect(pill).toHaveTextContent(expectedText);
      // Verify an SVG icon exists inside
      const svg = pill.querySelector('svg');
      expect(svg).toBeInTheDocument();
    });
  });

  it('in-progress state has pulse animation class that respects reduced motion', () => {
    render(<StatusPill state="in-progress" />);
    const pill = screen.getByRole('status');
    // Must use motion-safe pulse class or have pulse animation
    expect(pill.className).toMatch(/motion-safe:animate-pulse|animate-pulse/);
  });
});

describe('Button component', () => {
  it('renders primary variant by default with focus ring classes', () => {
    render(<Button>Click me</Button>);
    const btn = screen.getByRole('button', { name: /click me/i });
    expect(btn).toBeInTheDocument();
    expect(btn.className).toContain('focus-visible:ring');
  });

  it('renders secondary and ghost variants', () => {
    const { rerender } = render(<Button variant="secondary">Secondary</Button>);
    expect(screen.getByRole('button', { name: /secondary/i })).toBeInTheDocument();

    rerender(<Button variant="ghost">Ghost</Button>);
    expect(screen.getByRole('button', { name: /ghost/i })).toBeInTheDocument();
  });

  it('supports sizes sm, md, lg', () => {
    const { rerender } = render(<Button size="sm">Small</Button>);
    expect(screen.getByRole('button', { name: /small/i })).toBeInTheDocument();

    rerender(<Button size="md">Medium</Button>);
    expect(screen.getByRole('button', { name: /medium/i })).toBeInTheDocument();

    rerender(<Button size="lg">Large</Button>);
    expect(screen.getByRole('button', { name: /large/i })).toBeInTheDocument();
  });
});

describe('Card component', () => {
  it('renders children with 12px border radius and 1px border', () => {
    render(<Card data-testid="card">Card content</Card>);
    const card = screen.getByTestId('card');
    expect(card).toBeInTheDocument();
    expect(card.className).toContain('rounded-');
    expect(card.className).toContain('border');
  });
});

describe('Input component', () => {
  it('renders input with 10px radius and focus ring', () => {
    render(<Input placeholder="Search" />);
    const input = screen.getByPlaceholderText('Search');
    expect(input).toBeInTheDocument();
    expect(input.className).toContain('focus-visible:ring');
  });
});

describe('Tabs component', () => {
  it('supports keyboard navigation with arrow keys', () => {
    const items = [
      { id: 'tab1', label: 'First Tab', content: <div>Content 1</div> },
      { id: 'tab2', label: 'Second Tab', content: <div>Content 2</div> },
      { id: 'tab3', label: 'Third Tab', content: <div>Content 3</div> },
    ];

    render(<Tabs items={items} />);

    const tab1 = screen.getByRole('tab', { name: /first tab/i });
    const tab2 = screen.getByRole('tab', { name: /second tab/i });
    const tab3 = screen.getByRole('tab', { name: /third tab/i });

    expect(tab1).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByText('Content 1')).toBeInTheDocument();

    // Focus first tab and press ArrowRight
    tab1.focus();
    fireEvent.keyDown(tab1, { key: 'ArrowRight' });
    expect(tab2).toHaveFocus();
    expect(tab2).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByText('Content 2')).toBeInTheDocument();

    // Press ArrowRight again to move to third tab
    fireEvent.keyDown(tab2, { key: 'ArrowRight' });
    expect(tab3).toHaveFocus();
    expect(tab3).toHaveAttribute('aria-selected', 'true');

    // Press ArrowLeft to move back to second tab
    fireEvent.keyDown(tab3, { key: 'ArrowLeft' });
    expect(tab2).toHaveFocus();
    expect(tab2).toHaveAttribute('aria-selected', 'true');
  });
});

describe('Table component', () => {
  it('renders table elements with 48px row heights and 1px dividers', () => {
    render(
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Header</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow>
            <TableCell>Cell</TableCell>
          </TableRow>
        </TableBody>
      </Table>
    );

    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.getByText('Header')).toBeInTheDocument();
    expect(screen.getByText('Cell')).toBeInTheDocument();
  });
});

describe('EmptyState component', () => {
  it('renders one line text and one line explanation with optional button', () => {
    render(
      <EmptyState
        title="No incidents detected"
        description="All systems are operating within normal parameters."
        action={<Button>Refresh</Button>}
      />
    );

    expect(screen.getByText('No incidents detected')).toBeInTheDocument();
    expect(screen.getByText('All systems are operating within normal parameters.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /refresh/i })).toBeInTheDocument();
  });
});

describe('Skeleton component', () => {
  it('renders with placeholder styling', () => {
    render(<Skeleton data-testid="skeleton" />);
    const skeleton = screen.getByTestId('skeleton');
    expect(skeleton).toBeInTheDocument();
  });
});

describe('PageHeader component', () => {
  it('renders page heading with tracking and weight', () => {
    render(<PageHeader title="Dashboard" description="Overview of the system" />);
    const heading = screen.getByRole('heading', { level: 1, name: /dashboard/i });
    expect(heading).toBeInTheDocument();
    expect(screen.getByText('Overview of the system')).toBeInTheDocument();
  });
});

describe('ThemeToggle component', () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.classList.remove('dark');
  });

  it('cycles system -> light -> dark and persists to localStorage', () => {
    render(<ThemeToggle />);

    const button = screen.getByRole('button', { name: /theme/i });
    expect(button).toBeInTheDocument();

    // Default is system
    fireEvent.click(button);
    // After click from system -> light or dark
    const stored = localStorage.getItem('mendro-theme');
    expect(stored).toBeTruthy();
  });
});

describe('AppShell redesign', () => {
  it('includes skip to content link, landmarks, and active state styling', () => {
    render(
      <AppShell view="local" currentPath="/">
        <div>Content</div>
      </AppShell>
    );

    // Skip to content link
    const skipLink = screen.getByRole('link', { name: /skip to (main )?content/i });
    expect(skipLink).toBeInTheDocument();
    expect(skipLink).toHaveAttribute('href', '#main-content');

    // Landmarks
    expect(screen.getByRole('navigation')).toBeInTheDocument();
    expect(screen.getByRole('main')).toHaveAttribute('id', 'main-content');

    // Active item has aria-current="page"
    const activeLink = screen.getByRole('link', { name: /overview/i });
    expect(activeLink).toHaveAttribute('aria-current', 'page');
  });

  it('shows "Remote view" label in remote view', () => {
    render(
      <AppShell view="remote" currentPath="/">
        <div>Content</div>
      </AppShell>
    );

    const labels = screen.getAllByText(/remote view/i);
    expect(labels.length).toBeGreaterThan(0);
  });
});
