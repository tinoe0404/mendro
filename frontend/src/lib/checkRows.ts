import { CHECK_ORDER, VERIFIER_CHECKS, type CheckId } from './names';
import type { Decision, CheckResult, IncidentStatus, ReasonCode } from './types';
import { CHECK_STATUS_WORDS, getCheckAnswer } from './verifierText';

export type CheckRowStatus = 'PASS' | 'FAIL' | 'UNKNOWN' | 'NOT_RUN' | 'pending';

export interface CheckRow {
  id: CheckId;
  name: string;
  question: string;
  status: CheckRowStatus;
  statusWord: string;
  answer: string;
  reasonCode?: ReasonCode;
  detail?: string;
  evidenceKeys: string[];
  isPending: boolean;
  isPendingFirst?: boolean;
}

export function buildCheckRows(
  decision: Decision | null,
  incidentStatus: IncidentStatus
): CheckRow[] {
  const isVerifying = incidentStatus === 'verifying';
  const resultMap = new Map<string, CheckResult>();

  if (decision && decision.results) {
    for (const r of decision.results) {
      resultMap.set(r.check_name, r);
    }
  }

  let firstPendingFound = false;

  return CHECK_ORDER.map((id) => {
    const spec = VERIFIER_CHECKS[id];
    const result = resultMap.get(id);

    if (result) {
      return {
        id,
        name: spec?.name ?? id,
        question: spec?.question ?? '',
        status: result.status,
        statusWord: CHECK_STATUS_WORDS[result.status] || result.status,
        answer: getCheckAnswer(result),
        reasonCode: result.reason_code,
        detail: result.detail,
        evidenceKeys: result.evidence_used || [],
        isPending: false,
      };
    }

    // Missing check
    if (isVerifying) {
      const isFirst = !firstPendingFound;
      firstPendingFound = true;
      return {
        id,
        name: spec?.name ?? id,
        question: spec?.question ?? '',
        status: 'pending',
        statusWord: isFirst ? 'Checking…' : 'Waiting',
        answer: isFirst ? 'Checking this rule now…' : 'Waiting for earlier checks.',
        evidenceKeys: [],
        isPending: true,
        isPendingFirst: isFirst,
      };
    }

    // Missing check when not verifying -> NOT_RUN
    return {
      id,
      name: spec?.name ?? id,
      question: spec?.question ?? '',
      status: 'NOT_RUN',
      statusWord: CHECK_STATUS_WORDS.NOT_RUN,
      answer: 'Not run because an earlier check failed.',
      evidenceKeys: [],
      isPending: false,
    };
  });
}
