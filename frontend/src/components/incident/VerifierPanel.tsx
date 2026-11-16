import React from 'react';
import {
  Check,
  CheckCircle2,
  X,
  XCircle,
  HelpCircle,
  Minus,
  Clock,
  Loader2,
} from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { StatusPill, type StatusPillState } from '@/components/ui/StatusPill';
import { Disclosure } from '@/components/ui/Disclosure';
import { formatExact } from '@/lib/format';
import { getReasonCodeDescription } from '@/lib/reasonCodes';
import { getEvidenceLabel } from '@/lib/evidenceNames';
import { buildCheckRows, type CheckRow, type CheckRowStatus } from '@/lib/checkRows';
import {
  getVerdictSentence,
  EMPTY_VERDICT_TEXT,
  TRUST_NOTE,
} from '@/lib/verifierText';
import type { Incident, Decision, FixPlan } from '@/lib/types';

export interface VerifierPanelProps {
  incident: Incident;
  attempt?: number;
  className?: string;
}

function getPillState(status: CheckRowStatus, isPendingFirst?: boolean): StatusPillState {
  switch (status) {
    case 'PASS':
      return 'approve';
    case 'FAIL':
      return 'block';
    case 'UNKNOWN':
      return 'defer';
    case 'NOT_RUN':
      return 'not-run';
    case 'pending':
      return isPendingFirst ? 'in-progress' : 'not-run';
  }
}

function getBorderClass(status: CheckRowStatus): string {
  switch (status) {
    case 'PASS':
      return 'border border-border border-l-[3px] border-l-blue-300 border-blue-300';
    case 'FAIL':
      return 'border border-border border-l-[3px] border-l-fg border-fg';
    case 'UNKNOWN':
      return 'border border-border border-l-[3px] border-dashed border-l-fg border-fg';
    case 'NOT_RUN':
    case 'pending':
    default:
      return 'border border-border border-l-[3px] border-l-transparent';
  }
}

function renderStatusIcon(status: CheckRowStatus, isPendingFirst?: boolean) {
  switch (status) {
    case 'PASS':
      return <Check className="w-4 h-4 text-fg shrink-0" strokeWidth={2} aria-hidden="true" />;
    case 'FAIL':
      return <X className="w-4 h-4 text-fg shrink-0" strokeWidth={2} aria-hidden="true" />;
    case 'UNKNOWN':
      return <HelpCircle className="w-4 h-4 text-fg shrink-0" strokeWidth={1.5} aria-hidden="true" />;
    case 'pending':
      if (isPendingFirst) {
        return (
          <Loader2
            className="w-4 h-4 text-fg shrink-0 animate-spin motion-reduce:animate-none"
            strokeWidth={1.5}
            aria-hidden="true"
          />
        );
      }
      return <Clock className="w-4 h-4 text-muted shrink-0" strokeWidth={1.5} aria-hidden="true" />;
    case 'NOT_RUN':
    default:
      return <Minus className="w-4 h-4 text-muted shrink-0" strokeWidth={1.5} aria-hidden="true" />;
  }
}

export const VerifierPanel: React.FC<VerifierPanelProps> = ({
  incident,
  attempt,
  className = '',
}) => {
  const plans = incident.plans || [];
  const selectedAttempt = attempt || (plans.length > 0 ? plans[plans.length - 1].attempt : 1);
  const planIndex = plans.findIndex((p) => p.attempt === selectedAttempt);
  const decision: Decision | null =
    planIndex >= 0 ? incident.decisions?.[planIndex] ?? null : incident.decisions?.[0] ?? null;

  const hasPlans = plans.length > 0;
  const rows = buildCheckRows(decision, incident.status);

  const passCount = rows.filter((r) => r.status === 'PASS').length;
  const failCount = rows.filter((r) => r.status === 'FAIL').length;
  const unknownCount = rows.filter((r) => r.status === 'UNKNOWN').length;

  const policyVersion = decision?.policy_version || '1';
  const decidedAt = decision?.decided_at || null;

  return (
    <Card className={className}>
      {/* Heading */}
      <div className="mb-6">
        <h3 className="text-section font-semibold text-fg tracking-[-0.01em]">
          Safety checks
        </h3>
        <p className="text-body text-muted mt-1">
          Mendro runs six safety checks against the computer&apos;s state before running any action.
        </p>
      </div>

      {!hasPlans && !decision ? (
        <div className="py-8 text-center text-body text-muted border border-dashed border-border rounded-card">
          {EMPTY_VERDICT_TEXT}
        </div>
      ) : (
        <>
          {/* Verdict Banner */}
          {decision && (
            <div
              data-testid="verdict-banner"
              role="status"
              aria-live="polite"
              className={
                decision.verdict === 'BLOCK'
                  ? 'bg-fg text-bg rounded-card p-5 mb-6 flex items-start gap-3.5 shadow-none'
                  : decision.verdict === 'APPROVE'
                  ? 'bg-blue-100 border border-blue-300 rounded-card p-5 mb-6 flex items-start gap-3.5'
                  : 'bg-surface text-fg border-[1.5px] border-border rounded-card p-5 mb-6 flex items-start gap-3.5'
              }
            >
              {decision.verdict === 'BLOCK' ? (
                <XCircle className="w-6 h-6 text-bg shrink-0 mt-0.5" strokeWidth={2} aria-hidden="true" />
              ) : decision.verdict === 'APPROVE' ? (
                <CheckCircle2 className="w-5 h-5 text-fg shrink-0 mt-0.5" strokeWidth={2} aria-hidden="true" />
              ) : (
                <Clock className="w-5 h-5 text-fg shrink-0 mt-0.5" strokeWidth={1.5} aria-hidden="true" />
              )}
              <div className="space-y-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span
                    className={
                      decision.verdict === 'BLOCK'
                        ? 'text-section font-semibold text-bg tracking-[-0.01em]'
                        : 'font-semibold text-fg text-body'
                    }
                  >
                    {decision.verdict === 'BLOCK'
                      ? 'Stopped'
                      : decision.verdict === 'APPROVE'
                      ? 'Approved'
                      : 'Held'}
                  </span>
                  <span
                    className={
                      decision.verdict === 'BLOCK'
                        ? 'text-caption text-bg opacity-80'
                        : 'text-caption text-muted'
                    }
                  >
                    {decision.verdict === 'BLOCK'
                      ? `· ${failCount} failed, ${passCount} passed`
                      : decision.verdict === 'APPROVE'
                      ? `· ${passCount} of 6 checks passed`
                      : `· ${unknownCount} could not be confirmed`}
                  </span>
                </div>
                <p
                  className={
                    decision.verdict === 'BLOCK'
                      ? 'text-body text-bg opacity-95'
                      : 'text-body text-fg'
                  }
                >
                  {getVerdictSentence(decision)}
                </p>
              </div>
            </div>
          )}

          {!decision && incident.status === 'verifying' && (
            <div
              data-testid="verdict-banner"
              role="status"
              aria-live="polite"
              className="bg-surface border border-border rounded-card p-4 mb-6 flex items-center gap-3"
            >
              <Loader2
                className="w-5 h-5 text-fg shrink-0 animate-spin motion-reduce:animate-none"
                strokeWidth={1.5}
                aria-hidden="true"
              />
              <div>
                <span className="font-medium text-fg text-body">Checking safety rules…</span>
                <p className="text-caption text-muted">
                  Mendro is inspecting the computer&apos;s state before approving the plan.
                </p>
              </div>
            </div>
          )}

          {/* Six Check Rows */}
          <ol aria-label="Safety check results" className="space-y-4 mb-6">
            {rows.map((row) => {
              const borderClass = getBorderClass(row.status);
              const pillState = getPillState(row.status, row.isPendingFirst);
              const shouldShowDisclosure =
                row.status !== 'NOT_RUN' &&
                row.status !== 'pending' &&
                (row.evidenceKeys.length > 0 || row.reasonCode || row.detail);

              return (
                <li
                  key={row.id}
                  data-testid={`check-row-${row.id}`}
                  className={`bg-surface rounded-card p-4 transition-colors ${borderClass}`}
                >
                  <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                    <div className="flex items-start gap-2.5 min-w-0">
                      <div className="mt-0.5 shrink-0">{renderStatusIcon(row.status, row.isPendingFirst)}</div>
                      <div className="space-y-0.5">
                        <h4 className="text-body font-medium text-fg">{row.name}</h4>
                        <p className="text-caption text-muted">{row.question}</p>
                      </div>
                    </div>
                    <div className="shrink-0 self-start sm:self-auto pl-6 sm:pl-0">
                      <StatusPill state={pillState} label={row.statusWord} role="presentation" />
                    </div>
                  </div>

                  <p className="text-body text-fg mt-3 pl-6">{row.answer}</p>

                  {shouldShowDisclosure && (
                    <div className="mt-3 pl-6 border-t border-border pt-2">
                      <Disclosure
                        title="What Mendro looked at"
                        defaultOpen={row.status === 'FAIL' || row.status === 'UNKNOWN'}
                      >
                        <div className="space-y-2.5 pt-1 pb-1">
                          {row.evidenceKeys.length > 0 && (
                            <div>
                              <span className="text-caption text-muted font-medium block mb-1">
                                Evidence checked
                              </span>
                              <ul className="list-disc list-inside text-caption text-fg space-y-0.5">
                                {row.evidenceKeys.map((key) => {
                                  const { label, isFallback } = getEvidenceLabel(key);
                                  return (
                                    <li key={key}>
                                      {isFallback ? (
                                        <span className="font-mono text-caption text-muted">{key}</span>
                                      ) : (
                                        <span>
                                          {label}{' '}
                                          <span className="font-mono text-caption text-muted">({key})</span>
                                        </span>
                                      )}
                                    </li>
                                  );
                                })}
                              </ul>
                            </div>
                          )}

                          {row.reasonCode && (
                            <div>
                              <span className="text-caption text-muted font-medium block mb-0.5">
                                Technical rule
                              </span>
                              <p className="text-caption font-mono text-muted">
                                {getReasonCodeDescription(row.reasonCode).technical}
                              </p>
                            </div>
                          )}

                          {row.detail && (
                            <div>
                              <span className="text-caption text-muted font-medium block mb-0.5">
                                System observation
                              </span>
                              <p className="text-caption text-muted">{row.detail}</p>
                            </div>
                          )}
                        </div>
                      </Disclosure>
                    </div>
                  )}
                </li>
              );
            })}
          </ol>

          {/* Footer */}
          <div className="pt-4 border-t border-border space-y-3">
            <Disclosure title="Why you can trust this" className="text-muted hover:text-fg">
              <p className="text-body text-muted pt-1 pb-1">{TRUST_NOTE}</p>
            </Disclosure>
            <div className="flex flex-wrap items-center justify-between gap-2 text-caption text-muted font-mono pt-1">
              <span>Policy v{policyVersion}</span>
              {decidedAt && <span>Checked at {formatExact(decidedAt)}</span>}
            </div>
          </div>
        </>
      )}
    </Card>
  );
};
