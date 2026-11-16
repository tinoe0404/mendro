import type { Incident } from './types';

export type StepId = 'detected' | 'planned' | 'checked' | 'fixed' | 'explained';

export type StepStatus = 'done' | 'current' | 'not-started' | 'held' | 'undone';

export interface StepInfo {
  id: StepId;
  label: string;
  status: StepStatus;
  sublabel?: string;
  caption?: string;
}

/**
 * Pure function mapping an incident to the 5-step stepper representation.
 * Returns null if the incident is cleared or null (stepper should not be shown).
 */
export function stepState(incident: Incident | null | undefined): StepInfo[] | null {
  if (!incident) {
    return null;
  }

  // Cleared incidents: not shown at all
  if (incident.status === 'cleared') {
    return null;
  }

  const hasAttempt2 = incident.plans.some((p) => p.attempt === 2);

  // Default initial steps
  const steps: StepInfo[] = [
    { id: 'detected', label: 'Detected', status: 'not-started' },
    { id: 'planned', label: 'Planned', status: 'not-started' },
    { id: 'checked', label: 'Checked', status: 'not-started' },
    { id: 'fixed', label: 'Fixed', status: 'not-started' },
    { id: 'explained', label: 'Explained', status: 'not-started' },
  ];

  switch (incident.status) {
    case 'open': {
      steps[0].status = 'done';
      steps[1].status = 'current';
      break;
    }

    case 'planning': {
      steps[0].status = 'done';
      steps[1].status = 'current';
      if (hasAttempt2) {
        steps[1].sublabel = 'Second attempt';
      }
      break;
    }

    case 'verifying': {
      steps[0].status = 'done';
      if (hasAttempt2) {
        // Blocked then retried (attempt 2 plan exists, status planning or verifying):
        // show a small "Second attempt" label under Planned, with Planned current again
        steps[1].status = 'current';
        steps[1].sublabel = 'Second attempt';
      } else {
        steps[1].status = 'done';
        steps[2].status = 'current';
      }
      break;
    }

    case 'executing': {
      steps[0].status = 'done';
      steps[1].status = 'done';
      if (hasAttempt2) {
        steps[1].sublabel = 'Second attempt';
      }
      steps[2].status = 'done';
      steps[3].status = 'current';
      break;
    }

    case 'resolved': {
      steps[0].status = 'done';
      steps[1].status = 'done';
      if (hasAttempt2) {
        steps[1].sublabel = 'Second attempt';
      }
      steps[2].status = 'done';
      steps[3].status = 'done';
      steps[4].status = 'done';
      break;
    }

    case 'deferred': {
      // Checked marked "Held" (outlined black, clock icon), later steps not started, caption "Nothing was run."
      steps[0].status = 'done';
      steps[1].status = 'done';
      steps[2].status = 'held';
      steps[2].caption = 'Nothing was run.';
      break;
    }

    case 'rolled_back': {
      // Fixed marked "Undone" (black outline, undo icon), Explained done
      steps[0].status = 'done';
      steps[1].status = 'done';
      steps[2].status = 'done';
      steps[3].status = 'undone';
      steps[4].status = 'done';
      break;
    }

    case 'blocked': {
      steps[0].status = 'done';
      steps[1].status = 'done';
      steps[2].status = 'held';
      break;
    }

    default: {
      steps[0].status = 'done';
      steps[1].status = 'current';
      break;
    }
  }

  return steps;
}
