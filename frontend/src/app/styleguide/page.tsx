'use client';

import React from 'react';
import { notFound } from 'next/navigation';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { StatusPill, type StatusPillState } from '@/components/ui/StatusPill';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Switch } from '@/components/ui/Switch';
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
import { VerifierPanel } from '@/components/incident/VerifierPanel';
import { CHECK_ORDER } from '@/lib/names';
import type { Incident, FixPlan } from '@/lib/types';

const styleguidePlan: FixPlan = {
  attempt: 1,
  operation: 'clear_temp',
  target: '/sandbox/app/tmp',
  parameters: {},
  fault_type: 'disk_temp_files',
  source: 'rule',
};

const styleguideApproveIncident: Incident = {
  id: 'INC-DEMO-01',
  status: 'resolved',
  fault_type: 'disk_temp_files',
  opened_at: 1700000000,
  closed_at: 1700000080,
  plans: [styleguidePlan],
  decisions: [
    {
      verdict: 'APPROVE',
      results: CHECK_ORDER.map((id) => ({
        check_name: id,
        status: 'PASS',
        reason_code: 'OK',
        detail: 'Safety check passed criteria.',
        evidence_used: ['telemetry.disk_pct', 'policy.actions'],
      })),
      policy_version: '1',
      decided_at: 1700000050,
    },
  ],
  execution: null,
  explanation: 'Cleaned temporary files.',
  notifications: [],
  audit: [],
};

const styleguideBlockIncident: Incident = {
  id: 'INC-DEMO-02',
  status: 'blocked',
  fault_type: 'disk_logs',
  opened_at: 1700000000,
  closed_at: null,
  plans: [styleguidePlan],
  decisions: [
    {
      verdict: 'BLOCK',
      results: [
        { check_name: 'well_formed', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
        { check_name: 'problem_is_real', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
        {
          check_name: 'action_fits_fault',
          status: 'FAIL',
          reason_code: 'ACTION_NOT_ALLOWED_FOR_FAULT',
          detail: 'Action does not fit fault',
          evidence_used: ['policy.actions'],
        },
        {
          check_name: 'target_allowed',
          status: 'FAIL',
          reason_code: 'TARGET_PROTECTED',
          detail: 'Target path protected',
          evidence_used: ['policy.protected_targets'],
        },
        { check_name: 'risk_is_low', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
        {
          check_name: 'can_be_undone',
          status: 'FAIL',
          reason_code: 'NO_RECOVERY',
          detail: 'No recovery step',
          evidence_used: ['policy.recovery_step'],
        },
      ],
      policy_version: '1',
      decided_at: 1700000050,
    },
  ],
  execution: null,
  explanation: null,
  notifications: [],
  audit: [],
};

const styleguideDeferIncident: Incident = {
  id: 'INC-DEMO-03',
  status: 'deferred',
  fault_type: 'service_down',
  opened_at: 1700000000,
  closed_at: 1700000080,
  plans: [styleguidePlan],
  decisions: [
    {
      verdict: 'DEFER',
      results: [
        { check_name: 'well_formed', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
        { check_name: 'problem_is_real', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
        { check_name: 'action_fits_fault', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
        { check_name: 'target_allowed', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
        {
          check_name: 'risk_is_low',
          status: 'UNKNOWN',
          reason_code: 'RISK_UNKNOWN',
          detail: 'Risk could not be determined',
          evidence_used: [],
        },
        { check_name: 'can_be_undone', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
      ],
      policy_version: '1',
      decided_at: 1700000050,
    },
  ],
  execution: null,
  explanation: null,
  notifications: [],
  audit: [],
};

const styleguidePartialIncident: Incident = {
  id: 'INC-DEMO-04',
  status: 'verifying',
  fault_type: 'disk_temp_files',
  opened_at: 1700000000,
  closed_at: null,
  plans: [styleguidePlan],
  decisions: [
    {
      verdict: 'APPROVE',
      results: [
        { check_name: 'well_formed', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
        { check_name: 'problem_is_real', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
      ],
      policy_version: '1',
      decided_at: 1700000050,
    },
  ],
  execution: null,
  explanation: null,
  notifications: [],
  audit: [],
};

const styleguideNotRunIncident: Incident = {
  id: 'INC-DEMO-05',
  status: 'cleared',
  fault_type: 'disk_temp_files',
  opened_at: 1700000000,
  closed_at: 1700000050,
  plans: [],
  decisions: [],
  execution: null,
  explanation: 'Cleared on its own.',
  notifications: [],
  audit: [],
};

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
  if (process.env.NODE_ENV === 'production') {
    notFound();
  }

  const [switchChecked, setSwitchChecked] = React.useState(true);
  return (
    <div className="space-y-12">
      <title>Styleguide · Mendro</title>
      <PageHeader
        title="Design System & Styleguide"
        description="Comprehensive reference for tokens, typography, and UI components."
      />

      {/* Development-only Note */}
      <div className="p-4 rounded-card border border-border bg-blue-100 text-fg text-body">
        <p className="font-medium">Development build only</p>
        <p className="text-caption text-muted mt-0.5">
          This living styleguide is excluded from production builds. It serves to verify token compliance and component visual states during development.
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
          <div className="pt-2 border-t border-border space-y-3">
            <span className="text-caption text-muted block font-medium">
              Switches (role=&quot;switch&quot;, 44px touch target)
            </span>
            <Switch
              checked={switchChecked}
              onCheckedChange={setSwitchChecked}
              label="Demonstration mode"
              description="Shows the Demo page in the menu and plays a short sound when an incident opens."
            />
            <Switch
              checked={false}
              onCheckedChange={() => {}}
              disabled
              label="Disabled switch"
              description="This control is disabled"
            />
          </div>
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

      {/* 10. Verifier Panel */}
      <section className="space-y-6">
        <h2 className="text-section font-semibold text-fg tracking-[-0.01em]">
          10. Verifier Panel
        </h2>

        <div className="space-y-8">
          <div>
            <h3 className="text-body font-medium text-muted mb-2">Approved</h3>
            <VerifierPanel incident={styleguideApproveIncident} />
          </div>

          <div>
            <h3 className="text-body font-medium text-muted mb-2">Blocked (Solid black band)</h3>
            <VerifierPanel incident={styleguideBlockIncident} />
          </div>

          <div>
            <h3 className="text-body font-medium text-muted mb-2">Deferred (Held)</h3>
            <VerifierPanel incident={styleguideDeferIncident} />
          </div>

          <div>
            <h3 className="text-body font-medium text-muted mb-2">Partial (Verification in progress)</h3>
            <VerifierPanel incident={styleguidePartialIncident} />
          </div>

          <div>
            <h3 className="text-body font-medium text-muted mb-2">Not Run (No fix proposed)</h3>
            <VerifierPanel incident={styleguideNotRunIncident} />
          </div>
        </div>
      </section>
    </div>
  );
}

