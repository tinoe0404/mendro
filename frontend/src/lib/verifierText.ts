import type { CheckStatus, Decision, CheckResult } from './types';
import type { CheckId } from './names';
import { getReasonCodeDescription } from './reasonCodes';

export const CHECK_STATUS_WORDS: Record<CheckStatus, string> = {
  PASS: 'Passed',
  FAIL: 'Failed',
  UNKNOWN: 'Could not confirm',
  NOT_RUN: 'Not run',
};

export const CHECK_PASS_SENTENCES: Record<CheckId, string> = {
  well_formed: 'The plan is complete and valid.',
  problem_is_real: 'The problem is really happening right now.',
  action_fits_fault: 'This action is allowed for this kind of problem.',
  target_allowed: 'The target is inside the area Mendro may change.',
  risk_is_low: 'The risk is low enough to run automatically.',
  can_be_undone: 'Mendro can put things back if the fix fails.',
};

export const EMPTY_VERDICT_TEXT = 'No safety checks were needed because no fix was proposed.';

export const TRUST_NOTE =
  "These checks read the computer's current state themselves. They do not rely on what the planner saw.";

export function getCheckAnswer(check: CheckResult): string {
  if (check.status === 'PASS') {
    return CHECK_PASS_SENTENCES[check.check_name as CheckId] || 'Check passed.';
  }
  if (check.status === 'NOT_RUN') {
    return 'Not run because an earlier check failed.';
  }
  // FAIL or UNKNOWN
  return getReasonCodeDescription(check.reason_code).owner;
}

export function getFailCount(decision: Decision): number {
  return decision.results.filter((r) => r.status === 'FAIL').length;
}

export function getVerdictSentence(decision: Decision): string {
  if (decision.verdict === 'APPROVE') {
    return "Mendro checked this plan against the computer's current state and found it safe to run.";
  }
  if (decision.verdict === 'BLOCK') {
    const failCount = getFailCount(decision);
    const countStr = failCount === 1 ? '1 of 6 checks failed' : `${failCount} of 6 checks failed`;
    return `Stopped. ${countStr}, so Mendro did not run this plan.`;
  }
  if (decision.verdict === 'DEFER') {
    return 'Held. Mendro could not confirm every check, so it ran nothing.';
  }
  return '';
}
