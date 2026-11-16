import type { Incident, PlanSource } from './types';
import { FAULT_TYPE_NAMES } from './names';

export interface TimelineEvent {
  at: number;
  kind:
    | 'detected'
    | 'plan_proposed'
    | 'checked'
    | 'executing'
    | 'result'
    | 'explained'
    | 'alert_sent'
    | 'cleared';
  label: string;
  detail?: string;
}

function formatPlanSource(source: PlanSource): string {
  if (source === 'llm') {
    return 'the local model';
  }
  return "Mendro's rule list";
}

function formatVerdict(verdict: string): string {
  switch (verdict) {
    case 'APPROVE':
      return 'Approved by safety checks';
    case 'BLOCK':
      return 'Blocked by safety checks';
    case 'DEFER':
      return 'Held by safety checks';
    default:
      return verdict;
  }
}

/**
 * Pure function deriving ordered timeline events from the incident data structure.
 * Does not parse string audit logs. Preserves stable ordering for simultaneous events.
 */
export function buildTimeline(incident: Incident): TimelineEvent[] {
  const events: TimelineEvent[] = [];

  // 1. Detected
  const faultName =
    FAULT_TYPE_NAMES[incident.fault_type]?.name ?? incident.fault_type;
  events.push({
    at: incident.opened_at,
    kind: 'detected',
    label: 'Detected',
    detail: faultName,
  });

  // 2. Cleared special case
  if (incident.status === 'cleared') {
    events.push({
      at: incident.closed_at ?? incident.opened_at,
      kind: 'cleared',
      label: 'Cleared',
      detail: 'No fix was needed.',
    });
    return events;
  }

  // 3. Plans and Decisions
  const plans = incident.plans ?? [];
  const decisions = incident.decisions ?? [];

  for (let i = 0; i < plans.length; i++) {
    const plan = plans[i];
    const decision = decisions[plan.attempt - 1] ?? decisions[i];

    // Timestamp for plan proposed
    const planTime = decision
      ? decision.decided_at
      : incident.execution?.started_at ??
        incident.opened_at + (plan.attempt === 1 ? 5 : 20);

    const sourceWord = formatPlanSource(plan.source);
    const planDetail =
      plan.attempt > 1
        ? `Attempt ${plan.attempt} from ${sourceWord}`
        : `from ${sourceWord}`;

    events.push({
      at: planTime,
      kind: 'plan_proposed',
      label: 'Plan proposed',
      detail: planDetail,
    });

    if (decision) {
      events.push({
        at: decision.decided_at,
        kind: 'checked',
        label: 'Checked',
        detail: formatVerdict(decision.verdict),
      });
    }
  }

  // Any remaining decisions not matched with a plan
  for (let i = plans.length; i < decisions.length; i++) {
    const dec = decisions[i];
    events.push({
      at: dec.decided_at,
      kind: 'checked',
      label: 'Checked',
      detail: formatVerdict(dec.verdict),
    });
  }

  // 4. Fix applied
  const exec = incident.execution;
  if (exec && exec.started_at > 0) {
    events.push({
      at: exec.started_at,
      kind: 'executing',
      label: 'Fix applied',
    });
  }

  // 5. Fix result
  const isFinished =
    exec &&
    (exec.finished_at > 0 ||
      incident.status === 'resolved' ||
      incident.status === 'rolled_back');

  if (exec && isFinished) {
    let resultDetail = 'Not run';
    if (exec.outcome === 'fixed') {
      resultDetail = 'Fixed';
    } else if (exec.outcome === 'failed_rolled_back' || exec.rolled_back) {
      resultDetail = 'Undone';
    }

    events.push({
      at: exec.finished_at > 0 ? exec.finished_at : exec.started_at,
      kind: 'result',
      label: 'Fix result',
      detail: resultDetail,
    });
  }

  // 6. Explained
  if (incident.explanation) {
    const explainTime =
      incident.closed_at ??
      exec?.finished_at ??
      exec?.started_at ??
      incident.opened_at;

    events.push({
      at: explainTime,
      kind: 'explained',
      label: 'Explained',
      detail: incident.explanation,
    });
  }

  // 7. Alert sent (one per notification sent)
  const notifs = incident.notifications ?? [];
  for (const notif of notifs) {
    if (notif.status === 'sent') {
      const channelLabel = notif.channel === 'whatsapp' ? 'WhatsApp' : 'Email';
      events.push({
        at: notif.sent_at ?? notif.created_at,
        kind: 'alert_sent',
        label: 'Alert sent',
        detail: `${channelLabel} alert`,
      });
    }
  }

  // Sort by time, stable ties preserving logical insertion order
  return [...events].sort((a, b) => a.at - b.at);
}
