import { describe, it, expect } from 'vitest';
import { MOCK_SETTINGS } from '@/data/mock';
import {
  RECOVERY_STEP_TEXT,
  OPERATION_DESCRIPTIONS,
  getRecoveryStepText,
  getOperationDescription,
  getProtectedTargetLabel,
} from '@/lib/policyText';

describe('policyText', () => {
  it('covers all five specified recovery steps with exact required wording', () => {
    expect(RECOVERY_STEP_TEXT['restore_from_quarantine']).toBe(
      'Moves the files back from quarantine.'
    );
    expect(RECOVERY_STEP_TEXT['restore_from_archive']).toBe(
      'Restores the logs from the archive.'
    );
    expect(RECOVERY_STEP_TEXT['restart_previous_state']).toBe(
      'Starts the application again.'
    );
    expect(RECOVERY_STEP_TEXT['restart_again_or_report']).toBe(
      'Tries again, or tells you.'
    );
    expect(RECOVERY_STEP_TEXT['restore_current_copy']).toBe(
      'Puts the current settings back.'
    );
  });

  it('coverage test: every recovery step in MOCK_SETTINGS has a plain-language description', () => {
    for (const action of MOCK_SETTINGS.policy.actions) {
      const step = action.recovery_step;
      const text = getRecoveryStepText(step);
      expect(text).toBeDefined();
      expect(text.length).toBeGreaterThan(0);
      expect(text).not.toContain('UNKNOWN');
      expect(text).not.toContain('snake_case');
    }
  });

  it('coverage test: every operation in MOCK_SETTINGS has a plain-language description', () => {
    for (const action of MOCK_SETTINGS.policy.actions) {
      const op = action.operation;
      const desc = getOperationDescription(op);
      expect(desc).toBeDefined();
      expect(desc.length).toBeGreaterThan(0);
      expect(desc).toBe(OPERATION_DESCRIPTIONS[op]);
    }
  });

  it('adheres to plain-language rules (no snake_case, no UPPER_CASE, no jargon)', () => {
    const allTexts = [
      ...Object.values(RECOVERY_STEP_TEXT),
      ...Object.values(OPERATION_DESCRIPTIONS),
    ];

    const forbiddenJargon = ['resolve', 'symlink', 'evidence', 'hash'];

    for (const text of allTexts) {
      // No snake_case words (e.g. word_word)
      expect(text).not.toMatch(/[a-z]+_[a-z]+/);
      // No ALL_CAPS words >= 2 chars
      expect(text).not.toMatch(/\b[A-Z]{2,}\b/);
      // No forbidden technical jargon
      for (const word of forbiddenJargon) {
        expect(text.toLowerCase()).not.toContain(word);
      }
    }
  });

  it('falls back to raw key for unknown recovery steps or operations', () => {
    expect(getRecoveryStepText('custom_unknown_recovery')).toBe('custom_unknown_recovery');
    expect(getOperationDescription('custom_unknown_op' as any)).toBe('custom_unknown_op');
  });

  it('coverage test: provides derived plain labels for all protected targets in MOCK_SETTINGS', () => {
    for (const target of MOCK_SETTINGS.policy.protected_targets) {
      const label = getProtectedTargetLabel(target);
      expect(label).toBeDefined();
      expect(label.length).toBeGreaterThan(0);
      expect(label).not.toBe('UNKNOWN');
    }
  });

  it('correctly maps known protected target patterns and falls back to generic Protected location', () => {
    expect(getProtectedTargetLabel('/sandbox/db/**')).toBe('Database data');
    expect(getProtectedTargetLabel('/var/lib/postgresql/**')).toBe('Database data');
    expect(getProtectedTargetLabel('/sandbox/app/config/**/*.bak')).toBe('Configuration backups');
    expect(getProtectedTargetLabel('/etc/**')).toBe('System folders');
    expect(getProtectedTargetLabel('/usr/**')).toBe('System folders');
    expect(getProtectedTargetLabel('/unknown/path/**')).toBe('Protected location');
  });
});
