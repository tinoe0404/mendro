/**
 * Plain-language wording for the StatusBanner component.
 * All text here follows the voice rules in FRONTEND_DESIGN.md section 7:
 * calm, plain words for the shop owner, no snake_case, no UPPER_CASE tokens, no jargon.
 */

import type { IncidentStatus } from './types';

/* ─── Healthy state ─── */

export const HEALTHY_HEADLINE = 'Everything is running normally';
export const HEALTHY_SUBTITLE = 'Mendro is watching this computer.';

/* ─── Incident (in-progress) state ─── */

export const INCIDENT_HEADLINE = 'Mendro is fixing a problem';

/**
 * Maps the incident status to a plain sentence describing the current stage.
 * Only the in-progress statuses are relevant here.
 */
export const INCIDENT_STAGE_TEXT: Partial<Record<IncidentStatus, string>> = {
  planning: 'Working out the safest fix',
  verifying: 'Checking the fix is safe',
  executing: 'Applying the fix',
};

/* ─── Attention state ─── */

export const ATTENTION_HEADLINE = 'Needs your attention';

export type AttentionCause = 'deferred' | 'rolled_back';

export const ATTENTION_CAUSE_TEXT: Record<AttentionCause, string> = {
  deferred:
    'Mendro did not run a fix because it could not confirm it was safe.',
  rolled_back: 'A fix did not work and Mendro undid it.',
};

export const ATTENTION_CTA = 'Please contact your technician.';
