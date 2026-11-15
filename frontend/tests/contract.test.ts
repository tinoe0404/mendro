import fs from 'fs';
import path from 'path';
import { describe, it, expect } from 'vitest';
import {
  OPERATIONS,
  FAULT_TYPES,
  VERDICTS,
  RISKS,
  PLAN_SOURCES,
  REASON_CODES,
  CHECK_STATUSES,
  INCIDENT_STATUSES,
} from '@/lib/types';

/**
 * Contract test: reads backend/src/mendro/models/enums.py (read-only)
 * and asserts that the frontend lists match the backend enum values.
 */
describe('Backend-Frontend Enum Contract', () => {
  const enumsPyPath = path.resolve(__dirname, '../../backend/src/mendro/models/enums.py');
  const enumsPyContent = fs.readFileSync(enumsPyPath, 'utf8');

  function parsePythonStrEnum(content: string, enumName: string): string[] {
    const classRegex = new RegExp(`class\\s+${enumName}\\s*\\(StrEnum\\):([\\s\\S]*?)(?=\\n\\s*class|$)`);
    const match = classRegex.exec(content);
    if (!match) {
      throw new Error(`Could not find StrEnum class ${enumName} in enums.py`);
    }
    const body = match[1];
    const valueRegex = /=\s*["']([^"']+)["']/g;
    const values: string[] = [];
    let valMatch;
    while ((valMatch = valueRegex.exec(body)) !== null) {
      values.push(valMatch[1]);
    }
    return values;
  }

  it('matches Operation values with backend', () => {
    const backendValues = parsePythonStrEnum(enumsPyContent, 'Operation');
    expect([...OPERATIONS].sort()).toEqual(backendValues.sort());
  });

  it('matches FaultType values with backend', () => {
    const backendValues = parsePythonStrEnum(enumsPyContent, 'FaultType');
    expect([...FAULT_TYPES].sort()).toEqual(backendValues.sort());
  });

  it('matches Verdict values with backend', () => {
    const backendValues = parsePythonStrEnum(enumsPyContent, 'Verdict');
    expect([...VERDICTS].sort()).toEqual(backendValues.sort());
  });

  it('matches Risk values with backend', () => {
    const backendValues = parsePythonStrEnum(enumsPyContent, 'Risk');
    expect([...RISKS].sort()).toEqual(backendValues.sort());
  });

  it('matches PlanSource values with backend', () => {
    const backendValues = parsePythonStrEnum(enumsPyContent, 'PlanSource');
    expect([...PLAN_SOURCES].sort()).toEqual(backendValues.sort());
  });

  it('matches ReasonCode values with backend (all 17 codes)', () => {
    const backendValues = parsePythonStrEnum(enumsPyContent, 'ReasonCode');
    expect(backendValues.length).toBe(17);
    expect([...REASON_CODES].sort()).toEqual(backendValues.sort());
  });

  it('matches CheckStatus values with backend, plus documented NOT_RUN frontend extra', () => {
    const backendValues = parsePythonStrEnum(enumsPyContent, 'CheckStatus');
    // Allowed frontend-only extra: NOT_RUN
    // (Used by the verifier panel when remaining checks are skipped after first failure)
    const frontendWithoutExtras = CHECK_STATUSES.filter((s) => s !== 'NOT_RUN');
    expect([...frontendWithoutExtras].sort()).toEqual(backendValues.sort());
    expect(CHECK_STATUSES).toContain('NOT_RUN');
  });

  it('documents IncidentStatus as frontend-only (no backend enum yet)', () => {
    // Allowed frontend-only extra: IncidentStatus has no backend enum yet
    expect(INCIDENT_STATUSES.length).toBe(9);
    expect(INCIDENT_STATUSES).toEqual([
      'open',
      'planning',
      'verifying',
      'executing',
      'resolved',
      'rolled_back',
      'blocked',
      'deferred',
      'cleared',
    ]);
  });
});
