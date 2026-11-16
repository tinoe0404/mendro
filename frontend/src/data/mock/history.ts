import {
  CHECK_ORDER,
  type CheckId,
} from '@/lib/names';
import type {
  AuditEntry,
  CheckResult,
  Decision,
  Execution,
  FaultType,
  FixPlan,
  Incident,
  IncidentStatus,
  Notification,
  Operation,
  Sample,
  Verdict,
} from '@/lib/types';
import type { Clock } from '@/lib/clock';
import { Mulberry32 } from './prng';

export interface MockHistoryOptions {
  seed?: number;
  clock?: Clock;
  now?: number;
  stopAtFirstFail?: boolean;
}

interface IncidentSpec {
  fault_type: FaultType;
  outcomeType:
    | 'resolved_attempt_1'
    | 'blocked_then_resolved'
    | 'deferred'
    | 'rolled_back'
    | 'cleared';
  blockedCheck?: CheckId;
  deferredCheck?: CheckId;
  isUnknownLlm?: boolean;
}

const FAULT_DEFAULT_OPS: Record<FaultType, Operation> = {
  disk_temp_files: 'clear_temp',
  disk_logs: 'rotate_logs',
  memory_leak: 'restart_application',
  service_down: 'restart_service',
  config_error: 'rollback_config',
  unknown: 'clear_temp',
};

const FAULT_TARGETS: Record<FaultType, string> = {
  disk_temp_files: '/sandbox/app/tmp',
  disk_logs: '/sandbox/app/logs',
  memory_leak: 'shopapp.service',
  service_down: 'postgresql.service',
  config_error: '/sandbox/app/config',
  unknown: '/sandbox/app/tmp',
};

function createPassChecks(op: Operation, fault: FaultType): CheckResult[] {
  return [
    {
      check_name: 'well_formed',
      status: 'PASS',
      reason_code: 'OK',
      detail: 'Plan parameters match schema requirements.',
      evidence_used: ['plan.operation', 'plan.target'],
    },
    {
      check_name: 'problem_is_real',
      status: 'PASS',
      reason_code: 'OK',
      detail: 'Telemetry confirms metric exceeded safe operating threshold.',
      evidence_used: ['telemetry.sample'],
    },
    {
      check_name: 'action_fits_fault',
      status: 'PASS',
      reason_code: 'OK',
      detail: 'Action is permitted for the diagnosed condition.',
      evidence_used: ['policy.actions'],
    },
    {
      check_name: 'target_allowed',
      status: 'PASS',
      reason_code: 'OK',
      detail: 'Target path is within allowed directory boundaries.',
      evidence_used: ['policy.scope_roots'],
    },
    {
      check_name: 'risk_is_low',
      status: 'PASS',
      reason_code: 'OK',
      detail: 'Assessed risk rating meets automated execution threshold.',
      evidence_used: ['policy.base_risk'],
    },
    {
      check_name: 'can_be_undone',
      status: 'PASS',
      reason_code: 'OK',
      detail: 'Verified recovery step is available if action fails.',
      evidence_used: ['policy.recovery_step'],
    },
  ];
}

export function generateMockHistory(options: MockHistoryOptions = {}): Incident[] {
  const seed = options.seed ?? 42;
  const prng = new Mulberry32(seed);
  const now = options.clock ? options.clock.now() : (options.now ?? 1700000000);
  const stopAtFirstFail = options.stopAtFirstFail ?? false;

  // 1. Build the exact 30 incident templates
  const specs: IncidentSpec[] = [
    // 2 cleared
    { fault_type: 'disk_temp_files', outcomeType: 'cleared' },
    { fault_type: 'disk_logs', outcomeType: 'cleared' },

    // 4 blocked then resolved
    {
      fault_type: 'disk_temp_files',
      outcomeType: 'blocked_then_resolved',
      blockedCheck: 'target_allowed',
    },
    {
      fault_type: 'disk_logs',
      outcomeType: 'blocked_then_resolved',
      blockedCheck: 'target_allowed',
    },
    {
      fault_type: 'memory_leak',
      outcomeType: 'blocked_then_resolved',
      blockedCheck: 'action_fits_fault',
    },
    {
      fault_type: 'service_down',
      outcomeType: 'blocked_then_resolved',
      blockedCheck: 'can_be_undone',
    },

    // 2 deferred
    {
      fault_type: 'disk_temp_files',
      outcomeType: 'deferred',
      deferredCheck: 'problem_is_real',
    },
    {
      fault_type: 'config_error',
      outcomeType: 'deferred',
      deferredCheck: 'risk_is_low',
    },

    // 2 rolled back
    { fault_type: 'memory_leak', outcomeType: 'rolled_back' },
    { fault_type: 'service_down', outcomeType: 'rolled_back' },

    // 3 unknown resolved (source: llm)
    { fault_type: 'unknown', outcomeType: 'resolved_attempt_1', isUnknownLlm: true },
    { fault_type: 'unknown', outcomeType: 'resolved_attempt_1', isUnknownLlm: true },
    { fault_type: 'unknown', outcomeType: 'resolved_attempt_1', isUnknownLlm: true },

    // 17 resolved attempt 1 (source: rule)
    // disk_temp_files (5) -> total 8
    { fault_type: 'disk_temp_files', outcomeType: 'resolved_attempt_1' },
    { fault_type: 'disk_temp_files', outcomeType: 'resolved_attempt_1' },
    { fault_type: 'disk_temp_files', outcomeType: 'resolved_attempt_1' },
    { fault_type: 'disk_temp_files', outcomeType: 'resolved_attempt_1' },
    { fault_type: 'disk_temp_files', outcomeType: 'resolved_attempt_1' },

    // disk_logs (4) -> total 6
    { fault_type: 'disk_logs', outcomeType: 'resolved_attempt_1' },
    { fault_type: 'disk_logs', outcomeType: 'resolved_attempt_1' },
    { fault_type: 'disk_logs', outcomeType: 'resolved_attempt_1' },
    { fault_type: 'disk_logs', outcomeType: 'resolved_attempt_1' },

    // memory_leak (4) -> total 6
    { fault_type: 'memory_leak', outcomeType: 'resolved_attempt_1' },
    { fault_type: 'memory_leak', outcomeType: 'resolved_attempt_1' },
    { fault_type: 'memory_leak', outcomeType: 'resolved_attempt_1' },
    { fault_type: 'memory_leak', outcomeType: 'resolved_attempt_1' },

    // service_down (2) -> total 4
    { fault_type: 'service_down', outcomeType: 'resolved_attempt_1' },
    { fault_type: 'service_down', outcomeType: 'resolved_attempt_1' },

    // config_error (2) -> total 3
    { fault_type: 'config_error', outcomeType: 'resolved_attempt_1' },
    { fault_type: 'config_error', outcomeType: 'resolved_attempt_1' },
  ];

  // Shuffle specs deterministically to distribute faults and outcomes across the 14 days
  const shuffledSpecs = prng.shuffle(specs);

  // 2. Generate 30 distinct, strictly increasing opened_at timestamps over the 14 days before now
  // Day 0 (14 days ago) to Day 13 (yesterday / today)
  // More on weekdays, none at exact duplicate times
  const daySec = 86400;
  const startSec = now - 14 * daySec;

  const rawTimestamps: number[] = [];
  // 14 days: distribute 30 incidents across them
  // e.g. weekdays get 2 or 3, weekends get 1 or 0
  for (let day = 0; day < 14; day++) {
    const dayStart = startSec + day * daySec;
    const date = new Date(dayStart * 1000);
    const dayOfWeek = date.getUTCDay(); // 0 is Sunday, 6 is Saturday
    const isWeekend = dayOfWeek === 0 || dayOfWeek === 6;

    // Number of incidents for this day
    let countOnDay: number;
    if (isWeekend) {
      countOnDay = day % 2 === 0 ? 1 : 0;
    } else {
      countOnDay = (day % 3 === 0 || day === 13) ? 3 : 2;
    }

    for (let c = 0; c < countOnDay; c++) {
      if (rawTimestamps.length < 30) {
        // Business / operating hours between 08:00 and 20:00 UTC
        const secInDay = 8 * 3600 + Math.floor(prng.next() * 12 * 3600);
        rawTimestamps.push(dayStart + secInDay);
      }
    }
  }

  // Fill any remaining to reach exactly 30
  while (rawTimestamps.length < 30) {
    const randomDay = prng.nextInt(14);
    const dayStart = startSec + randomDay * daySec;
    rawTimestamps.push(dayStart + 9 * 3600 + Math.floor(prng.next() * 10 * 3600));
  }

  // Sort raw timestamps strictly ascending
  rawTimestamps.sort((a, b) => a - b);

  // Ensure strict strictly increasing separation (at least 600s apart)
  const openedTimestamps: number[] = [];
  let lastTime = startSec + 3600;
  for (let i = 0; i < 30; i++) {
    let t = rawTimestamps[i];
    if (t <= lastTime + 600) {
      t = lastTime + 600 + prng.nextInt(1800);
    }
    // Stay before now - 1800
    if (t > now - 1800) {
      t = now - 1800 - (29 - i) * 60;
    }
    openedTimestamps.push(t);
    lastTime = t;
  }

  let notifCounter = 1;
  const incidents: Incident[] = [];

  for (let i = 0; i < 30; i++) {
    const id = `INC-${String(i + 1).padStart(4, '0')}`;
    const spec = shuffledSpecs[i];
    const opened_at = openedTimestamps[i];

    const plans: FixPlan[] = [];
    const decisions: Decision[] = [];
    let execution: Execution | null = null;
    let explanation: string | null = null;
    const notifications: Notification[] = [];
    const audit: AuditEntry[] = [];
    let closed_at: number | null = null;
    let status: IncidentStatus = 'resolved';

    audit.push({
      at: opened_at,
      event: 'opened',
      detail: 'Abnormal telemetry signature detected. Incident opened.',
    });

    if (spec.outcomeType === 'cleared') {
      status = 'cleared';
      closed_at = opened_at + 120;
      explanation = 'System sensor readings returned to normal levels without intervention.';
      audit.push({
        at: closed_at,
        event: 'cleared',
        detail: 'Sensor metrics normalized without requiring a repair action.',
      });
    } else if (spec.outcomeType === 'resolved_attempt_1') {
      status = 'resolved';
      const planTime = opened_at + 15;
      const decTime = opened_at + 25;
      const execStart = opened_at + 35;
      const execEnd = opened_at + 65;
      closed_at = opened_at + 75;

      const op = FAULT_DEFAULT_OPS[spec.fault_type];
      const target = FAULT_TARGETS[spec.fault_type];
      const source = spec.isUnknownLlm ? 'llm' : 'rule';

      plans.push({
        operation: op,
        target,
        parameters: { target_path: target },
        fault_type: spec.fault_type === 'unknown' ? 'disk_temp_files' : spec.fault_type,
        source,
        attempt: 1,
      });

      audit.push({
        at: planTime,
        event: 'planned',
        detail: `Fix plan created using ${source} engine.`,
      });

      const checks = createPassChecks(op, spec.fault_type);
      decisions.push({
        verdict: 'APPROVE',
        results: checks,
        policy_version: '1',
        decided_at: decTime,
      });

      audit.push({
        at: decTime,
        event: 'decided',
        detail: 'Verifier approved plan against safety policy.',
      });

      const beforeSample: Sample = {
        timestamp: execStart - 5,
        cpu_pct: spec.fault_type === 'service_down' ? 5 : 42,
        ram_pct: spec.fault_type === 'memory_leak' ? 95 : 54,
        disk_pct: spec.fault_type === 'disk_temp_files' || spec.fault_type === 'disk_logs' ? 96 : 65,
        disk_growth_pct_per_min: spec.fault_type === 'disk_temp_files' ? 2.5 : 0.05,
        net_kbps: 220,
        during_incident: true,
        llm_running: false,
      };

      const afterSample: Sample = {
        timestamp: execEnd + 5,
        cpu_pct: 18,
        ram_pct: spec.fault_type === 'memory_leak' ? 44 : 52,
        disk_pct: spec.fault_type === 'disk_temp_files' || spec.fault_type === 'disk_logs' ? 66 : 65,
        disk_growth_pct_per_min: 0.01,
        net_kbps: 180,
        during_incident: false,
        llm_running: false,
      };

      execution = {
        started_at: execStart,
        finished_at: execEnd,
        outcome: 'fixed',
        before: beforeSample,
        after: afterSample,
        rolled_back: false,
      };

      audit.push({
        at: execStart,
        event: 'executing',
        detail: 'Executing automated repair action.',
      });
      audit.push({
        at: execEnd,
        event: 'executed',
        detail: 'Repair action finished successfully. Metrics normalized.',
      });

      if (spec.fault_type === 'disk_temp_files') {
        explanation = 'Temporary files were cleaned up to free disk space.';
      } else if (spec.fault_type === 'disk_logs') {
        explanation = 'Old log files were archived and rotated to free storage.';
      } else if (spec.fault_type === 'memory_leak') {
        explanation = 'The main application was restarted to free system memory.';
      } else if (spec.fault_type === 'service_down') {
        explanation = 'The database service was restarted after stopping.';
      } else if (spec.fault_type === 'config_error') {
        explanation = 'The previous working configuration was restored.';
      } else {
        explanation = 'Background cache files were purged to restore balance.';
      }

      audit.push({
        at: closed_at,
        event: 'closed',
        detail: 'Incident closed and marked resolved.',
      });
    } else if (spec.outcomeType === 'blocked_then_resolved') {
      status = 'resolved';
      const plan1Time = opened_at + 15;
      const dec1Time = opened_at + 25;
      const plan2Time = opened_at + 55;
      const dec2Time = opened_at + 65;
      const execStart = opened_at + 75;
      const execEnd = opened_at + 105;
      closed_at = opened_at + 115;

      const op = FAULT_DEFAULT_OPS[spec.fault_type];
      const target = FAULT_TARGETS[spec.fault_type];

      // Attempt 1: flawed plan
      let attempt1Op = op;
      let attempt1Target = target;
      if (spec.blockedCheck === 'target_allowed') {
        attempt1Target = spec.fault_type === 'disk_temp_files' ? '/sandbox/db/app.tmp' : '/etc/system.log';
      } else if (spec.blockedCheck === 'action_fits_fault') {
        attempt1Op = 'clear_temp';
      }

      plans.push({
        operation: attempt1Op,
        target: attempt1Target,
        parameters: { target_path: attempt1Target },
        fault_type: spec.fault_type,
        source: 'rule',
        attempt: 1,
      });

      audit.push({
        at: plan1Time,
        event: 'planned',
        detail: 'Initial fix plan generated.',
      });

      // Decision 1: BLOCK
      const checks1 = createPassChecks(attempt1Op, spec.fault_type);
      const blockedIdx = checks1.findIndex((c) => c.check_name === spec.blockedCheck);
      if (blockedIdx >= 0) {
        let reasonCode: CheckResult['reason_code'] = 'TARGET_PROTECTED';
        let detail = 'Target path falls inside protected directory.';
        if (spec.blockedCheck === 'action_fits_fault') {
          reasonCode = 'ACTION_NOT_ALLOWED_FOR_FAULT';
          detail = 'Proposed action is not allowed for this fault type.';
        } else if (spec.blockedCheck === 'can_be_undone') {
          reasonCode = 'NO_RECOVERY';
          detail = 'No rollback procedure configured for proposed target.';
        } else if (attempt1Target.startsWith('/etc')) {
          reasonCode = 'TARGET_OUT_OF_SCOPE';
          detail = 'Target path is outside allowed directory boundaries.';
        }

        checks1[blockedIdx] = {
          check_name: spec.blockedCheck!,
          status: 'FAIL',
          reason_code: reasonCode,
          detail,
          evidence_used: ['policy.safety_rule'],
        };

        if (stopAtFirstFail) {
          for (let j = blockedIdx + 1; j < checks1.length; j++) {
            checks1[j] = {
              check_name: CHECK_ORDER[j],
              status: 'NOT_RUN',
              reason_code: 'OK',
              detail: 'Check was not run because an earlier check failed.',
              evidence_used: [],
            };
          }
        }
      }

      decisions.push({
        verdict: 'BLOCK',
        results: checks1,
        policy_version: '1',
        decided_at: dec1Time,
      });

      audit.push({
        at: dec1Time,
        event: 'decided',
        detail: 'Verifier blocked attempt 1 for policy safety violation.',
      });

      // Attempt 2: corrected plan
      plans.push({
        operation: op,
        target,
        parameters: { target_path: target },
        fault_type: spec.fault_type,
        source: 'rule',
        attempt: 2,
      });

      audit.push({
        at: plan2Time,
        event: 'planned',
        detail: 'Corrected fix plan generated for attempt 2.',
      });

      const checks2 = createPassChecks(op, spec.fault_type);
      decisions.push({
        verdict: 'APPROVE',
        results: checks2,
        policy_version: '1',
        decided_at: dec2Time,
      });

      audit.push({
        at: dec2Time,
        event: 'decided',
        detail: 'Verifier approved corrected plan on attempt 2.',
      });

      const beforeSample: Sample = {
        timestamp: execStart - 5,
        cpu_pct: spec.fault_type === 'service_down' ? 5 : 42,
        ram_pct: spec.fault_type === 'memory_leak' ? 95 : 54,
        disk_pct: spec.fault_type === 'disk_temp_files' || spec.fault_type === 'disk_logs' ? 96 : 65,
        disk_growth_pct_per_min: spec.fault_type === 'disk_temp_files' ? 2.5 : 0.05,
        net_kbps: 220,
        during_incident: true,
        llm_running: false,
      };

      const afterSample: Sample = {
        timestamp: execEnd + 5,
        cpu_pct: 18,
        ram_pct: spec.fault_type === 'memory_leak' ? 44 : 52,
        disk_pct: spec.fault_type === 'disk_temp_files' || spec.fault_type === 'disk_logs' ? 66 : 65,
        disk_growth_pct_per_min: 0.01,
        net_kbps: 180,
        during_incident: false,
        llm_running: false,
      };

      execution = {
        started_at: execStart,
        finished_at: execEnd,
        outcome: 'fixed',
        before: beforeSample,
        after: afterSample,
        rolled_back: false,
      };

      audit.push({
        at: execStart,
        event: 'executing',
        detail: 'Executing automated repair action on attempt 2.',
      });
      audit.push({
        at: execEnd,
        event: 'executed',
        detail: 'Repair action finished successfully. Metrics normalized.',
      });

      if (spec.fault_type === 'disk_temp_files') {
        explanation = 'The initial plan was rejected because the path was protected, then an updated plan cleaned temporary files.';
      } else if (spec.fault_type === 'disk_logs') {
        explanation = 'The initial plan was rejected because the target was outside the allowed folder, then an updated plan archived logs.';
      } else if (spec.fault_type === 'memory_leak') {
        explanation = 'The initial plan was rejected because the action did not fit the problem, then an updated plan restarted the application.';
      } else {
        explanation = 'The initial plan was rejected because no rollback was configured, then an updated plan restarted the service safely.';
      }

      audit.push({
        at: closed_at,
        event: 'closed',
        detail: 'Incident closed and marked resolved after successful second attempt.',
      });
    } else if (spec.outcomeType === 'deferred') {
      status = 'deferred';
      const planTime = opened_at + 15;
      const decTime = opened_at + 25;
      closed_at = opened_at + 60;

      const op = FAULT_DEFAULT_OPS[spec.fault_type];
      const target = FAULT_TARGETS[spec.fault_type];

      plans.push({
        operation: op,
        target,
        parameters: { target_path: target },
        fault_type: spec.fault_type,
        source: 'rule',
        attempt: 1,
      });

      audit.push({
        at: planTime,
        event: 'planned',
        detail: 'Automated fix plan created.',
      });

      const checks = createPassChecks(op, spec.fault_type);
      const deferIdx = checks.findIndex((c) => c.check_name === spec.deferredCheck);
      if (deferIdx >= 0) {
        const reasonCode: CheckResult['reason_code'] =
          spec.deferredCheck === 'risk_is_low' ? 'RISK_UNKNOWN' : 'EVIDENCE_MISSING';
        const detail =
          spec.deferredCheck === 'risk_is_low'
            ? 'Action risk rating could not be determined with current telemetry.'
            : 'Required metric telemetry was missing or inconclusive.';

        checks[deferIdx] = {
          check_name: spec.deferredCheck!,
          status: 'UNKNOWN',
          reason_code: reasonCode,
          detail,
          evidence_used: [],
        };
      }

      decisions.push({
        verdict: 'DEFER',
        results: checks,
        policy_version: '1',
        decided_at: decTime,
      });

      audit.push({
        at: decTime,
        event: 'decided',
        detail: 'Verifier deferred plan due to missing information.',
      });

      execution = null;

      if (spec.deferredCheck === 'risk_is_low') {
        explanation = 'Automated repair was deferred because the risk level was undetermined.';
      } else {
        explanation = 'Automated repair was deferred because telemetry was incomplete.';
      }

      audit.push({
        at: closed_at,
        event: 'closed',
        detail: 'Incident closed and marked deferred for human review.',
      });
    } else if (spec.outcomeType === 'rolled_back') {
      status = 'rolled_back';
      const planTime = opened_at + 15;
      const decTime = opened_at + 25;
      const execStart = opened_at + 35;
      const execEnd = opened_at + 85;
      closed_at = opened_at + 95;

      const op = FAULT_DEFAULT_OPS[spec.fault_type];
      const target = FAULT_TARGETS[spec.fault_type];

      plans.push({
        operation: op,
        target,
        parameters: { target_path: target },
        fault_type: spec.fault_type,
        source: 'rule',
        attempt: 1,
      });

      audit.push({
        at: planTime,
        event: 'planned',
        detail: 'Automated fix plan created.',
      });

      const checks = createPassChecks(op, spec.fault_type);
      decisions.push({
        verdict: 'APPROVE',
        results: checks,
        policy_version: '1',
        decided_at: decTime,
      });

      audit.push({
        at: decTime,
        event: 'decided',
        detail: 'Verifier approved repair action.',
      });

      const beforeSample: Sample = {
        timestamp: execStart - 5,
        cpu_pct: 42,
        ram_pct: spec.fault_type === 'memory_leak' ? 96 : 55,
        disk_pct: 65,
        disk_growth_pct_per_min: 0.05,
        net_kbps: 120,
        during_incident: true,
        llm_running: false,
      };

      const afterSample: Sample = {
        timestamp: execEnd + 5,
        cpu_pct: 40,
        ram_pct: spec.fault_type === 'memory_leak' ? 95 : 54,
        disk_pct: 65,
        disk_growth_pct_per_min: 0.05,
        net_kbps: 110,
        during_incident: true,
        llm_running: false,
      };

      execution = {
        started_at: execStart,
        finished_at: execEnd,
        outcome: 'failed_rolled_back',
        before: beforeSample,
        after: afterSample,
        rolled_back: true,
      };

      audit.push({
        at: execStart,
        event: 'executing',
        detail: 'Executing automated repair action.',
      });
      audit.push({
        at: execEnd,
        event: 'executed',
        detail: 'Metrics failed to improve. Rolled back to safe state.',
      });

      if (spec.fault_type === 'memory_leak') {
        explanation = 'The application restart was rolled back after memory usage remained high.';
      } else {
        explanation = 'The service restart was rolled back after the process failed to pass health checks.';
      }

      audit.push({
        at: closed_at,
        event: 'closed',
        detail: 'Incident closed and marked rolled back.',
      });
    }

    // Generate notifications for closed non-cleared incidents (2 per incident = 56 total)
    if (status !== 'cleared' && closed_at !== null) {
      const isRetryIncident = notifCounter === 1; // Exactly one notification has attempts: 2
      const waSentAt = isRetryIncident ? closed_at + 45 : closed_at + 2;

      notifications.push({
        id: `NOTIF-${String(notifCounter++).padStart(4, '0')}`,
        channel: 'whatsapp',
        status: 'sent',
        attempts: isRetryIncident ? 2 : 1,
        next_retry_at: null,
        message: explanation || 'System notification regarding recent activity.',
        created_at: closed_at,
        sent_at: waSentAt,
      });

      notifications.push({
        id: `NOTIF-${String(notifCounter++).padStart(4, '0')}`,
        channel: 'email',
        status: 'sent',
        attempts: 1,
        next_retry_at: null,
        message: explanation || 'System notification regarding recent activity.',
        created_at: closed_at,
        sent_at: closed_at + 3,
      });
    }

    incidents.push({
      id,
      fault_type: spec.fault_type,
      status,
      opened_at,
      closed_at,
      plans,
      decisions,
      execution,
      explanation,
      notifications,
      audit,
    });
  }

  return incidents;
}
