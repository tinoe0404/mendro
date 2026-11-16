import {
  CHECK_ORDER,
  type CheckId,
} from '@/lib/names';
import {
  INCIDENT_STATUSES,
  FAULT_TYPES,
  type Incident,
  type IncidentStatus,
  type FaultType,
} from '@/lib/types';

const VALID_STATUSES = new Set<IncidentStatus>(INCIDENT_STATUSES);
const VALID_FAULTS = new Set<FaultType>(FAULT_TYPES);

const FORBIDDEN_WORDS = [
  /\bresolve\b/i,
  /\bresolving\b/i,
  /\bsymlink\b/i,
  /\bevidence\b/i,
];

const SNAKE_CASE_REGEX = /\b[a-z]+_[a-z]+\b/;
const UPPER_CASE_REGEX = /\b[A-Z]{2,}\b/;

export function validateIncident(incident: Incident): void {
  // 1. ID format
  if (!/^INC-\d{4}$/.test(incident.id)) {
    throw new Error(`Invalid incident ID format: "${incident.id}"`);
  }

  // 2. Status & Fault type
  if (!VALID_STATUSES.has(incident.status)) {
    throw new Error(`Invalid incident status: "${incident.status}" in ${incident.id}`);
  }
  if (!VALID_FAULTS.has(incident.fault_type)) {
    throw new Error(`Invalid fault type: "${incident.fault_type}" in ${incident.id}`);
  }

  // 3. Timestamps ordering
  if (incident.opened_at <= 0) {
    throw new Error(`opened_at must be positive: ${incident.opened_at} in ${incident.id}`);
  }

  if (incident.closed_at !== null) {
    if (incident.closed_at < incident.opened_at) {
      throw new Error(
        `closed_at (${incident.closed_at}) must be after opened_at (${incident.opened_at}) in ${incident.id}`
      );
    }
  }

  // 4. Status-specific rules
  if (incident.status === 'cleared') {
    if (incident.plans.length > 0) {
      throw new Error(`Cleared incident must not have plans in ${incident.id}`);
    }
    if (incident.decisions.length > 0) {
      throw new Error(`Cleared incident must not have decisions in ${incident.id}`);
    }
    if (incident.execution !== null && incident.execution.outcome !== 'not_run') {
      throw new Error(`Cleared incident must not have execution in ${incident.id}`);
    }
  } else if (incident.status === 'resolved') {
    if (incident.plans.length === 0) {
      throw new Error(`Resolved incident must have at least one plan in ${incident.id}`);
    }
    if (incident.decisions.length === 0) {
      throw new Error(`Resolved incident must have at least one decision in ${incident.id}`);
    }
    const lastDecision = incident.decisions[incident.decisions.length - 1];
    if (lastDecision.verdict !== 'APPROVE') {
      throw new Error(
        `Resolved incident must end with APPROVE verdict, got ${lastDecision.verdict} in ${incident.id}`
      );
    }
    if (!incident.execution || incident.execution.outcome !== 'fixed') {
      throw new Error(`Resolved incident must have fixed execution in ${incident.id}`);
    }
    if (incident.execution.rolled_back) {
      throw new Error(`Resolved incident must not be rolled back in ${incident.id}`);
    }
    if (!incident.execution.after) {
      throw new Error(`Resolved incident must have after sample in ${incident.id}`);
    }
  } else if (incident.status === 'rolled_back') {
    if (incident.decisions.length === 0) {
      throw new Error(`Rolled-back incident must have decisions in ${incident.id}`);
    }
    if (!incident.execution || incident.execution.outcome !== 'failed_rolled_back') {
      throw new Error(`Rolled-back incident must have failed_rolled_back execution in ${incident.id}`);
    }
    if (!incident.execution.rolled_back) {
      throw new Error(`Rolled-back incident must have rolled_back: true in ${incident.id}`);
    }
  } else if (incident.status === 'deferred') {
    if (incident.decisions.length === 0) {
      throw new Error(`Deferred incident must have decisions in ${incident.id}`);
    }
    const lastDecision = incident.decisions[incident.decisions.length - 1];
    if (lastDecision.verdict !== 'DEFER') {
      throw new Error(`Deferred incident must end with DEFER verdict in ${incident.id}`);
    }
    if (incident.execution !== null && incident.execution.outcome !== 'not_run') {
      throw new Error(`Deferred incident must not execute a plan in ${incident.id}`);
    }
  }

  // 5. Operations & Plans consistency
  const EXPECTED_OPS: Record<string, string> = {
    disk_temp_files: 'clear_temp',
    disk_logs: 'rotate_logs',
    memory_leak: 'restart_application',
    service_down: 'restart_service',
    config_error: 'rollback_config',
  };

  incident.plans.forEach((plan, idx) => {
    if (plan.attempt !== idx + 1) {
      throw new Error(`Plan attempt ${plan.attempt} does not match index ${idx + 1} in ${incident.id}`);
    }
    // For known fault types, valid plans must match the operation
    // (Only attempt 1 in blocked cases can intentionally propose a mismatch)
    if (incident.fault_type !== 'unknown' && idx === incident.plans.length - 1) {
      const expectedOp = EXPECTED_OPS[incident.fault_type];
      if (incident.status === 'resolved' && plan.operation !== expectedOp) {
        throw new Error(
          `Final plan operation ${plan.operation} does not match fault ${incident.fault_type} in ${incident.id}`
        );
      }
    }
  });

  // 6. Decisions & Checks consistency
  incident.decisions.forEach((decision, dIdx) => {
    if (decision.results.length !== 6) {
      throw new Error(
        `Decision ${dIdx + 1} must have 6 checks, found ${decision.results.length} in ${incident.id}`
      );
    }

    // Verify order
    decision.results.forEach((check, cIdx) => {
      const expectedId: CheckId = CHECK_ORDER[cIdx];
      if (check.check_name !== expectedId) {
        throw new Error(
          `Check at index ${cIdx} is ${check.check_name}, expected ${expectedId} in ${incident.id}`
        );
      }
    });

    if (decision.verdict === 'APPROVE') {
      for (const check of decision.results) {
        if (check.status !== 'PASS') {
          throw new Error(
            `APPROVE decision cannot have non-PASS check (${check.check_name}: ${check.status}) in ${incident.id}`
          );
        }
      }
    } else if (decision.verdict === 'BLOCK') {
      const hasFail = decision.results.some((c) => c.status === 'FAIL');
      if (!hasFail) {
        throw new Error(`BLOCK decision must contain at least one FAIL check in ${incident.id}`);
      }
    } else if (decision.verdict === 'DEFER') {
      const hasFail = decision.results.some((c) => c.status === 'FAIL');
      if (hasFail) {
        throw new Error(`DEFER decision cannot contain a FAIL check in ${incident.id}`);
      }
      const hasUnknown = decision.results.some(
        (c) =>
          c.status === 'UNKNOWN' &&
          (c.reason_code === 'EVIDENCE_MISSING' || c.reason_code === 'RISK_UNKNOWN')
      );
      if (!hasUnknown) {
        throw new Error(
          `DEFER decision must contain an UNKNOWN check with EVIDENCE_MISSING or RISK_UNKNOWN in ${incident.id}`
        );
      }
    }
  });

  // 7. Execution details
  if (incident.execution && incident.execution.outcome !== 'not_run') {
    const exec = incident.execution;
    if (exec.started_at < incident.opened_at) {
      throw new Error(`Execution started before incident opened in ${incident.id}`);
    }
    if (exec.finished_at < exec.started_at) {
      throw new Error(`Execution finished before it started in ${incident.id}`);
    }
    if (incident.closed_at !== null && exec.finished_at > incident.closed_at) {
      throw new Error(`Execution finished after incident closed in ${incident.id}`);
    }
  }

  // 8. Explanation plain language rules
  if (incident.closed_at !== null) {
    if (!incident.explanation || incident.explanation.trim().length === 0) {
      throw new Error(`Closed incident must have explanation in ${incident.id}`);
    }
    const expl = incident.explanation;
    if (SNAKE_CASE_REGEX.test(expl)) {
      throw new Error(`Explanation contains snake_case: "${expl}" in ${incident.id}`);
    }
    if (UPPER_CASE_REGEX.test(expl)) {
      throw new Error(`Explanation contains UPPER_CASE token: "${expl}" in ${incident.id}`);
    }
    for (const forbidden of FORBIDDEN_WORDS) {
      if (forbidden.test(expl)) {
        throw new Error(`Explanation contains forbidden jargon ${forbidden}: "${expl}" in ${incident.id}`);
      }
    }
  }

  // 9. Notifications
  if (incident.status !== 'cleared' && incident.closed_at !== null) {
    if (incident.notifications.length === 0) {
      throw new Error(`Closed non-cleared incident must have notifications in ${incident.id}`);
    }
    for (const notif of incident.notifications) {
      if (notif.created_at < incident.opened_at) {
        throw new Error(`Notification created before incident opened in ${incident.id}`);
      }
      if (notif.sent_at !== null && notif.sent_at < notif.created_at) {
        throw new Error(`Notification sent before created in ${incident.id}`);
      }
    }
  }

  // 10. Audit trail ordering
  for (let i = 1; i < incident.audit.length; i++) {
    if (incident.audit[i].at < incident.audit[i - 1].at) {
      throw new Error(
        `Audit trail timestamps not in non-decreasing order in ${incident.id} (at ${i})`
      );
    }
  }
}
