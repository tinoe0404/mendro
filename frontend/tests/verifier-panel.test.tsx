import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { VerifierPanel } from '@/components/incident/VerifierPanel';
import type { Incident, Decision, FixPlan, CheckResult } from '@/lib/types';
import { CHECK_ORDER } from '@/lib/names';

describe('VerifierPanel', () => {
  const basePlan: FixPlan = {
    attempt: 1,
    operation: 'clear_temp',
    target: '/sandbox/app/tmp',
    parameters: {},
    fault_type: 'disk_temp_files',
    source: 'rule',
  };

  const approveDecision: Decision = {
    verdict: 'APPROVE',
    results: CHECK_ORDER.map((id) => ({
      check_name: id,
      status: 'PASS',
      reason_code: 'OK',
      detail: `Verified ${id}`,
      evidence_used: ['telemetry.disk_pct', 'policy.actions'],
    })),
    policy_version: '1',
    decided_at: 1700000050,
  };

  it('renders APPROVE banner with blue-100 styling, check icon, and verdict sentence', () => {
    const incident: Incident = {
      id: 'INC-0001',
      status: 'resolved',
      fault_type: 'disk_temp_files',
      opened_at: 1700000000,
      closed_at: 1700000100,
      plans: [basePlan],
      decisions: [approveDecision],
      execution: null,
      explanation: 'Resolved cleanly.',
      notifications: [],
      audit: [],
    };

    render(<VerifierPanel incident={incident} attempt={1} />);

    expect(screen.getByRole('heading', { name: /safety checks/i })).toBeInTheDocument();
    expect(
      screen.getByText("Mendro checked this plan against the computer's current state and found it safe to run.")
    ).toBeInTheDocument();

    const banner = screen.getByTestId('verdict-banner');
    expect(banner.className).toContain('bg-blue-100');
    expect(banner.className).toContain('border-blue-300');

    // 6 check rows
    const list = screen.getByRole('list', { name: /safety check results/i });
    expect(list).toBeInTheDocument();
    for (const id of CHECK_ORDER) {
      const row = screen.getByTestId(`check-row-${id}`);
      expect(row.className).toContain('border-blue-300');
      expect(row).toHaveTextContent(/passed/i);
    }
  });

  it('renders BLOCK banner with solid black styling, white text, and singular/plural failed count', () => {
    const blockResults: CheckResult[] = [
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
        detail: 'No reversal step',
        evidence_used: ['policy.recovery_step'],
      },
    ];

    const blockDecision: Decision = {
      verdict: 'BLOCK',
      results: blockResults,
      policy_version: '1',
      decided_at: 1700000050,
    };

    const incident: Incident = {
      id: 'INC-0002',
      status: 'blocked',
      fault_type: 'disk_logs',
      opened_at: 1700000000,
      closed_at: null,
      plans: [basePlan],
      decisions: [blockDecision],
      execution: null,
      explanation: null,
      notifications: [],
      audit: [],
    };

    render(<VerifierPanel incident={incident} attempt={1} />);

    const banner = screen.getByTestId('verdict-banner');
    expect(banner.className).toContain('bg-fg');
    expect(banner.className).toContain('text-bg');
    expect(
      screen.getByText('Stopped. 3 of 6 checks failed, so Mendro did not run this plan.')
    ).toBeInTheDocument();

    // Check row 3 (action_fits_fault), 4 (target_allowed), 6 (can_be_undone) have FAIL left bar (border-fg)
    expect(screen.getByTestId('check-row-action_fits_fault').className).toContain('border-fg');
    expect(screen.getByTestId('check-row-target_allowed').className).toContain('border-fg');
    expect(screen.getByTestId('check-row-can_be_undone').className).toContain('border-fg');

    // FAIL rows start expanded by default
    expect(screen.getByText('Action suitability')).toBeInTheDocument();
    expect(screen.getByText('Allowed actions for this problem')).toBeInTheDocument();
  });

  it('renders DEFER banner with white styling and 1.5px border', () => {
    const deferResults: CheckResult[] = [
      { check_name: 'well_formed', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
      { check_name: 'problem_is_real', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
      { check_name: 'action_fits_fault', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
      { check_name: 'target_allowed', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
      {
        check_name: 'risk_is_low',
        status: 'UNKNOWN',
        reason_code: 'RISK_UNKNOWN',
        detail: 'Risk unreadable',
        evidence_used: [],
      },
      { check_name: 'can_be_undone', status: 'PASS', reason_code: 'OK', detail: '', evidence_used: [] },
    ];

    const deferDecision: Decision = {
      verdict: 'DEFER',
      results: deferResults,
      policy_version: '1',
      decided_at: 1700000050,
    };

    const incident: Incident = {
      id: 'INC-0004',
      status: 'deferred',
      fault_type: 'service_down',
      opened_at: 1700000000,
      closed_at: 1700000100,
      plans: [basePlan],
      decisions: [deferDecision],
      execution: null,
      explanation: 'Deferred.',
      notifications: [],
      audit: [],
    };

    render(<VerifierPanel incident={incident} attempt={1} />);

    const banner = screen.getByTestId('verdict-banner');
    expect(banner.className).toContain('border-[1.5px]');
    expect(banner.className).toContain('border-border');
    expect(
      screen.getByText('Held. Mendro could not confirm every check, so it ran nothing.')
    ).toBeInTheDocument();

    // UNKNOWN row has dashed border
    const row = screen.getByTestId('check-row-risk_is_low');
    expect(row.className).toContain('border-dashed');
    expect(row).toHaveTextContent(/could not confirm/i);

    // UNKNOWN row starts expanded by default
    expect(screen.getByText('Risk assessment')).toBeInTheDocument();
  });

  it('renders empty message when incident has no plans/decisions (e.g. cleared)', () => {
    const clearedIncident: Incident = {
      id: 'INC-0006',
      status: 'cleared',
      fault_type: 'disk_temp_files',
      opened_at: 1700000000,
      closed_at: 1700000100,
      plans: [],
      decisions: [],
      execution: null,
      explanation: 'Cleared on its own.',
      notifications: [],
      audit: [],
    };

    render(<VerifierPanel incident={clearedIncident} attempt={1} />);

    expect(
      screen.getByText('No safety checks were needed because no fix was proposed.')
    ).toBeInTheDocument();
  });

  it('renders trust note disclosure in footer with policy version', () => {
    const incident: Incident = {
      id: 'INC-0001',
      status: 'resolved',
      fault_type: 'disk_temp_files',
      opened_at: 1700000000,
      closed_at: 1700000100,
      plans: [basePlan],
      decisions: [approveDecision],
      execution: null,
      explanation: 'Resolved.',
      notifications: [],
      audit: [],
    };

    render(<VerifierPanel incident={incident} attempt={1} />);

    // Footer disclosure button
    const trustButton = screen.getByRole('button', { name: /why you can trust this/i });
    expect(trustButton).toBeInTheDocument();
    fireEvent.click(trustButton);

    expect(
      screen.getByText(
        "These checks read the computer's current state themselves. They do not rely on what the planner saw."
      )
    ).toBeInTheDocument();

    expect(screen.getByText(/policy v1/i)).toBeInTheDocument();
  });
});
