import type { Incident } from './types';
import { outcomeFor } from './outcome';

/**
 * Returns the plain-language headline for an incident per FRONTEND_DESIGN.md.
 * Strictly adheres to plain-language rules: no snake_case, no UPPER_CASE tokens, no jargon.
 */
export function outcomeHeadline(incident: Incident): string {
  const outcome = outcomeFor(incident);

  switch (outcome.kind) {
    case 'fixed': {
      const isRetried =
        (incident.plans && incident.plans.length >= 2) ||
        incident.plans?.some((p) => p.attempt === 2) ||
        incident.decisions?.some((d) => d.verdict === 'BLOCK');

      if (isRetried) {
        return 'Fixed on the second attempt. Mendro stopped the first plan because it was not safe.';
      }
      return 'Fixed';
    }

    case 'held':
      return 'Held. Nothing was run.';

    case 'undone':
      return 'Undone. The fix did not work, so Mendro put things back.';

    case 'cleared':
      return 'Cleared by itself. No fix was needed.';

    case 'blocked':
      return 'Stopped. Mendro did not run this fix because it was not safe.';

    case 'in_progress':
      return 'Still in progress.';

    default:
      return 'Still in progress.';
  }
}

/**
 * Returns plain-language secondary text when an explanation is not yet generated
 * or during in-progress execution.
 */
export function outcomeSubtext(incident: Incident): string | null {
  const outcome = outcomeFor(incident);
  if (outcome.kind === 'in_progress') {
    return 'Mendro is still working on this.';
  }
  return null;
}
