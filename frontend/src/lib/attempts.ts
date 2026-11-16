import type { Incident, FixPlan, Decision } from './types';

export interface AttemptItem {
  attempt: number;
  plan: FixPlan;
  decision: Decision | null;
}

export function attemptsOf(incident: Incident): AttemptItem[] {
  if (!incident.plans || incident.plans.length === 0) {
    return [];
  }

  return incident.plans.map((plan, index) => {
    const decision = incident.decisions?.[index] ?? null;
    return {
      attempt: plan.attempt ?? index + 1,
      plan,
      decision,
    };
  });
}
