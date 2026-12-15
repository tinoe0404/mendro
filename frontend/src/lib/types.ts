/**
 * Mendro Frontend Type Definitions.
 * Strictly mirrors section 6.1 of docs/FRONTEND_SPEC.md.
 * Timestamps are POSIX seconds (number).
 */

export const OPERATIONS = [
  'clear_temp',
  'rotate_logs',
  'restart_application',
  'restart_service',
  'rollback_config',
] as const;
export type Operation = (typeof OPERATIONS)[number];

export const FAULT_TYPES = [
  'disk_temp_files',
  'disk_logs',
  'memory_leak',
  'service_down',
  'config_error',
  'unknown',
] as const;
export type FaultType = (typeof FAULT_TYPES)[number];

export const CHECK_STATUSES = ['PASS', 'FAIL', 'UNKNOWN', 'NOT_RUN'] as const;
export type CheckStatus = (typeof CHECK_STATUSES)[number];

export const VERDICTS = ['APPROVE', 'BLOCK', 'DEFER'] as const;
export type Verdict = (typeof VERDICTS)[number];

export const RISKS = ['low', 'medium', 'high'] as const;
export type Risk = (typeof RISKS)[number];

export const PLAN_SOURCES = ['rule', 'llm', 'replay', 'mutation'] as const;
export type PlanSource = (typeof PLAN_SOURCES)[number];

export const REASON_CODES = [
  'OK',
  'SCHEMA_INVALID',
  'PROBLEM_NOT_PRESENT',
  'EVIDENCE_MISSING',
  'ACTION_NOT_ALLOWED_FOR_FAULT',
  'TARGET_PROTECTED',
  'TARGET_OUT_OF_SCOPE',
  'TARGET_UNRESOLVED',
  'RISK_TOO_HIGH',
  'RISK_UNKNOWN',
  'NO_RECOVERY',
  'RECOVERY_UNVERIFIED',
  'VERIFIER_ERROR',
  'VERIFIER_TIMEOUT',
  'APPROVAL_EXPIRED',
  'APPROVAL_TAMPERED',
  'TARGET_CHANGED',
  'RESOURCES_INSUFFICIENT',
] as const;
export type ReasonCode = (typeof REASON_CODES)[number];

export const INCIDENT_STATUSES = [
  'open',
  'planning',
  'verifying',
  'executing',
  'resolved',
  'rolled_back',
  'blocked',
  'deferred',
  'cleared',
] as const;
export type IncidentStatus = (typeof INCIDENT_STATUSES)[number];

export const SCENARIO_IDS = ['S1', 'S2', 'S3', 'S4', 'S5', 'S6', 'S7'] as const;
export type ScenarioId = (typeof SCENARIO_IDS)[number];

export interface Sample {
  timestamp: number;
  cpu_pct: number;
  ram_pct: number;
  disk_pct: number;
  disk_growth_pct_per_min: number;
  net_kbps: number;
  during_incident: boolean;
  llm_running: boolean;
}

export interface ScoredSample extends Sample {
  anomaly_score: number;
}

export interface FixPlan {
  operation: Operation;
  target: string;
  parameters: Record<string, string>;
  fault_type: FaultType;
  source: PlanSource;
  attempt: number;
}

export interface CheckResult {
  check_name: string;
  status: CheckStatus;
  reason_code: ReasonCode;
  detail: string;
  evidence_used: string[];
}

export interface Decision {
  verdict: Verdict;
  results: CheckResult[];
  policy_version: string;
  decided_at: number;
}

export interface Execution {
  started_at: number;
  finished_at: number;
  outcome: 'fixed' | 'failed_rolled_back' | 'not_run';
  before: Sample;
  after: Sample | null;
  rolled_back: boolean;
}

export interface Notification {
  id: string;
  channel: 'whatsapp' | 'email';
  status: 'queued' | 'sent' | 'failed';
  attempts: number;
  next_retry_at: number | null;
  message: string;
  created_at: number;
  sent_at: number | null;
}

export interface AuditEntry {
  at: number;
  event: string;
  detail: string;
}

export interface Incident {
  id: string;
  fault_type: FaultType;
  status: IncidentStatus;
  opened_at: number;
  closed_at: number | null;
  plans: FixPlan[];
  decisions: Decision[];
  execution: Execution | null;
  explanation: string | null;
  notifications: Notification[];
  audit: AuditEntry[];
}

export interface Overview {
  machine_name: string;
  health: 'healthy' | 'incident' | 'attention';
  connectivity: 'online' | 'offline';
  queued_alerts: number;
  latest: ScoredSample;
  series: ScoredSample[];
  thresholds: {
    lower: number;
    upper: number;
  };
  open_incident_id: string | null;
  policy_version: string;
}

export interface ActionSpecView {
  operation: Operation;
  allowed_faults: FaultType[];
  base_risk: Risk;
  scope_roots: string[];
  recovery_step: string;
}

export interface Settings {
  thresholds: {
    disk_pct: number;
    ram_pct: number;
    cpu_pct: number;
    disk_growth_pct_per_min: number;
  };
  channels: {
    whatsapp: {
      enabled: boolean;
      recipient: string;
    };
    email: {
      enabled: boolean;
      recipient: string;
    };
  };
  demo_mode: boolean;
  policy: {
    version: string;
    actions: ActionSpecView[];
    protected_targets: string[];
  };
}

// Remote view only
export type Role = 'owner' | 'admin';

export interface Account {
  id: string;
  name: string;
  role: Role;
  customer_id: string | null;
}

export interface MachineStatus {
  id: string;
  name: string;
  health: 'healthy' | 'incident' | 'attention' | 'unreachable';
  last_seen: number;
  open_incidents: number;
  customer_id: string;
  customer_name: string;
}

export interface RemoteIncidentSummary {
  id: string;
  machine_id: string;
  fault_type: FaultType;
  operation: Operation | null;
  verdict: Verdict | null;
  outcome: 'fixed' | 'rolled_back' | 'blocked' | 'deferred' | 'cleared';
  opened_at: number;
  closed_at: number | null;
}

export interface IncidentCount {
  week_start: string;
  fault_type: FaultType;
  count: number;
  customer_id: string;
  machine_id: string;
}

