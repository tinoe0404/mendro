import fs from 'fs';
import path from 'path';
import { describe, it, expect } from 'vitest';
import { FAULT_TYPES, REASON_CODES } from '@/lib/types';
import { FAULT_TYPE_NAMES } from '@/lib/names';
import { REASON_CODE_DESCRIPTIONS } from '@/lib/reasonCodes';

interface WordingJson {
  reason_codes: Record<string, { owner: string; technical: string }>;
  fault_sentences: Record<string, string>;
}

/**
 * Contract test: reads backend/src/mendro/explain/wording.json directly
 * and asserts exact word-for-word parity with REASON_CODE_DESCRIPTIONS.
 */
describe('Backend-Frontend ReasonCode Wording Contract', () => {
  const wordingPath = path.resolve(
    __dirname,
    '../../backend/src/mendro/explain/wording.json'
  );
  const wording = JSON.parse(
    fs.readFileSync(wordingPath, 'utf8')
  ) as WordingJson;

  it('covers the exact same 18 ReasonCode keys', () => {
    const backendKeys = Object.keys(wording.reason_codes).sort();
    expect(backendKeys).toEqual([...REASON_CODES].sort());
    expect(Object.keys(REASON_CODE_DESCRIPTIONS).sort()).toEqual(backendKeys);
  });

  it('matches owner and technical wording word for word', () => {
    for (const code of REASON_CODES) {
      expect(REASON_CODE_DESCRIPTIONS[code], `mismatch for ${code}`).toEqual(
        wording.reason_codes[code]
      );
    }
  });

  it('covers the exact same 6 FaultType keys for fault_sentences', () => {
    const backendKeys = Object.keys(wording.fault_sentences).sort();
    expect(backendKeys).toEqual([...FAULT_TYPES].sort());
    expect(Object.keys(FAULT_TYPE_NAMES).sort()).toEqual(backendKeys);
  });

  it('matches fault descriptions with fault_sentences word for word', () => {
    for (const faultType of FAULT_TYPES) {
      expect(
        FAULT_TYPE_NAMES[faultType].description,
        `mismatch for ${faultType}`
      ).toBe(wording.fault_sentences[faultType]);
    }
  });
});
