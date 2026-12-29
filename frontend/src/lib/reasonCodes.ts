import type { ReasonCode } from './types';

export interface ReasonCodeDescription {
  owner: string;
  technical: string;
}

export const REASON_CODE_DESCRIPTIONS: Record<ReasonCode, ReasonCodeDescription> = {
  OK: {
    owner: 'Everything checked out safely, and the fix was approved.',
    technical: 'All verifier checks passed within policy boundaries.',
  },
  SCHEMA_INVALID: {
    owner: 'Mendro did not run this fix because the proposed plan was incomplete.',
    technical: 'Plan validation failed schema or parameter structure checks.',
  },
  PROBLEM_NOT_PRESENT: {
    owner: 'Mendro did not run this fix because the problem was no longer detected.',
    technical: 'Current system telemetry shows metric values inside normal thresholds.',
  },
  EVIDENCE_MISSING: {
    owner: 'Mendro did not run this fix because system readings were incomplete.',
    technical: 'Required telemetry readings and system state could not be gathered.',
  },
  ACTION_NOT_ALLOWED_FOR_FAULT: {
    owner: 'Mendro did not run this fix because this action is not allowed for this problem.',
    technical: 'Operation is not mapped to the detected fault type in policy specification.',
  },
  TARGET_PROTECTED: {
    owner: 'Mendro did not run this fix because it would touch a protected file.',
    technical: 'Target path matches a protected path pattern in policy configuration.',
  },
  TARGET_OUT_OF_SCOPE: {
    owner: 'Mendro did not run this fix because the target location is outside permitted folders.',
    technical: 'Target path does not reside within allowed scope roots for this action.',
  },
  TARGET_UNRESOLVED: {
    owner: 'Mendro did not run this fix because the target location could not be confirmed safely.',
    technical: 'Target path validation failed due to missing directory or symbolic reference.',
  },
  RISK_TOO_HIGH: {
    owner: 'Mendro did not run this fix because the estimated risk exceeds the safety limit.',
    technical: 'Action risk level exceeds maximum allowed threshold in policy.',
  },
  RISK_UNKNOWN: {
    owner: 'Mendro did not run this fix because the safety risk could not be determined.',
    technical: 'Risk assessment returned unknown risk classification.',
  },
  NO_RECOVERY: {
    owner: 'Mendro did not run this fix because there was no way to undo the action if needed.',
    technical: 'Action specification lacks an undo or recovery procedure.',
  },
  RECOVERY_UNVERIFIED: {
    owner: 'Mendro did not run this fix because the undo step could not be confirmed.',
    technical: 'Recovery procedure verification failed pre-execution check.',
  },
  VERIFIER_ERROR: {
    owner: 'Mendro did not run this fix because an unexpected error happened during the safety check.',
    technical: 'Internal error raised during verifier check execution.',
  },
  VERIFIER_TIMEOUT: {
    owner: 'Mendro did not run this fix because the safety check took too long.',
    technical: 'Verification check execution exceeded allotted timeout window.',
  },
  APPROVAL_EXPIRED: {
    owner: 'Mendro did not run this fix because the approval expired before the fix started.',
    technical: 'Approval expiry timestamp passed before execution.',
  },
  APPROVAL_TAMPERED: {
    owner: 'Mendro did not run this fix because the plan or the safety rules changed after it was approved.',
    technical: 'Plan hash mismatch or policy version changed since the approval was issued.',
  },
  TARGET_CHANGED: {
    owner: 'Mendro did not run this fix because the target changed after it was checked.',
    technical: 'Approved resolved target no longer matches the target before execution.',
  },
  RESOURCES_INSUFFICIENT: {
    owner: 'Mendro skipped the local helper because the computer does not have enough free memory or disk space right now.',
    technical: 'Available RAM or free disk space is below the minimum threshold required to load the local LLM.',
  },
};

export function getReasonCodeDescription(code: ReasonCode): ReasonCodeDescription {
  return (
    REASON_CODE_DESCRIPTIONS[code] || {
      owner: 'Mendro stopped this fix for safety.',
      technical: `Unrecognized reason code: ${code}.`,
    }
  );
}
