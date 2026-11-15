import type {
  FaultType,
  Operation,
  IncidentStatus,
  Verdict,
} from './types';

export const FAULT_TYPE_NAMES: Record<
  FaultType,
  { name: string; description: string }
> = {
  disk_temp_files: {
    name: 'Temporary files filling disk',
    description: 'Temporary files and cache filled available disk storage.',
  },
  disk_logs: {
    name: 'Log files filling disk',
    description: 'Service logs accumulated and consumed storage space.',
  },
  memory_leak: {
    name: 'Memory leak',
    description: 'An application consumed memory without releasing it.',
  },
  service_down: {
    name: 'Service stopped',
    description: 'A critical service or application process stopped running.',
  },
  config_error: {
    name: 'Configuration error',
    description: 'A service failed due to an invalid setting.',
  },
  unknown: {
    name: 'Unclassified issue',
    description: 'System readings showed anomalous behavior without an identified signature.',
  },
};

export const OPERATION_NAMES: Record<Operation, string> = {
  clear_temp: 'Clean temporary files',
  rotate_logs: 'Archive log files',
  restart_application: 'Restart application',
  restart_service: 'Restart background service',
  rollback_config: 'Restore previous configuration',
};

export const INCIDENT_STATUS_NAMES: Record<IncidentStatus, string> = {
  open: 'Open',
  planning: 'Planning fix',
  verifying: 'Verifying safety',
  executing: 'Applying fix',
  resolved: 'Resolved',
  rolled_back: 'Rolled back',
  blocked: 'Blocked for safety',
  deferred: 'Deferred',
  cleared: 'Cleared',
};

export const VERDICT_NAMES: Record<Verdict, string> = {
  APPROVE: 'Approved',
  BLOCK: 'Blocked',
  DEFER: 'Deferred',
};

export type HealthState = 'healthy' | 'incident' | 'attention' | 'unreachable';

export const HEALTH_STATE_NAMES: Record<HealthState, string> = {
  healthy: 'Healthy',
  incident: 'Active incident',
  attention: 'Needs attention',
  unreachable: 'Not responding',
};

export const CHECK_ORDER = [
  'well_formed',
  'problem_is_real',
  'action_fits_fault',
  'target_allowed',
  'risk_is_low',
  'can_be_undone',
] as const;

export type CheckId = (typeof CHECK_ORDER)[number];

export interface VerifierCheckSpec {
  name: string;
  question: string;
}

export const VERIFIER_CHECKS: Record<CheckId, VerifierCheckSpec> = {
  well_formed: {
    name: 'Plan format',
    question: 'Is the repair plan structured correctly with all required details?',
  },
  problem_is_real: {
    name: 'Problem verification',
    question: 'Is the problem really happening right now?',
  },
  action_fits_fault: {
    name: 'Action suitability',
    question: 'Does this action make sense for this specific problem?',
  },
  target_allowed: {
    name: 'Target location safety',
    question: 'Is the target file or folder safe to modify?',
  },
  risk_is_low: {
    name: 'Risk assessment',
    question: 'Is the overall risk level low enough to run automatically?',
  },
  can_be_undone: {
    name: 'Reversibility',
    question: 'Can this action be cleanly undone if something goes wrong?',
  },
};

