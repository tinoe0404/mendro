import React from 'react';
import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { StatusBanner } from '@/components/overview/StatusBanner';
import { Gauge } from '@/components/overview/Gauge';
import { StatusStrip } from '@/components/overview/StatusStrip';
import type { Incident } from '@/lib/types';
import {
  HEALTHY_HEADLINE,
  HEALTHY_SUBTITLE,
  INCIDENT_HEADLINE,
  INCIDENT_STAGE_TEXT,
  ATTENTION_HEADLINE,
  ATTENTION_CAUSE_TEXT,
  ATTENTION_CTA,
} from '@/lib/bannerText';

const BASE_INCIDENT: Incident = {
  id: 'INC-0001',
  fault_type: 'disk_temp_files',
  status: 'planning',
  opened_at: 1700000000,
  closed_at: null,
  plans: [],
  decisions: [],
  execution: null,
  explanation: null,
  notifications: [],
  audit: [],
};

describe('StatusBanner component', () => {
  it('renders healthy state with light-blue card, check icon, and correct text', () => {
    const { container } = render(<StatusBanner health="healthy" />);
    const banner = screen.getByRole('status');
    expect(banner).toHaveAttribute('aria-live', 'polite');
    expect(banner).toHaveClass('bg-blue-100');
    expect(screen.getByText(HEALTHY_HEADLINE)).toBeInTheDocument();
    expect(screen.getByText(HEALTHY_SUBTITLE)).toBeInTheDocument();
  });

  it('renders incident state with stage sentences and plain fault name', () => {
    // Planning stage
    const { rerender } = render(
      <StatusBanner health="incident" incident={{ ...BASE_INCIDENT, status: 'planning' }} />
    );
    expect(screen.getByRole('status')).toBeInTheDocument();
    expect(screen.getByText(INCIDENT_HEADLINE)).toBeInTheDocument();
    expect(screen.getByText('Temporary files filling disk')).toBeInTheDocument();
    expect(screen.getByText(INCIDENT_STAGE_TEXT.planning!)).toBeInTheDocument();

    // Verifying stage
    rerender(
      <StatusBanner health="incident" incident={{ ...BASE_INCIDENT, status: 'verifying' }} />
    );
    expect(screen.getByText(INCIDENT_STAGE_TEXT.verifying!)).toBeInTheDocument();

    // Executing stage
    rerender(
      <StatusBanner health="incident" incident={{ ...BASE_INCIDENT, status: 'executing' }} />
    );
    expect(screen.getByText(INCIDENT_STAGE_TEXT.executing!)).toBeInTheDocument();
  });

  it('renders attention state for deferred causes with solid black background and white text', () => {
    render(
      <StatusBanner
        health="attention"
        incident={{ ...BASE_INCIDENT, status: 'deferred' }}
      />
    );
    const banner = screen.getByRole('status');
    expect(banner).toHaveClass('bg-fg');
    expect(banner).toHaveClass('text-bg');
    expect(screen.getByText(ATTENTION_HEADLINE)).toBeInTheDocument();
    expect(screen.getByText(ATTENTION_CAUSE_TEXT.deferred)).toBeInTheDocument();
    expect(screen.getByText(ATTENTION_CTA)).toBeInTheDocument();
  });

  it('renders attention state for rolled_back causes', () => {
    render(
      <StatusBanner
        health="attention"
        incident={{ ...BASE_INCIDENT, status: 'rolled_back' }}
      />
    );
    expect(screen.getByText(ATTENTION_HEADLINE)).toBeInTheDocument();
    expect(screen.getByText(ATTENTION_CAUSE_TEXT.rolled_back)).toBeInTheDocument();
    expect(screen.getByText(ATTENTION_CTA)).toBeInTheDocument();
  });

  it('announces only on state/stage change: live region text does not change between polls with same state', () => {
    const { rerender } = render(
      <StatusBanner health="healthy" />
    );
    const banner = screen.getByRole('status');
    const initialText = banner.textContent;

    // Simulate poll returning same healthy state
    rerender(<StatusBanner health="healthy" />);
    expect(banner.textContent).toBe(initialText);

    // Transition to incident (planning)
    rerender(
      <StatusBanner health="incident" incident={{ ...BASE_INCIDENT, status: 'planning' }} />
    );
    const incidentText = banner.textContent;
    expect(incidentText).not.toBe(initialText);
    expect(incidentText).toContain(INCIDENT_HEADLINE);
    expect(incidentText).toContain(INCIDENT_STAGE_TEXT.planning);

    // Poll with same incident state/stage
    rerender(
      <StatusBanner health="incident" incident={{ ...BASE_INCIDENT, status: 'planning' }} />
    );
    expect(banner.textContent).toBe(incidentText);

    // Transition stage to verifying
    rerender(
      <StatusBanner health="incident" incident={{ ...BASE_INCIDENT, status: 'verifying' }} />
    );
    const verifyingText = banner.textContent;
    expect(verifyingText).not.toBe(incidentText);
    expect(verifyingText).toContain(INCIDENT_STAGE_TEXT.verifying);

    // Poll with same verifying stage
    rerender(
      <StatusBanner health="incident" incident={{ ...BASE_INCIDENT, status: 'verifying' }} />
    );
    expect(banner.textContent).toBe(verifyingText);
  });
});

describe('Gauge component', () => {
  it('renders meter role with aria-valuenow, min, max and label', () => {
    render(
      <Gauge label="Disk use" value={72} limit={90} ariaLabel="Disk use" />
    );
    const meter = screen.getByRole('meter');
    expect(meter).toHaveAttribute('aria-valuenow', '72');
    expect(meter).toHaveAttribute('aria-valuemin', '0');
    expect(meter).toHaveAttribute('aria-valuemax', '100');
    expect(meter).toHaveAttribute('aria-label', 'Disk use');
    expect(screen.getByText('72%')).toBeInTheDocument();
  });

  it('positions limit tick according to limit percentage', () => {
    render(
      <Gauge label="CPU use" value={45} limit={85} />
    );
    const tick = screen.getByTestId('limit-tick');
    expect(tick).toHaveStyle({ left: '85%' });
  });

  it('does not show above-limit alert or striped pattern when under limit', () => {
    render(
      <Gauge label="Memory use" value={50} limit={90} />
    );
    expect(screen.queryByText('Above the normal limit')).not.toBeInTheDocument();
    expect(screen.queryByTestId('gauge-pattern')).not.toBeInTheDocument();
  });

  it('shows above-limit alert and striped pattern when at or above limit', () => {
    render(
      <Gauge label="Disk use" value={96} limit={90} />
    );
    expect(screen.getByText('Above the normal limit')).toBeInTheDocument();
    expect(screen.getByTestId('gauge-pattern')).toBeInTheDocument();
  });
});

describe('StatusStrip component', () => {
  it('renders online connectivity with icon and policy version in monospace', () => {
    render(
      <StatusStrip
        connectivity="online"
        queuedAlerts={0}
        lastUpdated={1700000000}
        policyVersion="1"
        now={1700000010}
      />
    );
    expect(screen.getByText('Online')).toBeInTheDocument();
    expect(screen.getByText('No alerts waiting')).toBeInTheDocument();
    expect(screen.getByText('Updated just now')).toBeInTheDocument();
    expect(screen.getByText('Policy v1')).toHaveClass('font-mono');
  });

  it('renders offline message and offline status', () => {
    render(
      <StatusStrip
        connectivity="offline"
        queuedAlerts={2}
        lastUpdated={1700000000}
        policyVersion="1"
        now={1700000120}
      />
    );
    expect(
      screen.getByText(
        'Offline. Mendro keeps working, and alerts will be sent when the connection returns.'
      )
    ).toBeInTheDocument();
    expect(screen.getByText('Offline')).toBeInTheDocument();
    expect(screen.getByText('2 alerts waiting to send')).toBeInTheDocument();
  });

  it('renders single alert waiting singular wording', () => {
    render(
      <StatusStrip
        connectivity="online"
        queuedAlerts={1}
        lastUpdated={1700000000}
        policyVersion="2"
      />
    );
    expect(screen.getByText('1 alert waiting to send')).toBeInTheDocument();
  });

  it('has exact timestamp in title on hover', () => {
    render(
      <StatusStrip
        connectivity="online"
        queuedAlerts={0}
        lastUpdated={1700000000}
        policyVersion="1"
      />
    );
    const updatedEl = screen.getByTitle(/2023/);
    expect(updatedEl).toBeInTheDocument();
  });
});
