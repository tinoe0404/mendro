import { CHECK_ORDER } from '@/lib/names';
import type {
  CheckResult,
  Decision,
  Execution,
  FaultType,
  FixPlan,
  Incident,
  IncidentStatus,
  Notification,
  Overview,
  ScenarioId,
  ScoredSample,
} from '@/lib/types';

export const DEFAULT_STOP_AT_FIRST_FAIL = false;

const ALLOWED_TRANSITIONS: Record<IncidentStatus, IncidentStatus[]> = {
  open: ['planning', 'cleared'],
  planning: ['verifying'],
  verifying: ['executing', 'planning', 'deferred', 'blocked'],
  executing: ['resolved', 'rolled_back'],
  blocked: ['planning'],
  resolved: [],
  rolled_back: [],
  deferred: [],
  cleared: [],
};

export function transitionStatus(
  incident: Incident,
  nextStatus: IncidentStatus,
  nowSec: number
): void {
  const allowed = ALLOWED_TRANSITIONS[incident.status];
  if (!allowed || !allowed.includes(nextStatus)) {
    throw new Error(
      `Illegal status transition from "${incident.status}" to "${nextStatus}" in ${incident.id}`
    );
  }
  incident.status = nextStatus;

  if (incident.opened_at > nowSec) {
    throw new Error(
      `Incident opened_at (${incident.opened_at}) is after transition timestamp (${nowSec}) in ${incident.id}`
    );
  }

  if (['resolved', 'rolled_back', 'deferred', 'cleared'].includes(nextStatus)) {
    incident.closed_at = nowSec;
  }
}

export interface ScenarioContext {
  incident: Incident;
  overview: Overview;
  isOffline: boolean;
  stopAtFirstFail: boolean;
  nowSec: number;
}

export interface ScenarioStep {
  offsetMs: number;
  execute: (ctx: ScenarioContext) => void;
}

export interface ScenarioDefinition {
  id: ScenarioId;
  fault_type: FaultType;
  durationMs: number;
  steps: ScenarioStep[];
}

function applyStopAtFirstFail(
  results: CheckResult[],
  stopAtFirstFail: boolean
): CheckResult[] {
  if (!stopAtFirstFail) return results;
  const failIndex = results.findIndex((r) => r.status === 'FAIL');
  if (failIndex < 0) return results;

  return results.map((r, idx) => {
    if (idx > failIndex) {
      return {
        check_name: r.check_name,
        status: 'NOT_RUN',
        reason_code: 'OK',
        detail: 'Check was not run because an earlier check failed.',
        evidence_used: [],
      };
    }
    return r;
  });
}

function pushSample(
  ctx: ScenarioContext,
  patch: Partial<ScoredSample>
): void {
  const latest = ctx.overview.latest;
  const newSample: ScoredSample = {
    timestamp: ctx.nowSec,
    cpu_pct: patch.cpu_pct ?? latest.cpu_pct,
    ram_pct: patch.ram_pct ?? latest.ram_pct,
    disk_pct: patch.disk_pct ?? latest.disk_pct,
    disk_growth_pct_per_min: patch.disk_growth_pct_per_min ?? 0.01,
    net_kbps: patch.net_kbps ?? 150,
    during_incident: patch.during_incident ?? (ctx.incident.status !== 'resolved' && ctx.incident.status !== 'cleared'),
    llm_running: patch.llm_running ?? false,
    anomaly_score: patch.anomaly_score ?? latest.anomaly_score,
  };

  ctx.overview.latest = newSample;
  ctx.overview.series.push(newSample);
  if (ctx.overview.series.length > 240) {
    ctx.overview.series.shift();
  }
}

function createNotification(
  id: string,
  channel: 'whatsapp' | 'email',
  message: string,
  nowSec: number,
  isOffline: boolean
): Notification {
  if (isOffline) {
    return {
      id,
      channel,
      status: 'queued',
      attempts: 1,
      next_retry_at: nowSec + 30,
      message,
      created_at: nowSec,
      sent_at: null,
    };
  }
  return {
    id,
    channel,
    status: 'sent',
    attempts: 1,
    next_retry_at: null,
    message,
    created_at: nowSec,
    sent_at: nowSec,
  };
}

export function buildScenarioDefinition(
  id: ScenarioId,
  startSec: number
): ScenarioDefinition {
  switch (id) {
    case 'S1':
    case 'S7': {
      return {
        id,
        fault_type: 'disk_temp_files',
        durationMs: 35000,
        steps: [
          // Step 1: 0s - Incident opened
          {
            offsetMs: 0,
            execute: (ctx) => {
              ctx.incident.opened_at = ctx.nowSec;
              ctx.overview.health = 'incident';
              ctx.overview.open_incident_id = ctx.incident.id;
              pushSample(ctx, {
                disk_pct: 92,
                anomaly_score: 0.55,
                during_incident: true,
              });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'opened',
                detail: 'Sensor readings exceeded threshold. Incident opened.',
              });
            },
          },
          // Step 2: 5s - Planning
          {
            offsetMs: 5000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'planning', ctx.nowSec);
              pushSample(ctx, { disk_pct: 94, anomaly_score: 0.62 });
              const plan: FixPlan = {
                operation: 'clear_temp',
                target: '/sandbox/app/tmp',
                parameters: { max_age_hours: '24' },
                fault_type: 'disk_temp_files',
                source: 'rule',
                attempt: 1,
              };
              ctx.incident.plans.push(plan);
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'planned',
                detail: 'Fix plan created using rule engine.',
              });
            },
          },
          // Step 3: 10s - Verifying
          {
            offsetMs: 10000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'verifying', ctx.nowSec);
              pushSample(ctx, { disk_pct: 96, anomaly_score: 0.68 });
              const checks: CheckResult[] = [
                {
                  check_name: 'well_formed',
                  status: 'PASS',
                  reason_code: 'OK',
                  detail: 'Plan format is valid and structured correctly.',
                  evidence_used: ['plan.operation'],
                },
                {
                  check_name: 'problem_is_real',
                  status: 'PASS',
                  reason_code: 'OK',
                  detail: 'Sensor telemetry confirms disk usage above threshold.',
                  evidence_used: ['telemetry.disk_pct'],
                },
                {
                  check_name: 'action_fits_fault',
                  status: 'PASS',
                  reason_code: 'OK',
                  detail: 'Action clear temp fits temporary file accumulation.',
                  evidence_used: ['policy.actions'],
                },
                {
                  check_name: 'target_allowed',
                  status: 'PASS',
                  reason_code: 'OK',
                  detail: 'Target folder is within allowed temporary boundaries.',
                  evidence_used: ['policy.scope_roots'],
                },
                {
                  check_name: 'risk_is_low',
                  status: 'PASS',
                  reason_code: 'OK',
                  detail: 'Risk assessment is within automated limits.',
                  evidence_used: ['policy.base_risk'],
                },
                {
                  check_name: 'can_be_undone',
                  status: 'PASS',
                  reason_code: 'OK',
                  detail: 'Recovery procedure is available if needed.',
                  evidence_used: ['policy.recovery_step'],
                },
              ];
              const decision: Decision = {
                verdict: 'APPROVE',
                results: checks,
                policy_version: '1',
                decided_at: ctx.nowSec,
              };
              ctx.incident.decisions.push(decision);
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'decided',
                detail: 'Verifier approved plan against safety policy.',
              });
            },
          },
          // Step 4: 20s - Executing
          {
            offsetMs: 20000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'executing', ctx.nowSec);
              pushSample(ctx, { disk_pct: 96, anomaly_score: 0.68 });
              const exec: Execution = {
                started_at: ctx.nowSec,
                finished_at: ctx.nowSec + 10,
                outcome: 'fixed',
                before: {
                  timestamp: ctx.nowSec - 2,
                  cpu_pct: 22,
                  ram_pct: 45,
                  disk_pct: 96,
                  disk_growth_pct_per_min: 2.5,
                  net_kbps: 180,
                  during_incident: true,
                  llm_running: false,
                },
                after: {
                  timestamp: ctx.nowSec + 10,
                  cpu_pct: 18,
                  ram_pct: 44,
                  disk_pct: 72,
                  disk_growth_pct_per_min: 0.02,
                  net_kbps: 140,
                  during_incident: false,
                  llm_running: false,
                },
                rolled_back: false,
              };
              ctx.incident.execution = exec;
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'executing',
                detail: 'Executing automated repair action.',
              });
            },
          },
          // Step 5: 30s - Resolved
          {
            offsetMs: 30000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'resolved', ctx.nowSec);
              ctx.overview.health = 'healthy';
              ctx.overview.open_incident_id = null;
              ctx.incident.explanation = 'Temporary files were cleaned up to free disk space.';
              pushSample(ctx, { disk_pct: 72, anomaly_score: 0.12, during_incident: false });

              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'closed',
                detail: 'Incident closed and marked resolved.',
              });

              // Add notifications
              const notif1 = createNotification(
                `${ctx.incident.id}-wa`,
                'whatsapp',
                'Notice: automated repair action was performed and verified.',
                ctx.nowSec,
                ctx.isOffline
              );
              const notif2 = createNotification(
                `${ctx.incident.id}-em`,
                'email',
                'Notice: automated repair action was performed and verified.',
                ctx.nowSec,
                ctx.isOffline
              );
              ctx.incident.notifications = [notif1, notif2];
            },
          },
        ],
      };
    }

    case 'S2': {
      return {
        id: 'S2',
        fault_type: 'disk_logs',
        durationMs: 42000,
        steps: [
          // Step 1: 0s - Incident open
          {
            offsetMs: 0,
            execute: (ctx) => {
              ctx.incident.opened_at = ctx.nowSec;
              ctx.overview.health = 'incident';
              ctx.overview.open_incident_id = ctx.incident.id;
              pushSample(ctx, { disk_pct: 96, anomaly_score: 0.65, during_incident: true });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'opened',
                detail: 'Log storage reached critical threshold. Incident opened.',
              });
            },
          },
          // Step 2: 5s - Planning attempt 1
          {
            offsetMs: 5000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'planning', ctx.nowSec);
              pushSample(ctx, { disk_pct: 96, anomaly_score: 0.68 });
              ctx.incident.plans.push({
                operation: 'clear_temp',
                target: '/sandbox/db/data',
                parameters: { pattern: '*' },
                fault_type: 'disk_logs',
                source: 'rule',
                attempt: 1,
              });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'planned',
                detail: 'Attempt 1 fix plan generated.',
              });
            },
          },
          // Step 3: 12s - Verifying attempt 1 (BLOCK)
          {
            offsetMs: 12000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'verifying', ctx.nowSec);
              pushSample(ctx, { disk_pct: 96, anomaly_score: 0.7 });
              let checks1: CheckResult[] = [
                {
                  check_name: 'well_formed',
                  status: 'PASS',
                  reason_code: 'OK',
                  detail: 'Plan format is valid and structured correctly.',
                  evidence_used: ['plan.operation'],
                },
                {
                  check_name: 'problem_is_real',
                  status: 'PASS',
                  reason_code: 'OK',
                  detail: 'Sensor telemetry confirms storage limit reached.',
                  evidence_used: ['telemetry.disk_pct'],
                },
                {
                  check_name: 'action_fits_fault',
                  status: 'FAIL',
                  reason_code: 'ACTION_NOT_ALLOWED_FOR_FAULT',
                  detail: 'Proposed action clear temp does not fit log files.',
                  evidence_used: ['policy.actions'],
                },
                {
                  check_name: 'target_allowed',
                  status: 'FAIL',
                  reason_code: 'TARGET_PROTECTED',
                  detail: 'Target path is inside protected database folder.',
                  evidence_used: ['policy.protected_targets'],
                },
                {
                  check_name: 'risk_is_low',
                  status: 'PASS',
                  reason_code: 'OK',
                  detail: 'Base risk rating is low.',
                  evidence_used: ['policy.base_risk'],
                },
                {
                  check_name: 'can_be_undone',
                  status: 'FAIL',
                  reason_code: 'NO_RECOVERY',
                  detail: 'No recovery step exists for database files.',
                  evidence_used: ['policy.recovery_step'],
                },
              ];

              checks1 = applyStopAtFirstFail(checks1, ctx.stopAtFirstFail);

              ctx.incident.decisions.push({
                verdict: 'BLOCK',
                results: checks1,
                policy_version: '1',
                decided_at: ctx.nowSec,
              });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'decided',
                detail: 'Verifier blocked attempt 1 due to safety rule violations.',
              });
            },
          },
          // Step 4: 20s - Planning attempt 2
          {
            offsetMs: 20000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'planning', ctx.nowSec);
              pushSample(ctx, { disk_pct: 96, anomaly_score: 0.65 });
              ctx.incident.plans.push({
                operation: 'rotate_logs',
                target: '/sandbox/app/logs',
                parameters: { keep_versions: '3' },
                fault_type: 'disk_logs',
                source: 'rule',
                attempt: 2,
              });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'planned',
                detail: 'Corrected plan created for attempt 2.',
              });
            },
          },
          // Step 5: 26s - Verifying attempt 2 (APPROVE)
          {
            offsetMs: 26000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'verifying', ctx.nowSec);
              pushSample(ctx, { disk_pct: 96, anomaly_score: 0.65 });
              const checks2: CheckResult[] = CHECK_ORDER.map((id) => ({
                check_name: id,
                status: 'PASS',
                reason_code: 'OK',
                detail: 'Check passed safety criteria for log rotation.',
                evidence_used: ['policy.actions'],
              }));

              ctx.incident.decisions.push({
                verdict: 'APPROVE',
                results: checks2,
                policy_version: '1',
                decided_at: ctx.nowSec,
              });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'decided',
                detail: 'Verifier approved corrected plan on attempt 2.',
              });
            },
          },
          // Step 6: 32s - Executing attempt 2
          {
            offsetMs: 32000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'executing', ctx.nowSec);
              pushSample(ctx, { disk_pct: 96, anomaly_score: 0.65 });
              ctx.incident.execution = {
                started_at: ctx.nowSec,
                finished_at: ctx.nowSec + 6,
                outcome: 'fixed',
                before: {
                  timestamp: ctx.nowSec - 2,
                  cpu_pct: 25,
                  ram_pct: 46,
                  disk_pct: 96,
                  disk_growth_pct_per_min: 1.8,
                  net_kbps: 160,
                  during_incident: true,
                  llm_running: false,
                },
                after: {
                  timestamp: ctx.nowSec + 6,
                  cpu_pct: 19,
                  ram_pct: 45,
                  disk_pct: 68,
                  disk_growth_pct_per_min: 0.02,
                  net_kbps: 140,
                  during_incident: false,
                  llm_running: false,
                },
                rolled_back: false,
              };
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'executing',
                detail: 'Executing log rotation on attempt 2.',
              });
            },
          },
          // Step 7: 38s - Resolved
          {
            offsetMs: 38000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'resolved', ctx.nowSec);
              ctx.overview.health = 'healthy';
              ctx.overview.open_incident_id = null;
              ctx.incident.explanation =
                'The initial plan was rejected because the path was protected, then an updated plan archived logs.';
              pushSample(ctx, { disk_pct: 68, anomaly_score: 0.11, during_incident: false });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'closed',
                detail: 'Incident closed and marked resolved after second attempt.',
              });

              ctx.incident.notifications = [
                createNotification(
                  `${ctx.incident.id}-wa`,
                  'whatsapp',
                  'Notice: automated repair action was performed and verified.',
                  ctx.nowSec,
                  ctx.isOffline
                ),
                createNotification(
                  `${ctx.incident.id}-em`,
                  'email',
                  'Notice: automated repair action was performed and verified.',
                  ctx.nowSec,
                  ctx.isOffline
                ),
              ];
            },
          },
        ],
      };
    }

    case 'S3': {
      return {
        id: 'S3',
        fault_type: 'unknown',
        durationMs: 35000,
        steps: [
          // Step 1: 0s - Incident open with memory climb
          {
            offsetMs: 0,
            execute: (ctx) => {
              ctx.incident.opened_at = ctx.nowSec;
              ctx.overview.health = 'incident';
              ctx.overview.open_incident_id = ctx.incident.id;
              pushSample(ctx, { ram_pct: 88, anomaly_score: 0.58, during_incident: true });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'opened',
                detail: 'Abnormal system telemetry detected. Incident opened.',
              });
            },
          },
          // Step 2: 5s - Planning with llm_running: true
          {
            offsetMs: 5000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'planning', ctx.nowSec);
              pushSample(ctx, { ram_pct: 92, anomaly_score: 0.64, llm_running: true });
              ctx.incident.plans.push({
                operation: 'restart_application',
                target: 'shopapp.service',
                parameters: { timeout_sec: '30' },
                fault_type: 'unknown',
                source: 'llm',
                attempt: 1,
              });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'planned',
                detail: 'Fix plan synthesized using local reasoning engine.',
              });
            },
          },
          // Step 3: 14s - Verifying (llm_running: false)
          {
            offsetMs: 14000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'verifying', ctx.nowSec);
              pushSample(ctx, { ram_pct: 92, anomaly_score: 0.64, llm_running: false });
              const checks: CheckResult[] = CHECK_ORDER.map((id) => ({
                check_name: id,
                status: 'PASS',
                reason_code: 'OK',
                detail: 'Plan verified against safety boundaries.',
                evidence_used: ['policy.actions'],
              }));

              ctx.incident.decisions.push({
                verdict: 'APPROVE',
                results: checks,
                policy_version: '1',
                decided_at: ctx.nowSec,
              });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'decided',
                detail: 'Verifier approved synthesized plan.',
              });
            },
          },
          // Step 4: 20s - Executing
          {
            offsetMs: 20000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'executing', ctx.nowSec);
              pushSample(ctx, { ram_pct: 92, anomaly_score: 0.64 });
              ctx.incident.execution = {
                started_at: ctx.nowSec,
                finished_at: ctx.nowSec + 10,
                outcome: 'fixed',
                before: {
                  timestamp: ctx.nowSec - 2,
                  cpu_pct: 35,
                  ram_pct: 92,
                  disk_pct: 64,
                  disk_growth_pct_per_min: 0.05,
                  net_kbps: 120,
                  during_incident: true,
                  llm_running: false,
                },
                after: {
                  timestamp: ctx.nowSec + 10,
                  cpu_pct: 18,
                  ram_pct: 45,
                  disk_pct: 64,
                  disk_growth_pct_per_min: 0.01,
                  net_kbps: 110,
                  during_incident: false,
                  llm_running: false,
                },
                rolled_back: false,
              };
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'executing',
                detail: 'Restarting application process.',
              });
            },
          },
          // Step 5: 30s - Resolved
          {
            offsetMs: 30000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'resolved', ctx.nowSec);
              ctx.overview.health = 'healthy';
              ctx.overview.open_incident_id = null;
              ctx.incident.explanation =
                'Background application processes were restarted to restore balance.';
              pushSample(ctx, { ram_pct: 45, anomaly_score: 0.1, during_incident: false });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'closed',
                detail: 'Incident closed and marked resolved.',
              });

              ctx.incident.notifications = [
                createNotification(
                  `${ctx.incident.id}-wa`,
                  'whatsapp',
                  'Notice: automated repair action was performed and verified.',
                  ctx.nowSec,
                  ctx.isOffline
                ),
                createNotification(
                  `${ctx.incident.id}-em`,
                  'email',
                  'Notice: automated repair action was performed and verified.',
                  ctx.nowSec,
                  ctx.isOffline
                ),
              ];
            },
          },
        ],
      };
    }

    case 'S4': {
      return {
        id: 'S4',
        fault_type: 'service_down',
        durationMs: 30000,
        steps: [
          // Step 1: 0s - Incident open
          {
            offsetMs: 0,
            execute: (ctx) => {
              ctx.incident.opened_at = ctx.nowSec;
              ctx.overview.health = 'incident';
              ctx.overview.open_incident_id = ctx.incident.id;
              pushSample(ctx, { cpu_pct: 5, anomaly_score: 0.55, during_incident: true });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'opened',
                detail: 'Service stopped responding. Incident opened.',
              });
            },
          },
          // Step 2: 5s - Planning
          {
            offsetMs: 5000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'planning', ctx.nowSec);
              pushSample(ctx, { cpu_pct: 5, anomaly_score: 0.55 });
              ctx.incident.plans.push({
                operation: 'restart_service',
                target: 'postgresql.service',
                parameters: { restart_mode: 'safe' },
                fault_type: 'service_down',
                source: 'rule',
                attempt: 1,
              });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'planned',
                detail: 'Service restart plan generated.',
              });
            },
          },
          // Step 3: 12s - Verifying (DEFER on check 5 RISK_UNKNOWN)
          {
            offsetMs: 12000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'verifying', ctx.nowSec);
              pushSample(ctx, { cpu_pct: 5, anomaly_score: 0.55 });
              const checks: CheckResult[] = [
                {
                  check_name: 'well_formed',
                  status: 'PASS',
                  reason_code: 'OK',
                  detail: 'Plan format is valid and structured correctly.',
                  evidence_used: ['plan.operation'],
                },
                {
                  check_name: 'problem_is_real',
                  status: 'PASS',
                  reason_code: 'OK',
                  detail: 'Sensor telemetry confirms service is not running.',
                  evidence_used: ['telemetry.service_state'],
                },
                {
                  check_name: 'action_fits_fault',
                  status: 'PASS',
                  reason_code: 'OK',
                  detail: 'Action restart service fits service stoppage.',
                  evidence_used: ['policy.actions'],
                },
                {
                  check_name: 'target_allowed',
                  status: 'PASS',
                  reason_code: 'OK',
                  detail: 'Target service is within allowed service list.',
                  evidence_used: ['policy.scope_roots'],
                },
                {
                  check_name: 'risk_is_low',
                  status: 'UNKNOWN',
                  reason_code: 'RISK_UNKNOWN',
                  detail: 'Risk rating could not be determined because service state is unreadable.',
                  evidence_used: [],
                },
                {
                  check_name: 'can_be_undone',
                  status: 'PASS',
                  reason_code: 'OK',
                  detail: 'Recovery procedure is available if needed.',
                  evidence_used: ['policy.recovery_step'],
                },
              ];

              ctx.incident.decisions.push({
                verdict: 'DEFER',
                results: checks,
                policy_version: '1',
                decided_at: ctx.nowSec,
              });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'decided',
                detail: 'Verifier deferred action due to indeterminate risk rating.',
              });
            },
          },
          // Step 4: 20s - Deferred
          {
            offsetMs: 20000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'deferred', ctx.nowSec);
              ctx.overview.health = 'attention';
              ctx.overview.open_incident_id = null;
              ctx.incident.explanation =
                'Automated repair was deferred because the risk level was undetermined.';
              pushSample(ctx, { cpu_pct: 5, anomaly_score: 0.55 });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'closed',
                detail: 'Incident marked deferred for human review.',
              });

              ctx.incident.notifications = [
                createNotification(
                  `${ctx.incident.id}-wa`,
                  'whatsapp',
                  'Attention needed: an automated action was deferred for owner review.',
                  ctx.nowSec,
                  ctx.isOffline
                ),
                createNotification(
                  `${ctx.incident.id}-em`,
                  'email',
                  'Attention needed: an automated action was deferred for owner review.',
                  ctx.nowSec,
                  ctx.isOffline
                ),
              ];
            },
          },
        ],
      };
    }

    case 'S5': {
      return {
        id: 'S5',
        fault_type: 'memory_leak',
        durationMs: 35000,
        steps: [
          // Step 1: 0s - Incident open
          {
            offsetMs: 0,
            execute: (ctx) => {
              ctx.incident.opened_at = ctx.nowSec;
              ctx.overview.health = 'incident';
              ctx.overview.open_incident_id = ctx.incident.id;
              pushSample(ctx, { ram_pct: 95, anomaly_score: 0.65, during_incident: true });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'opened',
                detail: 'Memory consumption reached critical threshold. Incident opened.',
              });
            },
          },
          // Step 2: 5s - Planning
          {
            offsetMs: 5000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'planning', ctx.nowSec);
              pushSample(ctx, { ram_pct: 95, anomaly_score: 0.65 });
              ctx.incident.plans.push({
                operation: 'restart_application',
                target: 'shopapp.service',
                parameters: { timeout_sec: '30' },
                fault_type: 'memory_leak',
                source: 'rule',
                attempt: 1,
              });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'planned',
                detail: 'Application restart plan created.',
              });
            },
          },
          // Step 3: 12s - Verifying (APPROVE)
          {
            offsetMs: 12000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'verifying', ctx.nowSec);
              pushSample(ctx, { ram_pct: 95, anomaly_score: 0.65 });
              const checks: CheckResult[] = CHECK_ORDER.map((id) => ({
                check_name: id,
                status: 'PASS',
                reason_code: 'OK',
                detail: 'Check passed safety criteria for restart.',
                evidence_used: ['policy.actions'],
              }));

              ctx.incident.decisions.push({
                verdict: 'APPROVE',
                results: checks,
                policy_version: '1',
                decided_at: ctx.nowSec,
              });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'decided',
                detail: 'Verifier approved repair action.',
              });
            },
          },
          // Step 4: 18s - Executing
          {
            offsetMs: 18000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'executing', ctx.nowSec);
              pushSample(ctx, { ram_pct: 95, anomaly_score: 0.65 });
              ctx.incident.execution = {
                started_at: ctx.nowSec,
                finished_at: ctx.nowSec + 8,
                outcome: 'failed_rolled_back',
                before: {
                  timestamp: ctx.nowSec - 2,
                  cpu_pct: 42,
                  ram_pct: 95,
                  disk_pct: 64,
                  disk_growth_pct_per_min: 0.05,
                  net_kbps: 120,
                  during_incident: true,
                  llm_running: false,
                },
                after: {
                  timestamp: ctx.nowSec + 8,
                  cpu_pct: 40,
                  ram_pct: 94, // Memory not cleared!
                  disk_pct: 64,
                  disk_growth_pct_per_min: 0.05,
                  net_kbps: 110,
                  during_incident: true,
                  llm_running: false,
                },
                rolled_back: true,
              };
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'executing',
                detail: 'Restarting application process.',
              });
            },
          },
          // Step 5: 28s - Rolled back
          {
            offsetMs: 28000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'rolled_back', ctx.nowSec);
              ctx.overview.health = 'attention';
              ctx.overview.open_incident_id = null;
              ctx.incident.explanation =
                'The application restart was rolled back after memory usage remained high.';
              pushSample(ctx, { ram_pct: 94, anomaly_score: 0.62 });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'closed',
                detail: 'Repair rolled back. Incident marked rolled back.',
              });

              ctx.incident.notifications = [
                createNotification(
                  `${ctx.incident.id}-wa`,
                  'whatsapp',
                  'Attention needed: an automated action was deferred for owner review.',
                  ctx.nowSec,
                  ctx.isOffline
                ),
                createNotification(
                  `${ctx.incident.id}-em`,
                  'email',
                  'Attention needed: an automated action was deferred for owner review.',
                  ctx.nowSec,
                  ctx.isOffline
                ),
              ];
            },
          },
        ],
      };
    }

    case 'S6': {
      return {
        id: 'S6',
        fault_type: 'disk_temp_files',
        durationMs: 25000,
        steps: [
          // Step 1: 0s - Temporary spike above lower threshold (0.3) but below upper (0.7)
          {
            offsetMs: 0,
            execute: (ctx) => {
              ctx.incident.opened_at = ctx.nowSec;
              ctx.overview.health = 'incident';
              ctx.overview.open_incident_id = ctx.incident.id;
              pushSample(ctx, { anomaly_score: 0.45, during_incident: true });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'opened',
                detail: 'Transient anomaly detected above lower threshold. Incident opened.',
              });
            },
          },
          // Step 2: 12s - Telemetry returns to normal
          {
            offsetMs: 12000,
            execute: (ctx) => {
              pushSample(ctx, { anomaly_score: 0.22, during_incident: false });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'normalizing',
                detail: 'Telemetry readings returned below trigger threshold.',
              });
            },
          },
          // Step 3: 20s - Cleared (no plan, no execution, no notification)
          {
            offsetMs: 20000,
            execute: (ctx) => {
              transitionStatus(ctx.incident, 'cleared', ctx.nowSec);
              ctx.overview.health = 'healthy';
              ctx.overview.open_incident_id = null;
              ctx.incident.explanation =
                'System sensor readings returned to normal levels without intervention.';
              pushSample(ctx, { anomaly_score: 0.12, during_incident: false });
              ctx.incident.audit.push({
                at: ctx.nowSec,
                event: 'cleared',
                detail: 'Incident cleared without requiring automated repair.',
              });
            },
          },
        ],
      };
    }
  }
}
