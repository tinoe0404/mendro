import { describe, it, expect } from 'vitest';
import {
  FAULT_TYPES,
  OPERATIONS,
  INCIDENT_STATUSES,
  VERDICTS,
} from '@/lib/types';
import {
  FAULT_TYPE_NAMES,
  OPERATION_NAMES,
  INCIDENT_STATUS_NAMES,
  VERDICT_NAMES,
  HEALTH_STATE_NAMES,
  CHECK_ORDER,
  VERIFIER_CHECKS,
  type CheckId,
} from '@/lib/names';

describe('names library', () => {
  it('provides plain names and descriptions for all 6 fault types', () => {
    expect(FAULT_TYPES.length).toBe(6);
    for (const fault of FAULT_TYPES) {
      expect(FAULT_TYPE_NAMES[fault]).toBeDefined();
      expect(FAULT_TYPE_NAMES[fault].name.length).toBeGreaterThan(0);
      expect(FAULT_TYPE_NAMES[fault].description.length).toBeGreaterThan(0);
    }
  });

  it('provides plain names for all 5 operations', () => {
    expect(OPERATIONS.length).toBe(5);
    for (const op of OPERATIONS) {
      expect(OPERATION_NAMES[op]).toBeDefined();
      expect(OPERATION_NAMES[op].length).toBeGreaterThan(0);
    }
  });

  it('provides plain names for all incident statuses', () => {
    for (const status of INCIDENT_STATUSES) {
      expect(INCIDENT_STATUS_NAMES[status]).toBeDefined();
      expect(INCIDENT_STATUS_NAMES[status].length).toBeGreaterThan(0);
    }
  });

  it('provides plain names for all verdicts', () => {
    for (const verdict of VERDICTS) {
      expect(VERDICT_NAMES[verdict]).toBeDefined();
      expect(VERDICT_NAMES[verdict].length).toBeGreaterThan(0);
    }
  });

  it('provides plain names for health states', () => {
    const states = ['healthy', 'incident', 'attention', 'unreachable'] as const;
    for (const state of states) {
      expect(HEALTH_STATE_NAMES[state]).toBeDefined();
      expect(HEALTH_STATE_NAMES[state].length).toBeGreaterThan(0);
    }
  });

  it('defines CHECK_ORDER in the exact specified order', () => {
    const expectedOrder: CheckId[] = [
      'well_formed',
      'problem_is_real',
      'action_fits_fault',
      'target_allowed',
      'risk_is_low',
      'can_be_undone',
    ];
    expect(CHECK_ORDER).toEqual(expectedOrder);
  });

  it('provides plain name and owner-facing question for each of the six verifier checks', () => {
    expect(CHECK_ORDER.length).toBe(6);
    for (const checkId of CHECK_ORDER) {
      const check = VERIFIER_CHECKS[checkId];
      expect(check).toBeDefined();
      expect(check.name.length).toBeGreaterThan(0);
      expect(check.question.length).toBeGreaterThan(0);
      expect(check.question.endsWith('?')).toBe(true);
    }
  });
});

