'use client';

import React from 'react';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { StatusPill, type StatusPillState } from '@/components/ui/StatusPill';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Disclosure } from '@/components/ui/Disclosure';
import { Tabs } from '@/components/ui/Tabs';
import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
} from '@/components/ui/Table';
import { EmptyState } from '@/components/ui/EmptyState';
import { Skeleton } from '@/components/ui/Skeleton';
import { PageHeader } from '@/components/ui/PageHeader';

const PALETTE = [
  { token: '--bg', name: 'Background', class: 'bg-bg text-fg border border-border' },
  { token: '--surface', name: 'Surface', class: 'bg-surface text-fg border border-border' },
  { token: '--fg', name: 'Foreground', class: 'bg-fg text-bg' },
  { token: '--fg-muted', name: 'Foreground Muted', class: 'bg-muted text-bg' },
  { token: '--border', name: 'Border', class: 'bg-border text-fg' },
  { token: '--hover', name: 'Hover', class: 'bg-hover text-fg border border-border' },
  { token: '--blue-100', name: 'Blue 100', class: 'bg-blue-100 text-fg' },
  { token: '--blue-300', name: 'Blue 300', class: 'bg-blue-300 text-black' },
  { token: '--blue-500', name: 'Blue 500', class: 'bg-blue-500 text-black' },
];

const STATUS_STATES: StatusPillState[] = [
  'approve',
  'block',
  'defer',
  'not-run',
  'in-progress',
  'rolled-back',
];

export default function StyleguidePage() {
  return (
    <div className="space-y-12">
      <PageHeader
        title="Design System & Styleguide"
        description="Comprehensive reference for tokens, typography, and UI components."
      />

      {/* Task 15 Removal Note */}
      <div className="p-4 rounded-card border border-border bg-blue-100 text-fg text-body">
        <p className="font-medium">Note: This page is removed in Task 15.</p>
        <p className="text-caption text-muted mt-0.5">
          It serves as an internal living styleguide to verify token compliance and component visual states.
        </p>
      </div>

      {/* 1. Palette */}
      <section className="space-y-4">
        <h2 className="text-section font-semibold text-fg tracking-[-0.01em]">
          1. Palette Swatches
        </h2>
        <p className="text-body text-muted">
          All colours come strictly from design tokens. Greys are black or white at reduced opacity.
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-4">
          {PALETTE.map((swatch) => (
            <div
              key={swatch.token}
              className="p-4 rounded-card border border-border bg-surface flex flex-col gap-2"
            >
              <div
                className={`h-16 w-full rounded-md flex items-center justify-center font-mono text-caption ${swatch.class}`}
              >
                {swatch.token}
              </div>
              <div className="flex justify-between items-center text-caption">
                <span className="font-medium text-fg">{swatch.name}</span>
                <span className="font-mono text-muted">{swatch.token}</span>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 2. Typography Scale */}
      <section className="space-y-4">
        <h2 className="text-section font-semibold text-fg tracking-[-0.01em]">
          2. Typography Scale
        </h2>
        <Card className="space-y-6">
          <div className="border-b border-border pb-4">
            <span className="text-caption text-muted block mb-1">Status number (40px, 600)</span>
            <div className="text-status font-semibold text-fg">99.8%</div>
          </div>
          <div className="border-b border-border pb-4">
            <span className="text-caption text-muted block mb-1">Page heading (28px, 600, -0.01em)</span>
            <div className="text-heading font-semibold text-fg">Page heading title</div>
          </div>
          <div className="border-b border-border pb-4">
            <span className="text-caption text-muted block mb-1">Section heading (20px, 600, -0.01em)</span>
            <div className="text-section font-semibold text-fg">Section heading title</div>
          </div>
          <div className="border-b border-border pb-4">
            <span className="text-caption text-muted block mb-1">Default / Base text (16px, 400)</span>
            <div className="text-base text-fg">
              Mendro is monitoring system services and auto-remediating detected anomalies.
            </div>
          </div>
          <div className="border-b border-border pb-4">
            <span className="text-caption text-muted block mb-1">Body / Tables (14px, 400)</span>
            <div className="text-body text-fg">
              Standard body copy used in tables, card descriptions, and notifications.
            </div>
          </div>
          <div className="border-b border-border pb-4">
            <span className="text-caption text-muted block mb-1">Caption / Secondary (13px, 400)</span>
            <div className="text-caption text-muted">
              Secondary metadata, timestamps, and compact status indicators.
            </div>
          </div>
          <div>
            <span className="text-caption text-muted block mb-1">Monospace stack (13px)</span>
            <div className="font-mono text-caption text-fg">
              /var/log/mendro/agent.log &middot; commit: 0cf08eb &middot; SHA256: e3b0c44
            </div>
          </div>
        </Card>
      </section>

      {/* 3. StatusPill */}
      <section className="space-y-4">
        <h2 className="text-section font-semibold text-fg tracking-[-0.01em]">
          3. Status Encoding (StatusPill)
        </h2>
        <Card>
          <div className="flex flex-wrap gap-4 items-center">
            {STATUS_STATES.map((state) => (
              <StatusPill key={state} state={state} />
            ))}
          </div>
        </Card>
      </section>

      {/* 4. Buttons */}
      <section className="space-y-4">
        <h2 className="text-section font-semibold text-fg tracking-[-0.01em]">
          4. Buttons
        </h2>
        <Card className="space-y-6">
          <div className="space-y-2">
            <span className="text-caption text-muted block">Variants</span>
            <div className="flex flex-wrap gap-3">
              <Button variant="primary">Primary</Button>
              <Button variant="secondary">Secondary</Button>
              <Button variant="ghost">Ghost</Button>
              <Button variant="primary" disabled>
                Disabled
              </Button>
            </div>
          </div>
          <div className="space-y-2">
            <span className="text-caption text-muted block">Sizes (sm, md - 40px desktop / 44px coarse, lg)</span>
            <div className="flex flex-wrap items-center gap-3">
              <Button size="sm">Small (32px)</Button>
              <Button size="md">Medium (40px/44px)</Button>
              <Button size="lg">Large (48px)</Button>
            </div>
          </div>
        </Card>
      </section>

      {/* 5. Inputs & Selects */}
      <section className="space-y-4">
        <h2 className="text-section font-semibold text-fg tracking-[-0.01em]">
          5. Inputs & Selects
        </h2>
        <Card className="space-y-4 max-w-md">
          <Input placeholder="Enter hostname or service name..." />
          <Input defaultValue="Disabled input value" disabled />
          <Select
            options={[
              { value: 'all', label: 'All fault types' },
              { value: 'disk_temp_files', label: 'Temporary files filling disk' },
              { value: 'service_down', label: 'Service stopped' },
            ]}
          />
          <Select
            disabled
            options={[{ value: 'disabled', label: 'Disabled select option' }]}
          />
          <div className="pt-2 border-t border-border">
            <Disclosure title="Technical details">
              <p className="text-caption text-muted font-mono">
                policy_version: 1.0.0<br />
                target: /sandbox/app/tmp<br />
                operation: clear_temp
              </p>
            </Disclosure>
          </div>
        </Card>
      </section>

      {/* 6. Tabs */}
      <section className="space-y-4">
        <h2 className="text-section font-semibold text-fg tracking-[-0.01em]">
          6. Tabs
        </h2>
        <Card>
          <Tabs
            items={[
              {
                id: 'tab-overview',
                label: 'Overview',
                content: (
                  <p className="text-body text-fg pt-2">
                    Overview tab content showing system health summary and telemetry charts.
                  </p>
                ),
              },
              {
                id: 'tab-audit',
                label: 'Audit Log',
                content: (
                  <p className="text-body text-fg pt-2">
                    Audit log entries detailing recent execution steps and verification checks.
                  </p>
                ),
              },
              {
                id: 'tab-config',
                label: 'Configuration',
                content: (
                  <p className="text-body text-fg pt-2">
                    Configuration settings and policy boundaries.
                  </p>
                ),
              },
            ]}
          />
        </Card>
      </section>

      {/* 7. Tables */}
      <section className="space-y-4">
        <h2 className="text-section font-semibold text-fg tracking-[-0.01em]">
          7. Tables
        </h2>
        <Card className="p-0 overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Service</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Latency</TableHead>
                <TableHead className="text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              <TableRow>
                <TableCell className="font-medium">nginx-proxy</TableCell>
                <TableCell>
                  <StatusPill state="approve" label="Healthy" />
                </TableCell>
                <TableCell className="font-mono text-caption">12ms</TableCell>
                <TableCell className="text-right">
                  <Button size="sm" variant="ghost">Inspect</Button>
                </TableCell>
              </TableRow>
              <TableRow>
                <TableCell className="font-medium">postgresql</TableCell>
                <TableCell>
                  <StatusPill state="block" label="Failed" />
                </TableCell>
                <TableCell className="font-mono text-caption">--</TableCell>
                <TableCell className="text-right">
                  <Button size="sm" variant="secondary">Restart</Button>
                </TableCell>
              </TableRow>
              <TableRow>
                <TableCell className="font-medium">worker-daemon</TableCell>
                <TableCell>
                  <StatusPill state="in-progress" label="Syncing" />
                </TableCell>
                <TableCell className="font-mono text-caption">45ms</TableCell>
                <TableCell className="text-right">
                  <Button size="sm" variant="ghost">Logs</Button>
                </TableCell>
              </TableRow>
            </TableBody>
          </Table>
        </Card>
      </section>

      {/* 8. EmptyState */}
      <section className="space-y-4">
        <h2 className="text-section font-semibold text-fg tracking-[-0.01em]">
          8. Empty State
        </h2>
        <EmptyState
          title="No unresolved alerts"
          description="All automated remediation workflows executed successfully."
          action={<Button variant="secondary">View history</Button>}
        />
      </section>

      {/* 9. Skeleton */}
      <section className="space-y-4">
        <h2 className="text-section font-semibold text-fg tracking-[-0.01em]">
          9. Skeletons
        </h2>
        <Card className="space-y-3">
          <Skeleton className="h-6 w-1/3" />
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-5/6" />
        </Card>
      </section>
    </div>
  );
}

